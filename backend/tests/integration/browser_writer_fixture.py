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
from mediamark.db.database import Database
from mediamark.ingestion.service import IntakeService


def main():
    config = json.loads(sys.stdin.readline())
    origin = config["origin"].encode("ascii")
    credential = Credential(config["token"], frozenset({"connectors:write", "media:read"}))

    with (
        TemporaryDirectory(prefix="mediamark-browser-writer-") as root,
        Database(Path(root)) as db,
        socket.socket() as listener,
    ):
        listener.bind(("127.0.0.1", 0))
        listener.listen()
        port = listener.getsockname()[1]
        policy = SecurityPolicy(port, "http://tauri.localhost", credential)
        intake = IntakeService(db.uow, lambda: "2026-12-07T00:00:00.000Z", lambda: str(uuid4()))
        app = create_app(policy, intake=intake, youtube=YouTubePairing(intake))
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
        print(json.dumps({"port": port}), flush=True)
        server.run(sockets=[listener])
        db.close()
        with Database(Path(root)) as reopened:
            recovered = IntakeService(reopened.uow, intake.clock, intake.new_id)
            recovered.recover()
            progress = recovered.page("progress", None, 10)["items"]
        print(
            json.dumps(
                {
                    "positions": [item["position_ms"] for item in progress],
                    "posts_from_extension": posts_from_extension,
                }
            ),
            flush=True,
        )


if __name__ == "__main__":
    main()
