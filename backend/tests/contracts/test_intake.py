"""Real-file transactional playback acceptance, projection and secured query tests."""

import asyncio
import json
import random
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from uuid import uuid4

import httpx
import pytest
from sqlalchemy import func, select

from mediamark.api.app import create_app
from mediamark.api.security import Credential, SecurityPolicy
from mediamark.db.database import Database
from mediamark.db.errors import StorageError
from mediamark.db.models import PlaybackEventsRow, PlaybackSessionsRow, SourceAssetsRow
from mediamark.domain.playback import PlaybackError
from mediamark.ingestion.events import PlaybackEventV1
from mediamark.ingestion.service import IntakeService
from mediamark.repositories.playback import SqlAlchemyPlaybackRepository
from mediamark.repositories.unit_of_work import SqlAlchemyUnitOfWork

REFERENCE = json.loads(
    (
        Path(__file__).resolve().parents[3]
        / "packages/event-contracts/fixtures/valid-sequence.json"
    ).read_text("utf-8")
)
DEVICE = REFERENCE[0]["device_id"]
CONNECTOR = REFERENCE[0]["connector_instance_id"]
NOW = "2026-10-28T12:00:00.000Z"


def service(db, **kwargs):
    return IntakeService(db.uow, lambda: NOW, lambda: str(uuid4()), **kwargs)


def send(intake, event):
    return intake.accept(PlaybackEventV1.model_validate(event), DEVICE, CONNECTOR)


@pytest.fixture
def setup(tmp_path):
    with Database(tmp_path) as db:
        intake = service(db)
        intake.provision(DEVICE, CONNECTOR, "simulation")
        yield db, intake


def test_reference_retry_and_reopen(setup):
    db, intake = setup
    for event in REFERENCE:
        assert send(intake, event)["status"] == "accepted"
    progress = intake.page("progress", None, 50)["items"][0]
    session = intake.page("sessions", None, 50)["items"][0]
    assert progress["position_ms"] == 754000
    assert not progress["completed"]
    assert session["active_time_ms"] == 4000
    assert session["state"] == "stopped"
    for event in REFERENCE:
        assert send(intake, event)["status"] == "duplicate"
    assert intake.page("progress", None, 50)["items"][0] == progress
    root = db.directory
    db.close()
    with Database(root) as reopened:
        other = service(reopened)
        other.recover()
        assert other.page("progress", None, 50)["items"][0] == progress
        with reopened.engine.connect() as connection:
            assert connection.scalar(select(func.count()).select_from(PlaybackEventsRow)) == 8


@pytest.mark.parametrize("seed", range(12))
def test_permutations_and_replay(setup, seed):
    _, intake = setup
    events = REFERENCE.copy()
    random.Random(seed).shuffle(events)
    for event in events:
        send(intake, event)
    row = intake.page("sessions", None, 50)["items"][0]
    assert (row["position_ms"], row["active_time_ms"], row["state"]) == (754000, 4000, "stopped")


def test_conflicts_neighbors_and_scope(setup):
    _, intake = setup
    send(intake, REFERENCE[0])
    for patch, code in [
        ({"position_ms": 9}, "event_conflict"),
        ({"event_id": str(uuid4())}, "sequence_conflict"),
        ({"event_id": str(uuid4()), "source_item_key": "other"}, "session_binding_conflict"),
    ]:
        with pytest.raises(PlaybackError, match=code):
            send(intake, REFERENCE[0] | patch)
    send(intake, REFERENCE[2])
    with pytest.raises(PlaybackError, match="monotonic_conflict"):
        send(intake, REFERENCE[1] | {"observed_monotonic_ms": 4000})
    with pytest.raises(PlaybackError, match="scope_denied"):
        send(intake, REFERENCE[1] | {"device_id": str(uuid4())})
    with pytest.raises(PlaybackError, match="connector_denied"):
        send(intake, REFERENCE[1] | {"source": "other"})


def test_failed_reducer_rolls_back_every_new_row(setup):
    db, intake = setup

    def fail(_events):
        raise RuntimeError("synthetic projection failure")

    broken = service(db, reducer=fail)
    with pytest.raises(RuntimeError):
        send(broken, REFERENCE[0])
    with db.engine.connect() as connection:
        for model in (PlaybackEventsRow, PlaybackSessionsRow, SourceAssetsRow):
            assert connection.scalar(select(func.count()).select_from(model)) == 0
    assert send(intake, REFERENCE[0])["status"] == "accepted"


