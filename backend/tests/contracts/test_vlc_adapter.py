"""Synthetic provider contract and real-file intake tests; never use user VLC secrets/history."""

import asyncio
import json
import socket
import time
from dataclasses import replace
from uuid import uuid4

import httpx
import pytest
from sqlalchemy import func, select
from sqlalchemy.exc import OperationalError

from mediamark.api.app import create_app
from mediamark.api.security import Credential, SecurityPolicy
from mediamark.connectors.vlc import listener
from mediamark.connectors.vlc.listener import VlcError
from mediamark.connectors.vlc.normalizer import VlcNormalizer
from mediamark.connectors.vlc.transport import (
    Observation,
    VlcTransport,
    asset_key,
    parse_observation,
)
from mediamark.connectors.vlc.worker import VlcConnection
from mediamark.db.database import Database
from mediamark.db.errors import StorageError
from mediamark.db.models import ConnectorInstancesRow, PlaybackEventsRow
from mediamark.ingestion.service import IntakeService

NOW = "2026-10-29T10:00:00.000Z"
STATUS = {
    "version": "3.0.23 Vetinari",
    "apiversion": 3,
    "state": "playing",
    "currentplid": 7,
    "time": 12,
    "length": 1000,
    "rate": 1,
}
PLAYLIST = {
    "children": [
        {"id": "7", "uri": "file:///C:/Synthetic%20Media/episode.mkv", "name": "private-title"}
    ]
}


def wait_for(predicate, timeout=5):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if predicate():
            return
        time.sleep(0.01)
    assert predicate(), "Expected condition did not occur within deadline"


def test_units_identity_and_unknown_duration():
    sample = parse_observation(STATUS, PLAYLIST, 42)
    assert (sample.position_ms, sample.duration_ms, sample.rate) == (12000, 1000000, 1.0)
    assert sample.display_label == "episode.mkv"
    assert "episode.mkv" not in repr(sample)
    assert len(sample.key) == 64 and "Synthetic" not in repr(sample)
    assert asset_key("file:///c:/synthetic%20media/EPISODE.mkv") == sample.key
    assert parse_observation(STATUS | {"length": 0, "time": None}, PLAYLIST, 42).duration_ms is None
    assert parse_observation(STATUS | {"state": "stopped", "time": 0}, {}, 42).position_ms is None


@pytest.mark.parametrize(
    "patch",
    [
        {"version": "4.0.0"},
        {"apiversion": True},
        {"state": []},
        {"time": True},
        {"time": -1},
        {"length": False},
        {"rate": True},
        {"rate": float("nan")},
        {"rate": 0},
        {"currentplid": None},
    ],
)
def test_unsupported_scalar_shapes(patch):
    with pytest.raises(VlcError):
        parse_observation(STATUS | patch, PLAYLIST, 42)


@pytest.mark.parametrize(
    "uri",
    [
        "https://synthetic.invalid/video",
        "file://server/share/video.mkv",
        "file:///relative",
        "file:///C:/video.mkv?secret=bad",
        "file:///C:/bad%00.mkv",
        "file:///C:/bad%FF.mkv",
    ],
)
def test_nonlocal_or_invalid_uri_rejected(uri):
    with pytest.raises(VlcError, match="local_file_required"):
        asset_key(uri)


def test_guard_precedes_authentication_and_cross_request_switch_rejected():
    requested = []

    def blocked(_port):
        raise VlcError("loopback_required")

    client = VlcTransport(
        8080,
        "synthetic-secret",
        guard=blocked,
        transport=httpx.MockTransport(lambda request: requested.append(request)),
    )
    try:
        with pytest.raises(VlcError, match="loopback_required"):
            client.read()
        assert requested == []
    finally:
        client.close()

    def respond(request):
        requested.append(request.url.path)
        assert request.url.host == "127.0.0.1" and request.method == "GET" and not request.url.query
        assert request.headers["authorization"].startswith("Basic ")
        if request.url.path.endswith("playlist.json"):
            return httpx.Response(200, json=PLAYLIST)
        return httpx.Response(
            200, json=STATUS | ({"currentplid": 8} if len(requested) == 3 else {})
        )

    client = VlcTransport(
        8080, "synthetic-secret", guard=lambda _: 42, transport=httpx.MockTransport(respond)
    )
    try:
        with pytest.raises(VlcError, match="observation_changed"):
            client.read()
    finally:
        client.close()


