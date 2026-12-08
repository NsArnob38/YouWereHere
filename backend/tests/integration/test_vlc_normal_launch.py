"""Real VLC with generated audio and isolated preferences, never the user's VLC config."""

import subprocess
import sys
import time
import wave
from dataclasses import replace
from datetime import UTC, datetime
from uuid import uuid4

import pytest

from mediamark.connectors.vlc.automatic import AutomaticVlc
from mediamark.connectors.vlc.preferences import VlcPreferences, vlc_running
from mediamark.connectors.vlc.transport import VlcTransport
from mediamark.connectors.vlc.worker import VlcConnection
from mediamark.db.database import Database
from mediamark.domain.playback import PlaybackError
from mediamark.ingestion.service import IntakeService
from mediamark.local_media.compatibility import vlc_executable
from mediamark.local_media.contracts import ImportFiles, ObservationBody
from mediamark.local_media.service import LocalMediaService


def wait_for(predicate):
    until = time.monotonic() + 12
    while time.monotonic() < until:
        if predicate():
            return
        time.sleep(0.05)
    assert predicate(), "isolated_vlc_observation_timeout"


@pytest.mark.skipif(sys.platform != "win32", reason="Windows VLC integration")
def test_normal_launch_reconnect_and_mediamark_restart(tmp_path):
    import socket

    try:
        vlc = vlc_executable()
    except PlaybackError:
        pytest.skip("VLC Windows installation required")

    with socket.socket() as reservation:
        reservation.bind(("127.0.0.1", 0))
        port = reservation.getsockname()[1]
    config = tmp_path / "vlcrc"
    config.write_text("http-password=synthetic-isolated-only\n", encoding="utf-8")
    media = tmp_path / "Generated test audio & + \u00e9.wav"
    with wave.open(str(media), "wb") as audio:
        audio.setnchannels(1)
        audio.setsampwidth(2)
        audio.setframerate(8000)
        audio.writeframes(b"\0\0" * 8000 * 60)

    class Vault:
        value = None

        def read(self, _):
            return self.value

        def write(self, _, password):
            self.value = password

        def delete(self, _):
            self.value = None

    vault = Vault()
    preferences = VlcPreferences(config, running=lambda: False)
    root = tmp_path / "app-data"
    process = None

    def launch(include_media=True):
        # No HTTP flags or secret arguments: settings come from isolated vlcrc.
        return subprocess.Popen(
            [
                str(vlc),
                "--config",
                str(config),
                "--intf=dummy",
                "--no-one-instance",
                "--aout=dummy",
                "--vout=dummy",
            ]
            + ([str(media)] if include_media else []),
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            creationflags=subprocess.CREATE_NO_WINDOW,
        )

    def stop(process):
        if process is not None and process.poll() is None:
            process.terminate()
            process.wait(timeout=5)

    def intake_for(db):
        return IntakeService(
            db.uow,
            lambda: datetime.now(UTC).isoformat(timespec="milliseconds").replace("+00:00", "Z"),
            lambda: str(uuid4()),
        )

    try:
        with Database(root) as db:
            intake = intake_for(db)
            automatic = AutomaticVlc(
                VlcConnection(intake, interval=0.1), root, secrets=vault, preferences=preferences
            )
            automatic.setup(port, "synthetic-isolated-only")
            try:
                wait_for(lambda: automatic.status()["error_code"] == "vlc_unavailable")
                process = launch()
                wait_for(lambda: automatic.status()["last_playback_state"] == "playing")
                assert vlc_running()  # Exercise the real closed-player setup guard's native API.
                wait_for(lambda: intake.page("progress", None, 50)["items"][0]["position_ms"] > 0)
                row = intake.page("progress", None, 50)["items"][0]
                assert row["title"] == media.name and row["file_path"] == str(media)
                remote = VlcTransport(port, "synthetic-isolated-only")
                try:
                    pid = remote.read().process_id
                    remote.command("pl_forcepause", pid)
                    remote.command("seek", pid, val="23")
                    wait_for(
                        lambda: (
                            intake.page("progress", None, 50)["items"][0]["position_ms"] == 23000
                        )
                    )
                finally:
                    remote.close()
                with db.uow() as work:
                    target = replace(
                        work.playback.resume_target(row["last_session_id"]), position_ms=1000
                    )
                result = automatic.resume(target)
                assert abs(result["verified_position_ms"] - 23000) <= 2000
                wait_for(
                    lambda: intake.page("progress", None, 50)["items"][0]["position_ms"] >= 23000
                )
                resumed = intake.page("progress", None, 50)["items"][0]
                assert resumed["last_session_id"] != row["last_session_id"]
                with db.uow() as work:
                    evidence = work.playback.events(resumed["last_session_id"])
                    assert evidence[0].event.event_type == "snapshot"
                    assert evidence[0].event.position_ms >= 21000
                    assert all(item.event.event_type != "pause" for item in evidence)
                # Exact same imported file shares a playable and bookmark with real VLC.
                local = LocalMediaService(intake, db.uow)
                asset = local.import_files(
                    ImportFiles.model_validate(
                        {"kind": "movie", "files": [{"path": str(media), "title": media.name}]}
                    )
                )["items"][0]["id"]
                remote = VlcTransport(port, "synthetic-isolated-only")
                try:
                    pid = remote.read().process_id
                    remote.command("pl_forcepause", pid)
                    wait_for(lambda: automatic.status()["last_playback_state"] == "paused")
                    native = local.start(asset)
                    assert native["position_ms"] >= 21000
                    local.observe(
                        native["session_id"],
                        ObservationBody(
                            event_id=str(uuid4()),
                            sequence=0,
                            elapsed_ms=0,
                            kind="pause",
                            state="paused",
                            position_ms=31000,
                            duration_ms=60000,
                            rate=1.0,
                        ),
                    )
                    local.close()
                    assert intake.page("progress", None, 50)["items"][0]["position_ms"] == 31000
                    assert len(intake.page("progress", None, 50)["items"]) == 1
                    # Pass an old position to verify that resume uses the saved MediaMark offset.
                    result = automatic.resume(replace(target, source="mediamark"))
                    assert abs(result["verified_position_ms"] - 31000) <= 2000
                    wait_for(
                        lambda: (
                            intake.page("progress", None, 50)["items"][0]["last_session_id"]
                            != native["session_id"]
                        )
                    )
                    assert local.list_files(None, 50)["items"][0]["position_ms"] >= 30000
                finally:
                    remote.close()
                stop(process)
                wait_for(lambda: automatic.status()["error_code"] == "vlc_unavailable")

                def launch_isolated():
                    nonlocal process
                    process = launch(False)  # HTTP in_play must open the Unicode URI itself.

                # User-requested cold launch uses a synthetic launcher/config only.
                with db.uow() as work:
                    saved = work.playback.resume_target(row["last_session_id"]).position_ms
                result = automatic.worker.resume(target, launch=launch_isolated)
                assert abs(result["verified_position_ms"] - saved) <= 2000
                wait_for(lambda: automatic.status()["last_playback_state"] == "playing")
                assert len(intake.page("sessions", None, 50)["items"]) >= 2
                items = intake.page("sessions", None, 50, history="local")["items"]
                assert len(items) == 1 and items[0]["file_path"] == str(media)
            finally:
                automatic.shutdown()
        with Database(root) as db:
            intake = intake_for(db)
            intake.recover()
            automatic = AutomaticVlc(
                VlcConnection(intake, interval=0.1), root, secrets=vault, preferences=preferences
            )
            try:
                wait_for(lambda: automatic.status()["last_playback_state"] == "playing")
                assert automatic.status()["automatic_enabled"]
                assert intake.page("progress", None, 50)["items"][0]["file_path"] == str(media)
            finally:
                automatic.shutdown()
    finally:
        stop(process)
