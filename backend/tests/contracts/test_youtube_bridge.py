import json
import sys
from io import BytesIO
from uuid import uuid4

import pytest

from mediamark.api.youtube_pairing import YouTubePairing
from mediamark.core import browser_bridge
from mediamark.db.database import Database
from mediamark.domain.playback import PlaybackError
from mediamark.ingestion.events import PlaybackEventV1
from mediamark.ingestion.service import IntakeService

EXTENSION = "a" * 32
VIDEO = "Fixture0001"
NOW = "2026-12-07T00:00:00.000Z"


class RememberedRegistration:
    extension = None
    grant = None
    registrations = 0
    revoked = False

    def bundled_extension(self):
        return "p" * 32

    def blocked(self):
        return self.revoked

    def allow(self):
        self.revoked = False

    def register(self, extension):
        self.extension = extension
        self.registrations += 1

    def registered_extension(self):
        return self.extension

    def publish(self, grant):
        self.grant = grant

    def forget(self):
        self.extension = self.grant = None
        self.revoked = True


def test_bundled_extension_connects_at_start_and_revocation_survives_restart(tmp_path):
    bridge = RememberedRegistration()
    with Database(tmp_path) as db:
        intake = IntakeService(db.uow, lambda: NOW, lambda: str(uuid4()))
        pairing = YouTubePairing(intake, bridge)
        pairing.restore(41001)
        assert bridge.extension == bridge.bundled_extension()
        assert bridge.registrations == 1
        assert pairing.writer[0] == "chrome-extension://" + bridge.extension
        pairing.disconnect()
    with Database(tmp_path) as db:
        intake = IntakeService(db.uow, lambda: NOW, lambda: str(uuid4()))
        pairing = YouTubePairing(intake, bridge)
        pairing.restore(41002)
        assert pairing.writer is None
        assert bridge.grant is None
        pairing.connect_bundled(41002)
        assert bridge.grant["port"] == 41002
        assert bridge.extension == bridge.bundled_extension()
        assert not bridge.blocked()


def test_bundled_opt_out_is_persisted_in_the_application_root(tmp_path, monkeypatch):
    winreg = pytest.importorskip("winreg")

    def no_registry_entry(*args, **kwargs):
        raise FileNotFoundError

    monkeypatch.setattr(winreg, "OpenKey", no_registry_entry)
    exe = tmp_path / "mediamark-sidecar.exe"
    bridge = browser_bridge.ChromeBridge(tmp_path, exe, None)
    assert not bridge.blocked()
    assert bridge.bundled_extension() is None
    bundled = tmp_path / "youtube-extension"
    bundled.mkdir()
    (bundled / "manifest.json").write_text('{"manifest_version":3}', encoding="utf-8")
    assert bridge.bundled_extension() == browser_bridge.windows_unpacked_extension_id(bundled)
    bridge.forget()
    reopened = browser_bridge.ChromeBridge(tmp_path, exe, None)
    assert reopened.blocked()
    reopened.allow()
    assert not bridge.blocked()


def test_missing_legacy_registration_does_not_silently_reverse_disconnect(tmp_path):
    bridge = RememberedRegistration()
    with Database(tmp_path) as db:
        intake = IntakeService(db.uow, lambda: NOW, lambda: str(uuid4()))
        legacy = YouTubePairing(intake)
        legacy.approve(EXTENSION)
        legacy.disconnect()
        upgraded = YouTubePairing(intake, bridge)
        upgraded.restore(41001)
        assert upgraded.writer is None
        assert bridge.registrations == 0