def test_concurrent_identical_retries(setup):
    _, intake = setup
    with ThreadPoolExecutor(max_workers=4) as pool:
        results = list(pool.map(lambda _: send(intake, REFERENCE[0]), range(8)))
    assert sum(row["status"] == "accepted" for row in results) == 1
    assert len({row["ingest_ordinal"] for row in results}) == 1


def test_intake_reuses_current_projection_but_late_old_session_reduces_selected_history(
    setup, monkeypatch
):
    db, intake = setup
    reads = []
    original = SqlAlchemyPlaybackRepository.events

    def record(self, session):
        reads.append(session)
        return original(self, session)

    monkeypatch.setattr(SqlAlchemyPlaybackRepository, "events", record)
    send(intake, REFERENCE[0])
    assert reads == [REFERENCE[0]["session_id"]]
    latest = str(uuid4())
    reads.clear()
    intake.clock = lambda: "2026-10-28T12:00:01.000Z"
    send(
        intake, REFERENCE[0] | {"session_id": latest, "event_id": str(uuid4()), "position_ms": 123}
    )
    assert reads == [latest]
    before = intake.page("progress", None, 50)
    assert before["items"][0]["updated_at"] == "2026-10-28T12:00:01.000Z"
    reads.clear()
    db.reductions.clear()  # Exercise the cold selected-session fallback explicitly.
    intake.clock = lambda: "2026-10-28T12:00:02.000Z"
    send(intake, REFERENCE[1])
    assert reads == [REFERENCE[0]["session_id"], latest]
    assert intake.page("progress", None, 50) == before
    intake.replay()
    assert intake.page("progress", None, 50) == before


def test_recovery_closes_open_session_without_raw_event(setup):
    db, intake = setup
    for event in REFERENCE[:3]:
        send(intake, event)
    before = intake.page("progress", None, 50)
    intake.recover()
    intake.recover()
    row = intake.page("sessions", None, 50)["items"][0]
    assert (row["state"], row["active_time_ms"], row["position_ms"]) == ("interrupted", 3000, 3000)
    assert intake.page("progress", None, 50) == before
    assert send(intake, REFERENCE[2])["status"] == "duplicate"
    with pytest.raises(PlaybackError, match="session_closed"):
        send(intake, REFERENCE[3])
    with db.engine.connect() as connection:
        assert connection.scalar(select(func.count()).select_from(PlaybackEventsRow)) == 3


def test_gap_pending_null_and_late_terminal(setup):
    _, intake = setup
    send(intake, REFERENCE[2])
    assert intake.page("sessions", None, 50)["items"][0]["state"] == "pending"
    assert not intake.page("progress", None, 50)["items"]
    send(intake, REFERENCE[0])
    row = intake.page("sessions", None, 50)["items"][0]
    assert row["active_time_ms"] == 0 and "sequence_gap" in row["diagnostics"]
    send(
        intake,
        REFERENCE[1] | {"event_type": "stop", "observed_state": "stopped", "position_ms": None},
    )
    row = intake.page("sessions", None, 50)["items"][0]
    assert row["position_ms"] == 0 and row["state"] == "stopped"
    assert "after_terminal" in row["diagnostics"]


def test_session_rank_rewatch_and_unknown_does_not_erase(setup):
    _, intake = setup
    send(intake, REFERENCE[0] | {"position_ms": 900000})
    latest = str(uuid4())
    send(
        intake, REFERENCE[0] | {"session_id": latest, "event_id": str(uuid4()), "position_ms": 100}
    )
    send(intake, REFERENCE[1])
    assert intake.page("progress", None, 50)["items"][0]["position_ms"] == 100
    send(
        intake,
        REFERENCE[0] | {"session_id": str(uuid4()), "event_id": str(uuid4()), "position_ms": None},
    )
    assert intake.page("progress", None, 50)["items"][0]["last_session_id"] == latest


def test_completion_history_and_session_cursor(setup):
    _, intake = setup
    send(intake, REFERENCE[0])
    send(
        intake,
        REFERENCE[1]
        | {
            "event_type": "end",
            "observed_state": "stopped",
            "reason": "natural_end",
            "end_evidence": "player_signal",
        },
    )
    send(intake, REFERENCE[0] | {"session_id": str(uuid4()), "event_id": str(uuid4())})
    progress = intake.page("progress", None, 50)["items"][0]
    assert progress["completed"] and not progress["current_session_completed"]
    first = intake.page("sessions", None, 1)
    second = intake.page("sessions", first["next_cursor"], 1)
    assert first["items"][0]["id"] != second["items"][0]["id"]
    assert second["next_cursor"] is None


