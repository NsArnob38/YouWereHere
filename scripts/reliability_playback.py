"""Opt-in, bounded synthetic concurrency and owned-process crash validation.

Normal entry points always allocate temporary roots; there is no data-root option.
Only this developer tool uses the private crash worker, never application startup.
"""

import argparse
import hashlib
import json
import platform
import sqlite3
import subprocess
import sys
import tempfile
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from queue import Queue
from uuid import uuid4

from benchmark_playback import NOW, observation, seed, summary
from mediamark.db.database import Database
from mediamark.db.errors import StorageError
from mediamark.db.models import PlaybackEventsRow
from mediamark.domain.playback import PlaybackError
from mediamark.ingestion.events import PlaybackEventV1
from mediamark.ingestion.service import IntakeService
from mediamark.repositories.unit_of_work import SqlAlchemyUnitOfWork
from sqlalchemy import select

STAGES = ("after_flush", "before_commit", "after_commit_before_ack")
MARKER = ".mediamark-reliability-fixture"
WARMUPS = 5


def service(db, uow=None):
    return IntakeService(uow or db.uow, lambda: NOW, lambda: str(uuid4()))


def pages(intake):
    result = {}
    for kind in ("sessions", "progress"):
        rows, cursor = [], None
        while True:
            page = intake.page(kind, cursor, 50)
            rows.extend(page["items"])
            cursor = page["next_cursor"]
            if cursor is None:
                break
        result[kind] = rows
    return result


def raw_evidence(db):
    """Stream all stored columns into a digest; disclose no bodies/IDs/receipts."""
    digest, count = hashlib.sha256(), 0
    with db.uow() as work:
        for row in work._session.execute(
            select(PlaybackEventsRow.__table__).order_by(
                PlaybackEventsRow.ingest_ordinal
            )
        ):
            digest.update(json.dumps(tuple(row), separators=(",", ":")).encode("utf-8"))
            digest.update(b"\n")
            count += 1
    return count, digest.hexdigest()


def assert_replay(db, intake):
    before, raw = pages(intake), raw_evidence(db)
    db.reductions.capacity = 0
    db.reductions.clear()
    intake.replay()
    assert pages(intake) == before, "full_replay_page_mismatch"
    assert raw_evidence(db) == raw, "immutable_evidence_changed"
    with db.engine.connect() as connection:
        assert connection.exec_driver_sql("PRAGMA integrity_check").scalar() == "ok"
        assert not connection.exec_driver_sql("PRAGMA foreign_key_check").all()
    return raw[0]


def paced_worker(action, rate, window, barrier, stop, warmups):
    barrier.wait(timeout=10)
    starts, elapsed, lag = [], [], []
    index = 0
    try:
        while time.perf_counter() < window[0] + window[1] and not stop.is_set():
            started = time.perf_counter()
            action(index)
            duration = time.perf_counter() - started
            starts.append(started)
            elapsed.append(duration * 1000)
            lag.append(duration > 1 / rate)
            index += 1
            stop.wait(max(0, 1 / rate - duration))
    except BaseException:
        stop.set()
        raise
    measured = elapsed[warmups:]
    assert measured, "insufficient_measurements"
    return {
        **summary(measured),
        "warmups": warmups,
        "total_operations": len(starts),
        "requested_hz": rate,
        "achieved_hz": round((len(starts) - 1) / (starts[-1] - starts[0]), 3)
        if len(starts) > 1
        else None,
        "operation_deadline_misses": sum(lag),
        "first_to_last_start_seconds": round(starts[-1] - starts[0], 3),
    }


