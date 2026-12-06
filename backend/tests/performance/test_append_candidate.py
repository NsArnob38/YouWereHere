"""Differential design gate against unmodified policy-v1 full replay."""

import random
from dataclasses import replace

import pytest
from append_candidate import AppendCandidate, FullReplayRequired

from mediamark.domain.playback import PlaybackEvent, StoredEvent
from mediamark.projection.incremental import FullReplayRequired as RuntimeReplayRequired
from mediamark.projection.incremental import ReductionState
from mediamark.projection.reducer import reduce_session


@pytest.fixture(params=[AppendCandidate, ReductionState], ids=["prototype", "runtime"])
def kernel(request):
    return request.param, (
        FullReplayRequired if request.param is AppendCandidate else RuntimeReplayRequired
    )


def row(sequence, kind="heartbeat", state="playing", position=0, monotonic=0, rate=1.0):
    event = PlaybackEvent(
        schema_version=1,
        event_id=f"synthetic-{sequence}",
        session_id="synthetic-session",
        device_id="synthetic-device",
        connector_instance_id="synthetic-connector",
        source="simulation",
        source_item_key="synthetic-key",
        sequence=sequence,
        event_type=kind,
        occurred_at=f"2026-11-19T00:00:{sequence % 60:02}.000Z",
        observed_monotonic_ms=monotonic,
        position_ms=position,
        duration_ms=3600000 if sequence % 3 == 0 else None,
        playback_rate=rate,
        observed_state=state,
        reason="natural_end" if kind == "end" else "observed",
        end_evidence="player_signal" if kind == "end" else None,
    )
    return StoredEvent(event, sequence + 1, f"synthetic-receipt-{sequence}", "a" * 64)


@pytest.mark.parametrize("seed", range(24))
def test_every_random_prefix_matches_full_replay(seed, kernel):
    rng = random.Random(seed)
    observations = []
    candidate = kernel[0]()
    sequence = 0 if seed % 3 else 2  # Include missing origin snapshots.
    monotonic = position = 0
    for index in range(220):
        if index:
            sequence += rng.choice([1, 1, 1, 2])
            elapsed = rng.choice([0, 200, 1000, 5000, 5001])
            monotonic += elapsed
            position = max(0, position + rng.choice([-10000, 0, elapsed, elapsed * 2]))
        kind = "snapshot" if sequence == 0 else rng.choice(["play", "pause", "seek", "heartbeat"])
        state = {"play": "playing", "pause": "paused"}.get(kind, rng.choice(["playing", "paused"]))
        if index >= 210:
            kind = rng.choice([kind, "stop", "disconnect", "end"])
            state = {"stop": "stopped", "disconnect": "disconnected", "end": "stopped"}.get(
                kind, state
            )
        current = row(
            sequence,
            kind,
            state,
            None if index % 7 == 0 else position,
            monotonic,
            rng.choice([0.1, 0.5, 1.0, 2.0, 5e-324]),
        )
        observations.append(current)
        candidate = candidate.append(current)
        assert candidate.projection == reduce_session(observations)


@pytest.mark.parametrize("seed", range(12))
def test_late_insertions_trigger_full_replay_before_further_appends(seed, kernel):
    rng = random.Random(seed)
    values = [
        row(i, "snapshot" if i == 0 else "heartbeat", position=i * 200, monotonic=i * 200)
        for i in range(80)
    ]
    # A late terminal observation changes the effective prefix and diagnostics.
    values[31] = row(31, "stop", "stopped", None, 6200)
    rng.shuffle(values)
    seen, fallback = [], 0
    candidate = kernel[0]()
    for current in values:
        seen.append(current)
        try:
            candidate = candidate.append(current)
        except kernel[1]:
            fallback += 1
            candidate = kernel[0].load(seen)
        assert candidate.projection == reduce_session(seen)
    assert fallback > 0


@pytest.mark.parametrize("recovery_sequence", [0, 1, 7, 19])
def test_recovery_and_restart_checkpoints_require_full_loading(recovery_sequence, kernel):
    values = [
        row(i, "snapshot" if i == 0 else "heartbeat", position=i * 1000, monotonic=i * 1000)
        for i in range(20)
    ]
    recovery = (recovery_sequence, "2026-11-19T00:01:00.000Z")
    candidate = kernel[0].load(values, recovery)
    assert candidate.projection == reduce_session(values, recovery)
    with pytest.raises(kernel[1], match="recovery_boundary"):
        candidate.append(row(20, position=20000, monotonic=20000))


@pytest.mark.parametrize(
    "field,value",
    [
        ("session_id", "other-session"),
        ("device_id", "other-device"),
        ("connector_instance_id", "other-connector"),
        ("source_item_key", "other-key"),
        ("source", "other-source"),
        ("schema_version", 2),
    ],
)
def test_duplicate_and_binding_change_cannot_extend_a_checkpoint(field, value, kernel):
    start = row(0, "snapshot")
    candidate = kernel[0]().append(start)
    with pytest.raises(kernel[1], match="not_a_tail_append"):
        candidate.append(start)
    other = replace(row(1), event=replace(row(1).event, **{field: value}))
    with pytest.raises(kernel[1], match="checkpoint_binding"):
        candidate.append(other)
    assert candidate.projection == reduce_session([start])


@pytest.mark.parametrize("pause_at", [0, 50, 500, 9999])
def test_ten_thousand_observations_restore_last_non_null_receipt(pause_at, kernel):
    values = []
    candidate = kernel[0]()
    for i in range(10000):
        kind = "snapshot" if i == 0 else "pause" if i == pause_at else "heartbeat"
        state = "playing" if i < pause_at else "paused"
        current = row(i, kind, state, i * 200 if i <= pause_at else None, i * 200)
        values.append(current)
        candidate = candidate.append(current)
    assert candidate.projection == reduce_session(values)
    assert candidate.projection.position_received_at == f"synthetic-receipt-{pause_at}"
    # Checkpoint holds one previous observation and the projection, not full history.
    assert candidate.previous is values[-1]