def test_history_filters_before_paging_by_session_date_and_keeps_default_order(setup):
    _, intake = setup
    sessions = {}
    for label, source, occurred_at in (
        ("first", "vlc", "2026-12-08T10:00:00.000Z"),
        ("tie", "mediamark", "2026-12-08T10:00:00.000Z"),
        ("youtube", "youtube", "2026-12-08T11:00:00.000Z"),
        ("backfill", "vlc", "2026-12-07T12:00:00.000Z"),
    ):
        connector = str(uuid4())
        intake.provision(DEVICE, connector, source)
        event = PlaybackEventV1.model_validate(
            REFERENCE[0]
            | {
                "session_id": str(uuid4()),
                "event_id": str(uuid4()),
                "connector_instance_id": connector,
                "source": source,
                "source_item_key": label if source != "youtube" else "Fixture0001",
                "occurred_at": occurred_at,
            }
        )
        sessions[label] = event.session_id
        intake.accept(
            event,
            DEVICE,
            connector,
            source_path=r"D:\Example\Season 2\Episode.mkv" if source != "youtube" else None,
        )
    first = intake.page("sessions", None, 1, history="local")
    assert first["items"][0]["id"] == sessions["tie"]
    assert first["items"][0]["file_path"] == r"D:\Example\Season 2\Episode.mkv"
    tail = intake.page("sessions", first["next_cursor"], 5, history="local")
    assert [row["id"] for row in tail["items"]] == [sessions["first"], sessions["backfill"]]
    with pytest.raises(PlaybackError, match="invalid_cursor"):
        intake.page("sessions", first["next_cursor"], 5, history="all")
    assert intake.page("sessions", None, 1, history="all")["items"][0]["id"] == sessions["youtube"]
    assert [row["id"] for row in intake.page("sessions", None, 5, history="youtube")["items"]] == [
        sessions["youtube"]
    ]
    assert intake.page("sessions", None, 1)["items"][0]["id"] == sessions["backfill"]


def test_youtube_history_has_one_bookmark_per_video_across_connections(setup):
    db, intake = setup
    sessions = []
    for video, position in (
        ("Fixture0001", 85000),
        ("Fixture0002", 41000),
        ("Fixture0001", 11000),
        ("Fixture0001", None),
    ):
        connector = str(uuid4())
        intake.provision(DEVICE, connector, "youtube")
        event = PlaybackEventV1.model_validate(
            REFERENCE[0]
            | {
                "session_id": str(uuid4()),
                "event_id": str(uuid4()),
                "connector_instance_id": connector,
                "source": "youtube",
                "source_item_key": video,
                "position_ms": position,
            }
        )
        intake.accept(
            event, DEVICE, connector, display_label=video if position else None,
            youtube_category="Education" if position == 85000 else None,
        )
        sessions.append(event.session_id)
    page = intake.page("sessions", None, 1, history="youtube")
    row = page["items"][0]
    assert (row["id"], row["youtube_video_id"], row["position_ms"]) == (
        sessions[3],
        "Fixture0001",
        11000,
    )
    assert row["history_key"] == "youtube:Fixture0001"
    tail = intake.page("sessions", page["next_cursor"], 1, history="youtube")
    assert [(row["id"], row["position_ms"]) for row in tail["items"]] == [(sessions[1], 41000)]
    assert tail["next_cursor"] is None
    assert len(intake.page("sessions", None, 5)["items"]) == 4
    connector = str(uuid4())
    intake.provision(DEVICE, connector, "youtube")
    new_row = PlaybackEventV1.model_validate(REFERENCE[0] | {
        "session_id": str(uuid4()), "event_id": str(uuid4()), "connector_instance_id": connector,
        "source": "youtube", "source_item_key": "Fixture0003", "position_ms": None,
    })
    intake.accept(new_row, DEVICE, connector)
    with db.uow() as work:
        category_page = work.playback.youtube_category_history(None, 1)
        assert category_page["next_cursor"] == "Fixture0001"
        assert [
            (item["youtube_video_id"], item["title"], item["first_ingest_ordinal"])
            for item in category_page["items"]
        ] == [("Fixture0001", "Fixture0001", 3)]
        assert category_page["items"][0]["youtube_category"] == "Education"
        category_tail = work.playback.youtube_category_history(category_page["next_cursor"], 2)
        assert [item["youtube_video_id"] for item in category_tail["items"]] == ["Fixture0002", "Fixture0003"]
        assert category_tail["next_cursor"] is None


