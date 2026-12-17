"""Isolated real API for the Chromium extension transport test."""

import json
import socket
import sys
import threading
from pathlib import Path
from tempfile import TemporaryDirectory
from uuid import uuid4

import uvicorn

from mediamark.api.app import create_app
from mediamark.api.security import Credential, SecurityPolicy
from mediamark.api.youtube_pairing import YouTubePairing
from mediamark.connectors.episode_covers import EpisodeCovers
from mediamark.db.database import Database
from mediamark.ingestion.service import IntakeService


def main():
    config = json.loads(sys.stdin.readline())
    origin = config["origin"].encode("ascii")
    credential = Credential(config["token"], frozenset({"connectors:write", "media:read", "status:read"}))

    with (
        TemporaryDirectory(prefix="mediamark-browser-writer-") as root,
        Database(Path(root)) as db,
        socket.socket() as listener,
    ):
        listener.bind(("127.0.0.1", 0))
        listener.listen()
        port = listener.getsockname()[1]
        policy = SecurityPolicy(port, config.get("desktop_origin", "http://tauri.localhost"), credential)
        intake = IntakeService(db.uow, lambda: "2026-12-07T00:00:00.000Z", lambda: str(uuid4()))
        pairing = YouTubePairing(intake)
        app = create_app(
            policy, storage_probe=db.check_ready, intake=intake, youtube=pairing,
            episode_covers=EpisodeCovers(Path(root)),
        )
        posts_from_extension = 0

        async def count_browser_posts(scope, receive, send):
            nonlocal posts_from_extension
            if scope["type"] == "http" and scope["method"] == "POST":
                if (b"origin", origin) in scope["headers"]:
                    posts_from_extension += 1
            await app(scope, receive, send)

        server = uvicorn.Server(
            uvicorn.Config(
                count_browser_posts, log_config=None, access_log=False, proxy_headers=False
            )
        )

        def shutdown_on_eof():
            sys.stdin.read()
            server.should_exit = True

        threading.Thread(target=shutdown_on_eof, daemon=True).start()
        discovery = {"port": port}
        if config.get("episodes"):
            extension = config["origin"].removeprefix("chrome-extension://")
            writer = pairing.approve(extension)
            discovery["grant"] = pairing.native_grant(extension, writer, port)
        print(json.dumps(discovery), flush=True)
        server.run(sockets=[listener])
        db.close()
        with Database(Path(root)) as reopened:
            recovered = IntakeService(reopened.uow, intake.clock, intake.new_id)
            recovered.recover()
            progress = recovered.page("progress", None, 10)["items"]
        covers = EpisodeCovers(Path(root))
        cover_count = sum(
            covers.get(item["episode_cover_id"]) is not None
            for item in progress if "episode_cover_id" in item
        )
        print(
            json.dumps(
                {
                    "positions": [item["position_ms"] for item in progress],
                    "episode_cover_count": cover_count,
                    "posts_from_extension": posts_from_extension,
                }
            ),
            flush=True,
        )


if __name__ == "__main__":
    main()
