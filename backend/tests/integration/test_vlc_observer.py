"""Real loopback HTTP -> worker -> SQLite. Provider and owner identity are synthetic."""

import json
import os
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from uuid import uuid4

from mediamark.connectors.vlc.transport import VlcTransport
from mediamark.connectors.vlc.worker import VlcConnection
from mediamark.db.database import Database
from mediamark.ingestion.service import IntakeService


def wait_for(predicate):
    deadline = time.monotonic() + 5
    while time.monotonic() < deadline:
        if predicate():
            return
        time.sleep(0.02)
    assert predicate()


def test_observation_pipeline_real_http_and_reopen(tmp_path):
    current = {"state": "paused", "time": 12}
    requested = []

    class Player(BaseHTTPRequestHandler):
        def log_message(self, *_args):
            pass

        def do_GET(self):
            requested.append(self.path)
            assert self.headers.get("Authorization", "").startswith("Basic ")
            if self.path == "/requests/status.json":
                body = {
                    "version": "3.0.23 Vetinari",
                    "apiversion": 3,
                    "rate": 1.0,
                    "length": 1000,
                    "currentplid": 7,
                    **current,
                }
            elif self.path == "/requests/playlist.json":
                body = {"children": [{"id": "7", "uri": "file:///C:/Synthetic/episode.mkv"}]}
            else:
                self.send_error(404)
                return
            encoded = json.dumps(body).encode()
            self.send_response(200)
            self.send_header("Content-Length", str(len(encoded)))
            self.end_headers()
            self.wfile.write(encoded)

    server = ThreadingHTTPServer(("127.0.0.1", 0), Player)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        with Database(tmp_path) as db:
            intake = IntakeService(db.uow, lambda: "2026-10-29T12:00:00.000Z", lambda: str(uuid4()))
            connection = VlcConnection(
                intake,
                factory=lambda port, password: VlcTransport(
                    port, password, guard=lambda _: os.getpid()
                ),
                interval=0.05,
            )
            connection.enable(server.server_port, "synthetic-only")
            try:
                wait_for(lambda: connection.status()["state"] == "connected")
                assert intake.page("progress", None, 50)["items"][0]["position_ms"] == 12000
                assert intake.page("progress", None, 50)["items"][0]["title"] == "episode.mkv"
                assert (
                    intake.page("progress", None, 50)["items"][0]["file_path"]
                    == r"C:\Synthetic\episode.mkv"
                )
                current.update(state="playing", time=14)
                wait_for(lambda: connection.status()["last_playback_state"] == "playing")
                current.update(state="paused", time=16)
                wait_for(lambda: connection.status()["last_playback_state"] == "paused")
                assert intake.page("progress", None, 50)["items"][0]["position_ms"] == 16000
                current.update(state="stopped", time=0)
                wait_for(lambda: connection.status()["last_playback_state"] == "stopped")
            finally:
                connection.disable()
            assert intake.page("progress", None, 50)["items"][0]["position_ms"] == 16000
            assert intake.page("sessions", None, 50)["items"][0]["state"] == "stopped"
            assert intake.page("sessions", None, 50)["items"][0]["title"] == "episode.mkv"
            assert "synthetic-only" not in json.dumps(connection.status())
        with Database(tmp_path) as db:
            intake = IntakeService(db.uow, lambda: "unused", lambda: "unused")
            assert intake.page("progress", None, 50)["items"][0]["position_ms"] == 16000
            assert intake.page("progress", None, 50)["items"][0]["title"] == "episode.mkv"
        assert set(requested) == {"/requests/status.json", "/requests/playlist.json"}
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=3)