def concurrent_profile(root, events, session_events, seconds, progress):
    with Database(root) as db:
        intake = service(db)
        device, connector = str(uuid4()), str(uuid4())
        intake.provision(device, connector, "simulation")
        progress(f"seeding {events} events, {session_events} per session")
        session, key, sequence = seed(
            db, intake, device, connector, events, session_events
        )
        assert raw_evidence(db)[0] == events
        db.reductions.clear()
        cold = {}
        for kind in ("sessions", "progress"):
            started = time.perf_counter()
            intake.page(kind, None, 50)
            cold[kind + "_page_ms"] = round((time.perf_counter() - started) * 1000, 3)
        latest_lock, latest = threading.Lock(), []
        duplicate_retries = [0]
        stop, window = threading.Event(), [0.0, seconds]
        barrier = threading.Barrier(
            5, action=lambda: window.__setitem__(0, time.perf_counter())
        )

        def write(index):
            dto = observation(device, connector, session, key, sequence + index)
            receipt = intake.accept(dto, device, connector)
            assert receipt["status"] == "accepted"
            with latest_lock:
                latest[:] = [dto, receipt]
            if index % 150 == 0:
                progress(f"{session_events}/session: concurrent writes/reads running")

        def retry(_index):
            with latest_lock:
                value = latest.copy()
            if value:
                dto, receipt = value
                result = intake.accept(dto, device, connector)
                assert result == receipt | {"status": "duplicate"}
                duplicate_retries[0] += 1

        with ThreadPoolExecutor(max_workers=4) as pool:
            jobs = {
                "write": pool.submit(
                    paced_worker, write, 5, window, barrier, stop, WARMUPS
                ),
                "sessions_page": pool.submit(
                    paced_worker,
                    lambda _i: intake.page("sessions", None, 50),
                    5,
                    window,
                    barrier,
                    stop,
                    WARMUPS,
                ),
                "progress_page": pool.submit(
                    paced_worker,
                    lambda _i: intake.page("progress", None, 50),
                    5,
                    window,
                    barrier,
                    stop,
                    WARMUPS,
                ),
                "retry_attempt": pool.submit(
                    paced_worker, retry, 1, window, barrier, stop, 0
                ),
            }
            barrier.wait(timeout=10)
            metrics = {name: future.result() for name, future in jobs.items()}
        actual_seconds = time.perf_counter() - window[0]
        written = metrics["write"]["total_operations"]
        last = intake.page("sessions", None, 1)["items"][0]
        assert (
            last["id"] == session
            and last["position_ms"] == (sequence + written - 1) * 200
        )
        count = assert_replay(db, intake)
        assert count == events + written, "retry_created_extra_events"
        return {
            "seeded_events": events,
            "events_per_session": session_events,
            "requested_seconds": seconds,
            "elapsed_seconds": round(actual_seconds, 3),
            "page_size": 50,
            "cold_read_ms": cold,
            "workers": metrics,
            "duplicate_retries": duplicate_retries[0],
            "final_events": count,
            "full_replay_all_pages_equal": True,
            "immutable_evidence_unchanged": True,
            "integrity_and_foreign_keys_ok": True,
            "targets": {
                "write_p95_le_100ms": metrics["write"]["p95_ms"] <= 100,
                "pages_p95_le_250ms": all(
                    metrics[k]["p95_ms"] <= 250
                    for k in ("sessions_page", "progress_page")
                ),
            },
        }


