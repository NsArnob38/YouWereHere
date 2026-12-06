"""Real isolated database cache publication, replay and failure acceptance."""

from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from uuid import uuid4

import pytest
from sqlalchemy import insert, select, update
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session
from test_intake import CONNECTOR, DEVICE, NOW, REFERENCE, send, service

from mediamark.db.database import Database
from mediamark.db.errors import StorageError
from mediamark.db.models import PlayableItemsRow, PlaybackEventsRow
from mediamark.domain.playback import PlaybackError
from mediamark.ingestion.canonical import canonical_event_bytes, canonical_event_hash
from mediamark.ingestion.events import PlaybackEventV1
from mediamark.projection.incremental import ReductionState
from mediamark.projection.reducer import reduce_session
from mediamark.repositories.playback import SqlAlchemyPlaybackRepository


@pytest.fixture
def setup(tmp_path):
    with Database(tmp_path) as db:
        intake = service(db)
        intake.provision(DEVICE, CONNECTOR, "simulation")
        send(intake, REFERENCE[0])
        yield db, intake


def count(db):
    with db.engine.connect() as connection:
        return len(connection.execute(select(PlaybackEventsRow.event_id)).all())


def test_warm_append_and_history_do_not_reload_full_event_arrays(setup, monkeypatch):
    db, intake = setup

    def forbidden(*_args):
        raise AssertionError("full event scan on warm tail")

    monkeypatch.setattr(SqlAlchemyPlaybackRepository, "events", forbidden)
    send(intake, REFERENCE[1])
    history = intake.page("sessions", None, 50)["items"][0]
    assert history["position_ms"] == 2000 and history["active_time_ms"] == 2000
    state = db.reductions.get(REFERENCE[0]["session_id"])
    assert state.raw_count == 2 and state.raw_ordinal == 2
    assert state.projection.diagnostics == ()


@pytest.mark.parametrize("failure", ["reducer", "flush", "commit"])
def test_failed_write_never_publishes_and_exact_retry_retains_evidence(setup, monkeypatch, failure):
    db, intake = setup
    before = intake.page("progress", None, 50)
    with monkeypatch.context() as patch:
        if failure == "reducer":

            def fail(_rows):
                raise RuntimeError("synthetic reducer failure")

            broken = service(db, reducer=fail)
            expected = RuntimeError
        else:
            original = getattr(Session, failure)

            def fail(self, *args, **kwargs):
                if failure == "flush":
                    original(self, *args, **kwargs)
                raise SQLAlchemyError("synthetic write failure")

            patch.setattr(Session, failure, fail)
            broken, expected = intake, StorageError
        with pytest.raises(expected):
            send(broken, REFERENCE[1])
    assert count(db) == 1
    assert intake.page("progress", None, 50) == before
    cached = db.reductions.get(REFERENCE[0]["session_id"])
    assert cached is None or cached.raw_count == 1
    assert send(intake, REFERENCE[1])["status"] == "accepted"
    assert send(intake, REFERENCE[1])["status"] == "duplicate"
    assert count(db) == 2
    assert db.reductions.get(REFERENCE[0]["session_id"]).raw_count == 2


def test_read_only_population_publishes_at_clean_exit_not_before(setup):
    db, _ = setup
    identity = REFERENCE[0]["session_id"]
    db.reductions.clear()
    with db.uow() as work:
        work.playback.checkpoint(identity)
        assert not db.reductions.values
    assert identity in db.reductions.values
    db.reductions.clear()
    with pytest.raises(RuntimeError), db.uow() as work:
        work.playback.checkpoint(identity)
        raise RuntimeError("read interrupted")
    assert not db.reductions.values


def test_flushed_writer_default_rollback_cannot_publish_as_read_only(setup):
    db, intake = setup
    identity = REFERENCE[0]["session_id"]
    db.reductions.clear()
    with db.uow() as work:
        work.playback.label_source(identity, "Uncommitted label")
        assert not work._session.dirty  # Flush removed dirty rows; mutation tracking must persist.
        work.playback.checkpoint(identity)
        assert work.reductions.mutated
    assert not db.reductions.values
    assert intake.page("sessions", None, 50)["items"][0]["title"] == "Unmatched media"


def test_unknown_core_write_invalidates_previous_and_staged_cache(setup):
    db, intake = setup
    identity = REFERENCE[0]["session_id"]
    with db.uow() as work:
        work.playback.checkpoint(identity)
        work._session.execute(update(PlayableItemsRow).values(display_title="Uncommitted"))
        assert not db.reductions.values and not work.reductions.pending
        work.playback.checkpoint(identity)
        assert work.reductions.mutated
        work.rollback()
    assert not db.reductions.values
    assert intake.page("sessions", None, 50)["items"][0]["title"] == "Unmatched media"


def test_unknown_insert_between_append_and_projection_forces_full_gap_replay(setup):
    db, intake = setup
    identity = REFERENCE[0]["session_id"]
    second, first = (PlaybackEventV1.model_validate(REFERENCE[i]) for i in [2, 1])
    with db.uow() as work:
        from mediamark.domain.playback import PlaybackEvent

        stored = work.playback.append(
            PlaybackEvent(**second.wire_dict()),
            canonical_event_bytes(second).decode(),
            canonical_event_hash(second),
            NOW,
        )
        work._session.execute(
            insert(PlaybackEventsRow).values(
                event_id=first.event_id,
                schema_version=1,
                session_id=identity,
                sequence=1,
                event_type=first.event_type,
                occurred_at=first.occurred_at,
                received_at=NOW,
                observed_monotonic_ms=first.observed_monotonic_ms,
                position_ms=first.position_ms,
                duration_ms=first.duration_ms,
                payload_json=canonical_event_bytes(first).decode(),
                canonical_hash=canonical_event_hash(first),
            )
        )
        projected = work.playback.project_session(identity, stored, reduce_session)
        assert "sequence_gap" not in projected.diagnostics
        assert projected == reduce_session(work.playback.events(identity))
        # No commit: both raw observations and all staged checkpoint state disappear.
    assert count(db) == 1
    assert intake.page("sessions", None, 50)["items"][0]["position_ms"] == 0