@pytest.mark.parametrize(
    "response,code",
    [
        (httpx.Response(401), "authentication_failed"),
        (httpx.Response(302, headers={"location": "https://synthetic.invalid"}), "vlc_unavailable"),
        (
            httpx.Response(200, content=b'{"state":"playing","state":"paused"}'),
            "unsupported_response",
        ),
        (httpx.Response(200, content=b'{"time":NaN}'), "unsupported_response"),
        (httpx.Response(200, content=b"x" * (256 * 1024 + 1)), "response_too_large"),
    ],
    ids=["auth", "redirect", "duplicate-key", "nonfinite", "oversize"],
)
def test_transport_failure_boundaries(response, code):
    client = VlcTransport(
        8080,
        "synthetic-secret",
        guard=lambda _: 42,
        transport=httpx.MockTransport(lambda _: response),
    )
    try:
        with pytest.raises(VlcError, match=code):
            client.read()
    finally:
        client.close()


def test_fast_windows_guard_reads_actual_listener_and_denies_other_owner(monkeypatch):
    with socket.socket() as server:
        server.bind(("127.0.0.1", 0))
        server.listen()
        port = server.getsockname()[1]
        assert any(row[1] == port for row in listener.listeners(socket.AF_INET))
        with pytest.raises(VlcError, match="wrong_endpoint_owner"):
            listener.verify_listener(port)
        monkeypatch.setattr(listener, "process_name", lambda _pid: "vlc.exe")
        assert listener.verify_listener(port) > 0
    monkeypatch.setattr(
        listener,
        "listeners",
        lambda family: [("0.0.0.0", 8080, 42)] if family == socket.AF_INET else [],
    )
    with pytest.raises(VlcError, match="loopback_required"):
        listener.verify_listener(8080)


def test_normalized_play_pause_seek_switch_stop_and_disconnect(tmp_path):
    with Database(tmp_path) as db:
        intake = IntakeService(db.uow, lambda: NOW, lambda: str(uuid4()))
        with db.uow() as work:
            device, connector = work.playback.local_connector("vlc", "127.0.0.1:8080", str(uuid4()))
            work.commit()
        normalizer = VlcNormalizer(device, connector, lambda: str(uuid4()))
        first = Observation("playing", "a" * 64, "7", 0, 1000000, 1.0, 42)
        scenarios = [
            (first, 0),
            (replace(first, position_ms=2000), 2000),
            (replace(first, state="paused", position_ms=3000), 3000),
            (replace(first, state="paused", position_ms=3000), 5000),
            (replace(first, position_ms=3000), 6000),
            (replace(first, position_ms=4000), 7000),
            (replace(first, position_ms=754000), 8000),
            (Observation("stopped", process_id=42), 9000),
        ]
        kinds = []
        for sample, mono in scenarios:
            for event in normalizer.observe(sample, mono, NOW):
                kinds.append(event.event_type)
                intake.accept(event, device, connector)
        assert kinds == [
            "snapshot",
            "heartbeat",
            "pause",
            "heartbeat",
            "play",
            "heartbeat",
            "seek",
            "stop",
        ]
        row = intake.page("sessions", None, 50)["items"][0]
        assert (row["position_ms"], row["active_time_ms"], row["state"]) == (
            754000,
            4000,
            "stopped",
        )
        assert not row["completed"]
        normalizer.observe(first, 14000, NOW)
        switched = normalizer.observe(replace(first, key="b" * 64, input_id="8"), 15000, NOW)
        assert [event.event_type for event in switched] == ["stop", "snapshot"]
        assert switched[0].reason == "file_changed" and switched[0].position_ms is None
        disconnected = normalizer.disconnect(16000, NOW)
        assert disconnected[0].event_type == "disconnect" and disconnected[0].position_ms is None


def test_long_gap_process_restart_and_combined_seek_pause_start_new_epochs():
    normalizer = VlcNormalizer(str(uuid4()), str(uuid4()), lambda: str(uuid4()))
    sample = Observation("playing", "a" * 64, "1", 10000, None, 1.0, 42)
    normalizer.observe(sample, 0, NOW)
    for later, moment in [
        (sample, 6000),
        (replace(sample, process_id=43), 7000),
        (replace(sample, process_id=43, state="paused", position_ms=700000), 8000),
    ]:
        events = normalizer.observe(later, moment, NOW)
        assert [event.event_type for event in events] == ["disconnect", "snapshot"]
        assert events[1].sequence == 0 and events[1].observed_monotonic_ms == 0


