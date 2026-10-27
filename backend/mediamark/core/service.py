"""Own one IPv4 loopback socket and one Uvicorn thread; no reload/workers/proxy trust."""

from __future__ import annotations

import socket
import threading

import uvicorn

from mediamark.api.app import create_app
from mediamark.api.security import Credential, SecurityPolicy


class SignaledServer(uvicorn.Server):
    def __init__(self, config: uvicorn.Config, ready: threading.Event):
        super().__init__(config)
        self.ready_signal = ready

    async def startup(self, sockets: list[socket.socket] | None = None):
        await super().startup(sockets=sockets)
        if self.started:
            self.ready_signal.set()


class LocalService:
    def __init__(self, token: str, origin: str):
        self._socket = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        try:
            if hasattr(socket, "SO_EXCLUSIVEADDRUSE"):
                self._socket.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
            self._socket.bind(("127.0.0.1", 0))
            self.port = self._socket.getsockname()[1]
            policy = SecurityPolicy(port=self.port, origin=origin, credential=Credential(token))
            ready = threading.Event()
            config = uvicorn.Config(
                create_app(policy),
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
            self._socket.close()
            raise

    def close(self):
        self._server.should_exit = True
        self._thread.join(timeout=3)
        self._socket.close()
        if self._thread.is_alive():
            raise RuntimeError("api_shutdown_timeout")

    def __enter__(self) -> LocalService:
        return self

    def __exit__(self, *_args):
        self.close()
