"""Own one IPv4 loopback socket and one Uvicorn thread; no reload/workers/proxy trust."""

from __future__ import annotations

import socket
import sys
import threading
from datetime import UTC, datetime
from pathlib import Path
from uuid import uuid4

import uvicorn

from mediamark.api.app import create_app
from mediamark.api.security import Credential, SecurityPolicy
from mediamark.api.youtube_pairing import YouTubePairing
from mediamark.catalog.service import CatalogService
from mediamark.connectors.episode_covers import EpisodeCovers
from mediamark.connectors.vlc.automatic import AutomaticVlc
from mediamark.connectors.vlc.worker import VlcConnection
from mediamark.connectors.youtube_thumbnails import YouTubeThumbnails
from mediamark.core.browser_bridge import ChromeBridge
from mediamark.core.supabase_auth import SupabaseAuth
from mediamark.db.database import Database
from mediamark.domain.playback import PlaybackError
from mediamark.ingestion.service import IntakeService
from mediamark.local_media.compatibility import AudioCompatibility
from mediamark.local_media.service import LocalMediaService


class SignaledServer(uvicorn.Server):
    def __init__(self, config: uvicorn.Config, ready: threading.Event):
        super().__init__(config)
        self.ready_signal = ready

    async def startup(self, sockets: list[socket.socket] | None = None):
        await super().startup(sockets=sockets)
        if self.started:
            self.ready_signal.set()


class LocalService:
    def __init__(self, token: str, origin: str, data_dir: Path):
        self._database = Database(data_dir)
        self._socket = None
        self._connection = None
        self._local_media = None
        self._browser_bridge = None
        try:
            intake = IntakeService(
                self._database.uow,
                lambda: datetime.now(UTC).isoformat(timespec="milliseconds").replace("+00:00", "Z"),
                lambda: str(uuid4()),
            )
            intake.recover()
            with self._database.uow() as work:
                work.playback.disable_source(
                    "vlc"
                )  # Reset stale runtime leases before opt-in restore.
                work.playback.disable_source("mediamark")
                work.playback.disable_source("youtube")
                work.playback.disable_source("anime_browser")
                work.commit()
            catalog = CatalogService(self._database.uow, intake.clock, intake.new_id)
            self._connection = AutomaticVlc(VlcConnection(intake), data_dir)
            self._local_media = LocalMediaService(
                intake, self._database.uow, AudioCompatibility(data_dir)
            )
            self._socket = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            if hasattr(socket, "SO_EXCLUSIVEADDRUSE"):
                self._socket.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
            self._socket.bind(("127.0.0.1", 0))
            self.port = self._socket.getsockname()[1]
            self._browser_bridge = ChromeBridge.installed(data_dir)
            youtube = YouTubePairing(intake, self._browser_bridge)
            try:
                youtube.restore(self.port)
            except (OSError, PlaybackError):
                # A browser registration failure does not prevent local playback.
                pass
            policy = SecurityPolicy(
                port=self.port,
                origin=origin,
                credential=Credential(
                    token,
                    frozenset(
                        {
                            "status:read",
                            "media:read",
                            "catalog:write",
                            "connectors:write",
                            "playback:control",
                            "local:play",
                            "account:manage",
                        }
                    ),
                ),
            )
            ready = threading.Event()
            config = uvicorn.Config(
                create_app(
                    policy,
                    storage_probe=self._database.check_ready,
                    intake=intake,
                    catalog=catalog,
                    connection=self._connection,
                    local_media=self._local_media,
                    youtube=youtube,
                    youtube_thumbnails=YouTubeThumbnails(data_dir),
                    episode_covers=EpisodeCovers(data_dir),
                    account=SupabaseAuth.installed(data_dir) if sys.platform == "win32" else None,
                ),
                host="127.0.0.1",
                port=self.port,
                loop="asyncio",
                http="h11",
                ws="none",
                lifespan="on",
                workers=1,
                log_config=None,
                log_level="warning",
                access_log=False,
                proxy_headers=False,
                server_header=False,
                date_header=False,
                timeout_keep_alive=2,
                timeout_graceful_shutdown=2,
                limit_concurrency=32,
                backlog=32,
                h11_max_incomplete_event_size=8192,
            )
            self._server = SignaledServer(config, ready)

            def run():
                try:
                    self._server.run(sockets=[self._socket])
                except BaseException:
                    # Keep exceptions/paths out of the bootstrap channel and stderr.
                    ready.set()

            self._thread = threading.Thread(target=run, name="mediamark-http", daemon=True)
            self._thread.start()
            if (
                not ready.wait(timeout=10)
                or not self._server.started
                or not self._thread.is_alive()
            ):
                self.close()
                raise RuntimeError("api_startup_failed")
        except BaseException:
            if self._connection is not None:
                self._connection.shutdown()
            if self._socket is not None:
                self._socket.close()
            self._database.close()
            raise

    def close(self):
        if self._local_media:
            try:
                self._local_media.close()
            finally:
                if self._local_media.compatibility:
                    self._local_media.compatibility.close()
        if self._connection:
            self._connection.shutdown()
        self._server.should_exit = True
        self._thread.join(timeout=3)
        self._socket.close()
        if self._thread.is_alive():
            raise RuntimeError("api_shutdown_timeout")
        try:
            if self._browser_bridge:
                self._browser_bridge.close()
        finally:
            self._database.close()

    def __enter__(self) -> LocalService:
        return self

    def __exit__(self, *_args):
        self.close()