def test_worker_commit_then_lost_ack_retries_same_event_and_stops(tmp_path):
    with Database(tmp_path) as db:
        intake = IntakeService(db.uow, lambda: NOW, lambda: str(uuid4()))
        original = intake.accept
        attempts = []

        def lost_ack(event, device, connector, **metadata):
            attempts.append(event.event_id)
            result = original(event, device, connector, **metadata)
            if len(attempts) == 1:
                raise StorageError("synthetic_lost_ack")
            return result

        intake.accept = lost_ack

        class Player:
            def __init__(self, port, password):
                assert port == 8080 and password == "synthetic-secret"

            def read(self):
                return Observation(
                    "paused",
                    "a" * 64,
                    "7",
                    12000,
                    1000000,
                    1.0,
                    42,
                    display_label="Retry label.mkv",
                )

            def close(self):
                pass

        connection = VlcConnection(intake, factory=Player, interval=0.01)
        assert not connection.status()["enabled"]
        connection.enable(8080, "synthetic-secret")
        try:
            wait_for(lambda: connection.status()["state"] == "connected")
            assert len(attempts) >= 2 and attempts[0] == attempts[1]
            assert intake.page("progress", None, 50)["items"][0]["title"] == "Retry label.mkv"
        finally:
            connection.disable()
        assert connection.status()["state"] == "disabled"
        assert "synthetic-secret" not in json.dumps(connection.status())
        with db.engine.connect() as handle:
            assert (
                handle.scalar(
                    select(func.count())
                    .select_from(PlaybackEventsRow)
                    .where(PlaybackEventsRow.event_id == attempts[0])
                )
                == 1
            )
            assert handle.scalar(select(ConnectorInstancesRow.enabled)) == 0


def test_auth_failure_is_sanitized_and_stops_retrying(tmp_path):
    with Database(tmp_path) as db:
        intake = IntakeService(db.uow, lambda: NOW, lambda: str(uuid4()))
        calls = []

        class Player:
            def __init__(self, *_args):
                pass

            def read(self):
                calls.append(1)
                raise VlcError("authentication_failed")

            def close(self):
                pass

        connection = VlcConnection(intake, factory=Player, interval=0.01)
        connection.enable(8080, "synthetic-secret")
        wait_for(lambda: not connection.status()["enabled"])
        assert connection.status()["error_code"] == "authentication_failed" and len(calls) == 1
        connection.disable()


def test_connection_http_scopes_redaction_and_opt_in(tmp_path):
    async def run():
        with Database(tmp_path) as db:
            intake = IntakeService(db.uow, lambda: NOW, lambda: str(uuid4()))

            class Player:
                def __init__(self, *_args):
                    pass

                def read(self):
                    return Observation("stopped", process_id=42)

                def close(self):
                    pass

            connection = VlcConnection(intake, factory=Player, interval=0.01)
            for scopes, expected in [
                (frozenset({"media:read"}), 403),
                (frozenset({"media:read", "connectors:write"}), 202),
            ]:
                app = create_app(
                    SecurityPolicy(43123, "http://tauri.localhost", Credential("a" * 64, scopes)),
                    connection=connection,
                )
                async with httpx.AsyncClient(
                    transport=httpx.ASGITransport(app=app, client=("127.0.0.1", 1)),
                    base_url="http://127.0.0.1:43123",
                    headers={"Authorization": "Bearer " + "a" * 64},
                ) as client:
                    assert not (await client.get("/api/v1/connectors")).json()["vlc"]["enabled"]
                    result = await client.post(
                        "/api/v1/connectors/vlc/enable",
                        json={"port": 8080, "password": "synthetic-secret"},
                    )
                    assert result.status_code == expected and "synthetic-secret" not in result.text
                    if expected == 202:
                        invalid = await client.post(
                            "/api/v1/connectors/vlc/enable",
                            json={"port": True, "password": "synthetic-secret"},
                        )
                        assert invalid.status_code == 422 and "synthetic-secret" not in invalid.text
                        assert (
                            await client.post("/api/v1/connectors/vlc/disable")
                        ).status_code == 200
            connection.disable()

    asyncio.run(run())


def test_uow_translates_driver_errors_for_unchanged_event_retry(tmp_path):
    with Database(tmp_path) as db:
        with pytest.raises(StorageError, match="storage_transaction_failed"):
            with db.uow():
                raise OperationalError(
                    "synthetic statement", {}, Exception("synthetic driver failure")
                )
        # The writer lock/session are released even when translating the failure.
        with db.uow() as work:
            work.commit()


def test_local_identity_is_stable_across_reconnect_and_root_reopen(tmp_path):
    with Database(tmp_path) as db:
        with db.uow() as work:
            original = work.playback.local_connector("vlc", "127.0.0.1:8080", str(uuid4()))
            work.commit()
    with Database(tmp_path) as db:
        with db.uow() as work:
            assert work.playback.local_connector("vlc", "127.0.0.1:8080", str(uuid4())) == original
            different = work.playback.local_connector("vlc", "127.0.0.1:8081", str(uuid4()))
            assert different[0] == original[0] and different[1] != original[1]
            work.commit()


def test_total_poll_deadline_bounds_slow_chunked_response():
    ticks = iter([0.0, 0.0, 3.0])
    client = VlcTransport(
        8080,
        "synthetic-secret",
        guard=lambda _: 42,
        transport=httpx.MockTransport(lambda _: httpx.Response(200, json=STATUS)),
        monotonic=lambda: next(ticks),
    )
    try:
        with pytest.raises(VlcError, match="vlc_unavailable"):
            client.read()
    finally:
        client.close()