def crash_worker():
    """A private, nonce-marked fixture bootstrap; never accept a root CLI option."""
    line = sys.stdin.buffer.readline(16385)
    if len(line) > 16384:
        raise ValueError("invalid_fixture_bootstrap")
    config = json.loads(line)
    root, stage = Path(config["root"]), config["stage"]
    marker = root / MARKER
    if (
        stage not in STAGES
        or not root.is_absolute()
        or root.is_symlink()
        or not marker.is_file()
        or marker.is_symlink()
        or marker.read_text("utf-8") != config["nonce"]
        or len(config["nonce"]) != 32
    ):
        raise ValueError("unowned_fixture")
    dto = PlaybackEventV1.model_validate(config["event"])
    with Database(root) as db:
        intake = service(db)
        intake.page("sessions", None, 50)
        prior = db.reductions.get(dto.session_id)
        assert prior is not None and prior.raw_count == dto.sequence

        def ready():
            print(json.dumps({"stage": stage, "warm_cache": True}), flush=True)
            # Parent kills this exact Popen process. A lost parent cannot leave it forever.
            threading.Event().wait(45)
            raise TimeoutError("parent_did_not_terminate_fixture")

        class CrashWork(SqlAlchemyUnitOfWork):
            def commit(self):
                if stage == "before_commit":
                    state = self.reductions.pending[dto.session_id]
                    assert state.raw_count == dto.sequence + 1
                    assert db.reductions.get(dto.session_id) is None
                    ready()
                super().commit()
                if stage == "after_commit_before_ack":
                    assert (
                        db.reductions.get(dto.session_id).raw_count == dto.sequence + 1
                    )
                    ready()

        def after_flush(rows):
            assert (
                len(rows) == dto.sequence + 1
            )  # Event flush occurred in the real writer UoW.
            ready()

        actor = IntakeService(
            lambda: CrashWork(db),
            lambda: NOW,
            lambda: str(uuid4()),
            **({"reducer": after_flush} if stage == "after_flush" else {}),
        )
        actor.accept(dto, dto.device_id, dto.connector_instance_id)
    raise AssertionError("fixture_was_not_terminated")


def crash_check(root, stage, event_count):
    root.mkdir()
    nonce = uuid4().hex
    (root / MARKER).write_text(nonce, encoding="utf-8")
    device, connector = str(uuid4()), str(uuid4())
    with Database(root) as db:
        intake = service(db)
        intake.provision(device, connector, "simulation")
        session, key, sequence = seed(
            db, intake, device, connector, event_count, event_count
        )
        baseline = raw_evidence(db)
    dto = observation(device, connector, session, key, sequence)
    process = subprocess.Popen(
        [sys.executable, str(Path(__file__).resolve()), "--crash-worker"],
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.DEVNULL,
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
    )
    try:
        process.stdin.write(
            json.dumps(
                {
                    "root": str(root),
                    "nonce": nonce,
                    "stage": stage,
                    "event": dto.wire_dict(),
                }
            ).encode("utf-8")
            + b"\n"
        )
        process.stdin.close()
        lines = Queue()
        threading.Thread(
            target=lambda: lines.put(process.stdout.readline(4097)), daemon=True
        ).start()
        ready = json.loads(lines.get(timeout=35))
        assert ready == {"stage": stage, "warm_cache": True}
        try:
            with Database(root):
                raise AssertionError("lease_not_exclusive")
        except StorageError as error:
            assert str(error) == "storage_in_use"
        process.kill()  # Only the child created above; never enumerate/kill user processes.
        process.wait(timeout=10)
        assert process.returncode != 0
    finally:
        if process.poll() is None:
            process.kill()
            process.wait(timeout=10)
        process.stdout.close()
    committed = stage == "after_commit_before_ack"
    # TerminateProcess/wait can precede final Windows file/lock cleanup. Probe only
    # this owned fixture, disclose every failed startup, and never delete WAL/locks.
    reopen_started, startup_failures = time.perf_counter(), []
    while True:
        try:
            reopened = Database(root)
            break
        except StorageError as error:
            code = str(error)
            startup_failures.append(code)
            if code not in {"storage_in_use", "storage_initialization_failed"} or (
                time.perf_counter() - reopen_started >= 2
            ):
                raise
            time.sleep(0.025)
    reopen_ms = (time.perf_counter() - reopen_started) * 1000
    with reopened as db:
        assert not db.reductions.values
        intake = service(db)
        raw = raw_evidence(db)
        assert raw[0] == event_count + int(committed)
        if not committed:
            assert raw == baseline, "uncommitted_evidence_survived"
        before = intake.page("sessions", None, 1)["items"][0]
        assert before["position_ms"] == (sequence if committed else sequence - 1) * 200
        started = time.perf_counter()
        intake.recover()  # Same recovery entry point used by service startup, before new evidence.
        recovery_ms = (time.perf_counter() - started) * 1000
        recovered = intake.page("sessions", None, 1)["items"][0]
        assert recovered["state"] == "interrupted" and not recovered["completed"]
        for field in ("position_ms", "active_time_ms", "duration_ms"):
            assert recovered[field] == before[field], (
                "recovery_changed_observed_evidence"
            )
        if committed:
            assert intake.accept(dto, device, connector)["status"] == "duplicate"
        else:
            try:
                intake.accept(dto, device, connector)
                raise AssertionError("old_epoch_accepted_after_recovery")
            except PlaybackError as error:
                assert str(error) == "session_closed"
        assert raw_evidence(db) == raw
        next_epoch = observation(device, connector, str(uuid4()), key, 0).model_copy(
            update={"position_ms": recovered["position_ms"]},
        )
        intake.accept(next_epoch, device, connector)
        new = intake.page("sessions", None, 1)["items"][0]
        assert (
            new["active_time_ms"] == 0
            and new["position_ms"] == recovered["position_ms"]
        )
        assert assert_replay(db, intake) == raw[0] + 1
        return {
            "stage": stage,
            "seeded_events": event_count,
            "committed_tail_survived": committed,
            "uncommitted_tail_absent": not committed,
            "warm_cache_at_termination": True,
            "lease_released_after_kill": True,
            "recovery_ms": round(recovery_ms, 3),
            "reopen_ms_including_cleanup_retries": round(reopen_ms, 3),
            "startup_retry_codes": startup_failures,
            "bookmark_and_observed_time_preserved": True,
            "retry": "duplicate" if committed else "session_closed_requires_new_epoch",
            "full_replay_all_pages_equal": True,
            "immutable_evidence_unchanged": True,
        }


