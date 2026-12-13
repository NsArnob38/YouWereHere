"""Receive one browser authorization result on an explicit loopback attempt."""

import re
import socket
from collections.abc import Callable
from http.server import BaseHTTPRequestHandler, HTTPServer
from threading import Event, Thread
from time import monotonic
from urllib.parse import parse_qs, urlsplit

CALLBACK_PORT = 43873
GOOGLE_TIMEOUT_SECONDS = 180


class _Server(HTTPServer):
    allow_reuse_address = False

    def server_bind(self) -> None:
        if hasattr(socket, "SO_EXCLUSIVEADDRUSE"):
            self.socket.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        super().server_bind()

    def handle_error(self, request, client_address) -> None:
        # Request paths can contain authorization codes.
        pass

    def get_request(self):
        connection, address = super().get_request()
        connection.settimeout(2)
        return connection, address


class GoogleCallback:
    def __init__(
        self, nonce: str, finish: Callable[[str | None], bool], *, port: int = CALLBACK_PORT
    ):
        self._stopped = Event()
        self.deadline = monotonic() + GOOGLE_TIMEOUT_SECONDS
        path = "/auth/callback/" + nonce

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, format, *args) -> None:
                pass

            def do_GET(request) -> None:
                try:
                    target = urlsplit(request.path)
                    query = parse_qs(target.query, keep_blank_values=True, max_num_fields=16)
                except ValueError:
                    request.send_error(400)
                    return
                if (
                    request.headers.get_all("Host") != [host]
                    or target.path != path
                    or target.scheme
                    or target.netloc
                    or target.fragment
                    or self._stopped.is_set()
                    or monotonic() >= self.deadline
                ):
                    request.send_error(404)
                    return
                codes = query.get("code", [])
                code = codes[0] if len(codes) == 1 and re.fullmatch(r"[A-Za-z0-9_-]{1,256}", codes[0]) else None
                self._stopped.set()
                succeeded = finish(code if "error" not in query else None)
                page = (b"Signed in to MediaMark. Return to the app."
                        if succeeded else b"Sign-in did not finish. Return to MediaMark to retry.")
                request.send_response(200)
                request.send_header("Content-Type", "text/plain; charset=utf-8")
                request.send_header("Content-Length", str(len(page)))
                request.send_header("Cache-Control", "no-store")
                request.send_header("Referrer-Policy", "no-referrer")
                request.end_headers()
                request.wfile.write(page)

        self._server = _Server(("127.0.0.1", port), Handler)
        self._server.timeout = 0.2
        host = f"127.0.0.1:{self._server.server_port}"
        self.url = f"http://{host}{path}"
    def start(self, expire: Callable[[], None]) -> None:
        def listen() -> None:
            with self._server:
                while not self._stopped.is_set() and monotonic() < self.deadline:
                    self._server.handle_request()
            if not self._stopped.is_set():
                expire()

        Thread(target=listen, name="mediamark-google-callback", daemon=True).start()

    def cancel(self) -> None:
        self._stopped.set()
