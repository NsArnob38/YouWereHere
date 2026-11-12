from dataclasses import replace

import pytest

from mediamark.domain.playback import PlaybackEvent, StoredEvent
from mediamark.projection.reducer import reduce_session


def observation(
    sequence=0, kind="snapshot", state="playing", position=0, monotonic=0, rate=1.0, **kwargs
):
    event = PlaybackEvent(
        1,
        f"event-{sequence}",
        "session",
        "device",
        "connector",
        "synthetic",
        "key",
        sequence,
        kind,
        "2026-10-28T00:00:00.000Z",
        monotonic,
        position,
        None,
        rate,
        state,
        "observed",
        **kwargs,
    )
    return StoredEvent(event, sequence + 1, f"receipt-{sequence}", "a" * 64)


@pytest.mark.parametrize(
    "kind,state,dp,dt,rate_a,rate_b,expected",
    [
        ("heartbeat", "playing", 2000, 2000, 1.0, 1.0, 2000),
        ("pause", "paused", 3000, 3000, 1.0, 1.0, 3000),
        ("stop", "stopped", 2000, 2000, 1.0, 1.0, 2000),
        ("seek", "playing", 100000, 2000, 1.0, 1.0, 0),
        ("play", "playing", 2000, 2000, 1.0, 1.0, 0),
        ("disconnect", "disconnected", 2000, 2000, 1.0, 1.0, 0),
        ("heartbeat", "paused", 2000, 2000, 1.0, 1.0, 0),
        ("heartbeat", "playing", -1000, 2000, 1.0, 1.0, 0),
        ("heartbeat", "playing", 0, 2000, 1.0, 1.0, 0),
        ("heartbeat", "playing", 9000, 2000, 1.0, 1.0, 0),
        ("heartbeat", "playing", 5000, 5000, 1.0, 1.0, 5000),
        ("heartbeat", "playing", 5001, 5001, 1.0, 1.0, 0),
        ("heartbeat", "playing", 2000, 0, 1.0, 1.0, 0),
        ("heartbeat", "playing", 4000, 2000, 2.0, 2.0, 2000),
        ("heartbeat", "playing", 1000, 2000, 0.5, 0.5, 2000),
        ("heartbeat", "playing", 2000, 2000, 1.0, 2.0, 0),
        ("heartbeat", "playing", 1000, 2000, 1.0, 1.0, 1000),
        ("heartbeat", "playing", 1, 1000, 5e-324, 5e-324, 1000),
        ("heartbeat", "playing", 100, 1000, 0.1, 0.1, 1000),
    ],
)
def test_interval_evidence(kind, state, dp, dt, rate_a, rate_b, expected):
    start = observation(position=100000, rate=rate_a)
    end = observation(1, kind, state, 100000 + dp, dt, rate_b)
    assert reduce_session([end, start]).active_time_ms == expected


def test_pause_seek_null_duration_and_receipt_provenance():
    start = observation(position=9000)
    pause = observation(1, "pause", "paused", 10000, 1000)
    seek = observation(2, "seek", "paused", 100, 8000)
    stop = observation(3, "stop", "stopped", None, 10000)
    rows = [start, pause, seek, stop]
    projected = reduce_session(rows)
    assert projected.position_ms == 100 and projected.active_time_ms == 1000
    assert projected.position_received_at == "receipt-2"
    skewed = [
        replace(
            row,
            event=replace(
                row.event, occurred_at=f"2026-10-{28 - row.event.sequence:02}T00:00:00.000Z"
            ),
        )
        for row in rows
    ]
    assert reduce_session(skewed).active_time_ms == projected.active_time_ms


def test_gap_and_terminal_suffix():
    start = observation()
    gap = observation(2, "heartbeat", "playing", 2000, 2000)
    assert "sequence_gap" in reduce_session([start, gap]).diagnostics
    end = observation(1, "end", "stopped", 1000, 1000, end_evidence="player_signal")
    projected = reduce_session([start, end, gap])
    assert (
        projected.completed and projected.position_ms == 1000 and projected.active_time_ms == 1000
    )
    assert "after_terminal" in projected.diagnostics


def test_recovery_is_terminal_without_playback_evidence():
    snapshot = observation()
    heartbeat = observation(1, "heartbeat", "playing", 1000, 1000)
    projected = reduce_session([snapshot, heartbeat], (0, "recovered"))
    assert projected.state == "interrupted" and projected.active_time_ms == 0
    assert projected.position_ms == 0 and not projected.completed
    assert reduce_session([heartbeat], (1, "recovered")).state == "interrupted"
    assert reduce_session([heartbeat]).state == "pending"