def run(
    events=100000,
    session_sizes=(200, 10000),
    seconds=120,
    crash_events=10000,
    progress=None,
):
    if (
        type(events) is not int
        or not 100 <= events <= 1000000
        or type(seconds) not in (int, float)
        or not 2 <= seconds <= 600
        or not 1 <= len(session_sizes) <= 2
        or any(
            type(size) is not int or not 2 <= size <= min(events, 50000)
            for size in session_sizes
        )
        or type(crash_events) is not int
        or not 2 <= crash_events <= 50000
    ):
        raise ValueError("invalid_bounded_reliability_dimensions")
    progress = progress or (lambda _message: None)
    # Deliberately ignore MEDIAMARK_DATA_DIR; no caller-supplied root is supported.
    with tempfile.TemporaryDirectory(prefix="mediamark-reliability-") as directory:
        root = Path(directory)
        profiles = [
            concurrent_profile(root / f"profile-{i}", events, size, seconds, progress)
            for i, size in enumerate(session_sizes)
        ]
        crashes = []
        for stage in STAGES:
            progress(f"owned-process termination: {stage}")
            crashes.append(crash_check(root / stage, stage, crash_events))
    return {
        "environment": {
            "platform": platform.platform(),
            "python": platform.python_version(),
            "sqlite": sqlite3.sqlite_version,
        },
        "mode": "bounded concurrent service soak and deterministic owned-process termination",
        "profiles": profiles,
        "crashes": crashes,
        "limits": "Not HTTP/native UI, power-loss, hours-long endurance or clean-machine proof",
    }


if __name__ == "__main__":
    if sys.argv[1:] == ["--crash-worker"]:
        crash_worker()
    else:
        parser = argparse.ArgumentParser(description=__doc__)
        parser.add_argument("--seconds", type=float, default=120)
        parser.add_argument("--events", type=int, default=100000)
        parser.add_argument(
            "--session-events", type=int, nargs="+", default=[200, 10000]
        )
        parser.add_argument("--crash-events", type=int, default=10000)
        args = parser.parse_args()
        result = run(
            args.events,
            tuple(args.session_events),
            args.seconds,
            args.crash_events,
            progress=lambda message: print(message, file=sys.stderr, flush=True),
        )
        print(json.dumps(result, indent=2))