def test_recovery_and_replay_preserve_cached_receipts_and_retry_precedence(setup):
    db, intake = setup
    send(intake, REFERENCE[1])
    before = intake.page("progress", None, 50)
    intake.recover()
    assert send(intake, REFERENCE[1])["status"] == "duplicate"
    with pytest.raises(PlaybackError, match="session_closed"):
        send(intake, REFERENCE[2])
    history = intake.page("sessions", None, 50)
    assert history["items"][0]["state"] == "interrupted"
    intake.replay()
    assert intake.page("sessions", None, 50) == history
    assert intake.page("progress", None, 50) == before
    assert db.reductions.get(REFERENCE[0]["session_id"]).recovery is not None


def test_same_uuids_in_separate_roots_and_reopen_never_share_cache(tmp_path):
    first = Database(tmp_path / "first")
    with first, Database(tmp_path / "second") as second:
        for db, position in [(first, 0), (second, 777)]:
            intake = service(db)
            intake.provision(DEVICE, CONNECTOR, "simulation")
            send(intake, REFERENCE[0] | {"position_ms": position})
            assert db.reductions.get(REFERENCE[0]["session_id"]).projection.position_ms == position
        assert first.reductions is not second.reductions
    assert not first.reductions.values
    with Database(tmp_path / "first") as reopened:
        assert not reopened.reductions.values
        assert service(reopened).page("sessions", None, 50)["items"][0]["position_ms"] == 0


def test_lru_eviction_and_disabled_cache_match_full_pages(tmp_path):
    with Database(tmp_path, cache_capacity=2) as db:
        intake = service(db)
        intake.provision(DEVICE, CONNECTOR, "simulation")
        for i in range(4):
            send(
                intake,
                REFERENCE[0]
                | {"session_id": str(uuid4()), "event_id": str(uuid4()), "position_ms": i},
            )
        assert len(db.reductions.values) == 2
        cached = intake.page("sessions", None, 50)
        assert len(db.reductions.values) <= 2
        db.reductions.capacity = 0
        db.reductions.clear()
        assert intake.page("sessions", None, 50) == cached
        assert not db.reductions.values


def test_concurrent_retries_and_readers_publish_one_committed_tail(setup):
    db, intake = setup

    def action(i):
        if i % 2:
            return send(intake, REFERENCE[1])["status"]
        return intake.page("sessions", None, 50)["items"][0]["position_ms"]

    with ThreadPoolExecutor(max_workers=4) as pool:
        results = list(pool.map(action, range(16)))
    assert results.count("accepted") == 1 and results.count("duplicate") == 7
    assert all(value in {0, 2000, "accepted", "duplicate"} for value in results)
    assert count(db) == 2
    assert db.reductions.get(REFERENCE[0]["session_id"]).raw_count == 2


def test_policy_or_binding_mismatch_reloads_authoritative_history(setup):
    db, intake = setup
    identity = REFERENCE[0]["session_id"]
    good = db.reductions.get(identity)
    for bad in [
        replace(good, policy=(99, "invalid")),
        replace(
            good,
            previous=replace(good.previous, event=replace(good.previous.event, device_id="wrong")),
        ),
    ]:
        db.reductions.put(identity, bad)
        assert intake.page("sessions", None, 50)["items"][0]["diagnostics"] == []
        assert db.reductions.get(identity) == good


def test_raw_watermark_advances_after_terminal_without_moving_bookmark(setup):
    db, intake = setup
    for event in REFERENCE[1:]:
        send(intake, event)
    identity = REFERENCE[0]["session_id"]
    before = intake.page("sessions", None, 50)
    suffix = REFERENCE[-1] | {
        "sequence": 8,
        "event_id": str(uuid4()),
        "observed_monotonic_ms": REFERENCE[-1]["observed_monotonic_ms"] + 1,
        "position_ms": 123,
    }
    send(intake, suffix)
    state = db.reductions.get(identity)
    assert state.previous.event.sequence == 8 and state.raw_count == 9
    assert state.projection.last_sequence == 7
    assert state.projection.position_ms == before["items"][0]["position_ms"]
    assert "after_terminal" in state.projection.diagnostics
    assert (
        state.projection
        == ReductionState.load([stored for stored in _events(db, identity)]).projection
    )


def _events(db, identity):
    with db.uow() as work:
        return work.playback.events(identity)


def test_unflushed_orm_write_prevents_read_only_publication(setup):
    db, _ = setup
    db.reductions.clear()
    with db.uow() as work:
        row = work._session.scalars(select(PlayableItemsRow)).first()
        row.display_title = "Uncommitted"
        work.playback.checkpoint(REFERENCE[0]["session_id"])
    assert not db.reductions.values
    with db.engine.connect() as connection:
        assert "reduction_view" not in connection.info


def test_noop_write_intent_is_not_read_only(setup):
    db, _ = setup
    db.reductions.clear()
    with db.uow() as work:
        work.playback.provision(DEVICE, CONNECTOR, "simulation")
        work.playback.checkpoint(REFERENCE[0]["session_id"])
    assert not db.reductions.values