def test_http_intake_read_scopes_redaction_and_queries(setup):
    db, intake = setup

    async def scenario():
        policy = SecurityPolicy(
            43123,
            "http://tauri.localhost",
            Credential(
                "a" * 64,
                frozenset({"status:read", "events:write", "media:read"}),
                DEVICE,
                CONNECTOR,
            ),
        )
        app = create_app(policy, storage_probe=db.check_ready, intake=intake)
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app, client=("127.0.0.1", 1)),
            base_url="http://127.0.0.1:43123",
            headers={"Authorization": "Bearer " + "a" * 64},
        ) as client:
            assert (
                await client.post("/api/v1/playback-events", json=REFERENCE[0])
            ).status_code == 201
            assert (
                await client.post("/api/v1/playback-events", json=REFERENCE[0])
            ).status_code == 200
            assert (
                await client.post("/api/v1/playback-events", json=REFERENCE[0] | {"position_ms": 3})
            ).status_code == 409
            invalid = await client.post(
                "/api/v1/playback-events", json=REFERENCE[1] | {"password": "synthetic-private"}
            )
            assert invalid.status_code == 422 and "synthetic-private" not in invalid.text
            assert (await client.get("/api/v1/sessions")).json()["items"][0]["position_ms"] == 0
            assert (await client.get("/api/v1/youtube/category-history")).json() == {
                "items": [], "next_cursor": None,
            }
            for suffix in ("?limit=201", "?cursor=bad", "?limit=1&limit=2", "?extra=1"):
                assert (await client.get("/api/v1/youtube/category-history" + suffix)).status_code == 422
            for suffix in (
                "?limit=0",
                "?limit=201",
                "?cursor=bad",
                "?limit=1&limit=2",
                "?token=bad",
            ):
                assert (await client.get("/api/v1/sessions" + suffix)).status_code == 422
            assert (
                await client.post(
                    "/api/v1/playback-events",
                    json=REFERENCE[1],
                    headers={"Authorization": "Bearer " + "b" * 64},
                )
            ).status_code == 401
        policy = SecurityPolicy(43123, "http://tauri.localhost", Credential("a" * 64))
        app = create_app(policy, intake=intake)
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app, client=("127.0.0.1", 1)),
            base_url="http://127.0.0.1:43123",
            headers={"Authorization": "Bearer " + "a" * 64},
        ) as client:
            assert (await client.get("/api/v1/sessions")).status_code == 403
            assert (await client.get("/api/v1/youtube/category-history")).status_code == 403
            assert (
                await client.post("/api/v1/playback-events", json=REFERENCE[1])
            ).status_code == 403

    asyncio.run(scenario())


def test_replay_is_equivalent_after_gap_terminal_and_recovery(setup):
    _, intake = setup
    for event in [REFERENCE[0], REFERENCE[2], REFERENCE[4]]:
        send(intake, event)
    intake.recover()
    sessions = intake.page("sessions", None, 50)
    progress = intake.page("progress", None, 50)
    intake.replay()
    assert intake.page("sessions", None, 50) == sessions
    assert intake.page("progress", None, 50) == progress


def test_late_terminal_removes_previously_completed_suffix(setup):
    _, intake = setup
    send(intake, REFERENCE[0])
    send(
        intake,
        REFERENCE[-1]
        | {
            "event_type": "end",
            "reason": "natural_end",
            "end_evidence": "player_signal",
            "observed_state": "stopped",
        },
    )
    assert intake.page("progress", None, 50)["items"][0]["completed"]
    send(intake, REFERENCE[1] | {"event_type": "stop", "observed_state": "stopped"})
    row = intake.page("progress", None, 50)["items"][0]
    assert not row["completed"] and row["position_ms"] == 2000
    intake.replay()
    assert intake.page("progress", None, 50)["items"][0] == row


def test_event_limit_and_committed_uow_lifetime(setup, monkeypatch):
    db, intake = setup
    monkeypatch.setattr(SqlAlchemyPlaybackRepository, "MAX_SESSION_EVENTS", 2)
    for event in REFERENCE[:2]:
        send(intake, event)
    with pytest.raises(PlaybackError, match="session_event_limit"):
        send(intake, REFERENCE[2])
    with db.uow() as work:
        retained = work.playback
        work.commit()
        with pytest.raises(StorageError, match="uow_already_committed"):
            retained.replay_all(NOW)
    with pytest.raises(StorageError, match="uow_thread_violation"):
        retained.events(REFERENCE[0]["session_id"])


def test_commit_failure_leaves_no_ack_or_rows(setup, monkeypatch):
    db, intake = setup

    def fail(_self):
        raise StorageError("synthetic_commit_failure")

    monkeypatch.setattr(SqlAlchemyUnitOfWork, "commit", fail)
    with pytest.raises(StorageError, match="synthetic_commit_failure"):
        send(intake, REFERENCE[0])
    with db.engine.connect() as connection:
        assert connection.scalar(select(func.count()).select_from(PlaybackEventsRow)) == 0
