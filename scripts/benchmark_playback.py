"""Opt-in synthetic performance probe. Always uses a new temporary data root."""

import argparse
import json
import math
import platform
import sqlite3
import tempfile
import time
from pathlib import Path
from uuid import uuid4

from mediamark.db.database import Database
from mediamark.db.models import PlaybackEventsRow
from mediamark.ingestion.canonical import canonical_event_bytes, canonical_event_hash
from mediamark.ingestion.events import PlaybackEventV1
from mediamark.ingestion.service import IntakeService
from sqlalchemy import insert

NOW = "2026-11-11T00:00:00.000Z"


def observation(device, connector, session, key, sequence, terminal=False):
    return PlaybackEventV1(
        schema_version=1,
        event_id=str(uuid4()),
        session_id=session,
        device_id=device,
        connector_instance_id=connector,
        source="simulation",
        source_item_key=key,
        sequence=sequence,
        event_type="snapshot" if sequence == 0 else "stop" if terminal else "heartbeat",
        occurred_at=NOW,
        observed_monotonic_ms=sequence * 200,
        position_ms=sequence * 200,
        duration_ms=86400000,
        playback_rate=1.0,
        observed_state="stopped" if terminal else "playing",
        reason="startup" if sequence == 0 else "observed",
    )


def seed(db, intake, device, connector, events, session_events):
    """Fixture-only bulk insertion; canonical validated rows, then normal replay.

    Do not time this fixture preparation or describe it as intake throughput.
    The only caller creates/owns the temporary Database; no user root argument.
    """
    remaining = events
    while remaining:
        size = min(remaining, session_events)
        session, key = str(uuid4()), f"synthetic:{uuid4()}"
        intake.accept(
            observation(device, connector, session, key, 0), device, connector
        )
        rows = []
        for sequence in range(1, size):
            dto = observation(
                device,
                connector,
                session,
                key,
                sequence,
                terminal=remaining > size and sequence == size - 1,
            )
            rows.append(
                {
                    "event_id": dto.event_id,
                    "schema_version": 1,
                    "session_id": session,
                    "sequence": sequence,
                    "event_type": dto.event_type,
                    "occurred_at": NOW,
                    "received_at": NOW,
                    "observed_monotonic_ms": dto.observed_monotonic_ms,
                    "position_ms": dto.position_ms,
                    "duration_ms": dto.duration_ms,
                    "payload_json": canonical_event_bytes(dto).decode("utf-8"),
                    "canonical_hash": canonical_event_hash(dto),
                }
            )
        if rows:
            with db.uow() as work:
                # Fixture-only Core insertion, still under the owned writer UoW.
                work._session.execute(insert(PlaybackEventsRow.__table__), rows)
                work.commit()
        remaining -= size
    intake.replay()
    return session, key, size


def summary(values):
    ordered = sorted(values)
    return {
        "samples": len(values),
        "p50_ms": round(ordered[len(values) // 2], 3),
        "p95_ms": round(ordered[math.ceil(len(values) * 0.95) - 1], 3),
        "max_ms": round(ordered[-1], 3),
    }


def run(events=100000, session_events=200, samples=30, paced=True):
    if not (
        100 <= events <= 1000000
        and 2 <= session_events <= 50000
        and 5 <= samples <= 100
    ):
        raise ValueError("Invalid bounded benchmark dimensions")
    # No caller-supplied root: never open the user's database or data override.
    with (
        tempfile.TemporaryDirectory(prefix="mediamark-benchmark-") as root,
        Database(Path(root)) as db,
    ):
        intake = IntakeService(db.uow, lambda: NOW, lambda: str(uuid4()))
        device, connector = str(uuid4()), str(uuid4())
        intake.provision(device, connector, "simulation")
        session, key, sequence = seed(
            db, intake, device, connector, events, session_events
        )
        with db.engine.connect() as connection:
            assert (
                connection.exec_driver_sql(
                    "SELECT count(*) FROM playback_events"
                ).scalar()
                == events
            )
        timings = {"write": [], "sessions_page": [], "progress_page": []}
        write_starts = []
        for index in range(samples + 5):
            deadline = time.perf_counter() + (0.2 if paced else 0)
            dto = observation(device, connector, session, key, sequence + index)
            started = time.perf_counter()
            intake.accept(dto, device, connector)
            if index >= 5:
                write_starts.append(started)
                timings["write"].append((time.perf_counter() - started) * 1000)
            if paced:
                time.sleep(max(0, deadline - time.perf_counter()))
        # Separate read phase: expensive history reads must not silently reduce
        # the advertised writer cadence. This is not a concurrent-load test.
        for index in range(samples + 5):
            for name, action in [
                ("sessions_page", lambda: intake.page("sessions", None, 50)),
                ("progress_page", lambda: intake.page("progress", None, 50)),
            ]:
                started = time.perf_counter()
                action()
                if index >= 5:
                    timings[name].append((time.perf_counter() - started) * 1000)
        position = intake.page("sessions", None, 1)["items"][0]["position_ms"]
        assert position == (sequence + samples + 4) * 200
        with db.engine.connect() as connection:
            assert connection.exec_driver_sql("PRAGMA integrity_check").scalar() == "ok"
        result = {name: summary(values) for name, values in timings.items()}
        return {
            "environment": {
                "platform": platform.platform(),
                "machine": platform.machine(),
                "python": platform.python_version(),
                "sqlite": sqlite3.sqlite_version,
            },
            "seeded_events": events,
            "events_per_session": session_events,
            "requested_write_hz": 5 if paced else None,
            "achieved_write_hz": round(
                (samples - 1) / (write_starts[-1] - write_starts[0]), 3
            ),
            "load_mode": "separate sequential write and read phases",
            "warmups": 5,
            "page_size": 50,
            "measurements": result,
            "targets": {
                "write_p95_le_100ms": result["write"]["p95_ms"] <= 100,
                "pages_p95_le_250ms": all(
                    result[k]["p95_ms"] <= 250
                    for k in ["sessions_page", "progress_page"]
                ),
            },
        }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--events", type=int, default=100000)
    parser.add_argument("--session-events", type=int, default=200)
    parser.add_argument("--samples", type=int, default=30)
    args = parser.parse_args()
    print(json.dumps(run(args.events, args.session_events, args.samples), indent=2))