def test_restart_restores_approval_and_resume_bookmark_without_reissuing_setup(tmp_path):
    bridge = RememberedRegistration()
    with Database(tmp_path) as db:
        intake = IntakeService(db.uow, lambda: NOW, lambda: str(uuid4()))
        pairing = YouTubePairing(intake, bridge)
        first = pairing.approve(EXTENSION, remember_port=41001)
        event = PlaybackEventV1.model_validate(
            dict(
                schema_version=1,
                event_id=str(uuid4()),
                session_id=str(uuid4()),
                device_id=first.device_id,
                connector_instance_id=first.connector_instance_id,
                source="youtube",
                source_item_key=VIDEO,
                sequence=0,
                event_type="snapshot",
                observed_state="paused",
                reason="startup",
                observed_monotonic_ms=0,
                occurred_at=NOW,
                position_ms=198765,
                duration_ms=600000,
                playback_rate=1,
            )
        )
        pairing.accept(event, first)
        assert bridge.grant["port"] == 41001
    with Database(tmp_path) as db:
        intake = IntakeService(db.uow, lambda: NOW, lambda: str(uuid4()))
        intake.recover()
        pairing = YouTubePairing(intake, bridge)
        pairing.restore(41002)
        origin, second = pairing.writer
        assert origin == f"chrome-extension://{EXTENSION}"
        assert bridge.registrations == 1
        assert bridge.grant["port"] == 41002
        assert first.token != second.token == bridge.grant["token"]
        assert (first.device_id, first.connector_instance_id) == (
            second.device_id,
            second.connector_instance_id,
        )
        with pytest.raises(PlaybackError, match="connector_denied"):
            pairing.accept(event, first)
        next_event = PlaybackEventV1.model_validate(
            {
                **event.wire_dict(),
                "event_id": str(uuid4()),
                "session_id": str(uuid4()),
                "position_ms": 207816,
            }
        )
        pairing.accept(next_event, second)
        pairing.disconnect()
        assert bridge.extension is bridge.grant is None
        pairing.restore(41003)
        assert pairing.writer is None
        for feed in ("sessions", "progress"):
            item = intake.page(feed, None, 10)["items"][0]
            assert (item["youtube_video_id"], item["position_ms"]) == (VIDEO, 207816)


@pytest.mark.parametrize(
    ("origin", "birth", "ready"),
    [
        (EXTENSION, 20, True),
        (EXTENSION, 21, False),
        (EXTENSION, None, False),
        ("b" * 32, 20, False),
    ],
)
def test_native_discovery_checks_exact_extension_and_live_process(
    monkeypatch, origin, birth, ready
):
    grant = {"extension_id": EXTENSION, "port": 41001, "token": "a" * 64}

    class Credentials:
        def read(self, target):
            assert target == browser_bridge.VAULT
            return json.dumps({"grant": grant, "pid": 10, "birth": 20})

    monkeypatch.setattr(browser_bridge, "process_birth", lambda pid: birth if pid == 10 else None)
    payload = b'{"kind":"youtube_grant"}'
    output = BytesIO()
    result = browser_bridge.native_message(
        origin, BytesIO(len(payload).to_bytes(4, "little") + payload), output, Credentials()
    )
    assert result == 0
    frame = output.getvalue()
    assert int.from_bytes(frame[:4], "little") == len(frame[4:])
    assert json.loads(frame[4:]) == ({"ready": True, "grant": grant} if ready else {"ready": False})


def test_invalid_native_frame_never_reads_credentials():
    output = BytesIO()
    result = browser_bridge.native_message(
        EXTENSION, BytesIO((4097).to_bytes(4, "little")), output, None
    )
    assert result == 2
    assert output.getvalue() == b""


@pytest.mark.skipif(sys.platform != "win32", reason="requires Windows Credential Manager")
def test_native_discovery_reads_both_writers_from_windows_vault(tmp_path, monkeypatch):
    target = f"MediaMark/Test/Browser/{uuid4()}"
    monkeypatch.setattr(browser_bridge, "VAULT", target)
    payload = b'{"kind":"youtube_grant"}'

    with Database(tmp_path) as db:
        intake = IntakeService(db.uow, lambda: NOW, lambda: str(uuid4()))
        pairing = YouTubePairing(intake)
        writer = pairing.approve(EXTENSION)
        grant = pairing.native_grant(EXTENSION, writer, 41001)
        bridge = browser_bridge.ChromeBridge(tmp_path, tmp_path / "fixture.exe", browser_bridge.browser_secrets())
        try:
            bridge.publish(grant)
            # This payload crossed the previous general-purpose read limit.
            record = browser_bridge.browser_secrets().read(target)
            assert record is not None and len(record.encode("utf-16-le")) > 1024
            output = BytesIO()
            status = browser_bridge.native_message(
                EXTENSION, BytesIO(len(payload).to_bytes(4, "little") + payload),
                output, browser_bridge.browser_secrets(),
            )
            assert status == 0
            assert json.loads(output.getvalue()[4:]) == {"ready": True, "grant": grant}
        finally:
            bridge.close()
