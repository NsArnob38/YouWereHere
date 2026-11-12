"""Conservative policy v1. No wall-clock durations or maximum-position tracking."""

from math import floor

from mediamark.domain.playback import SessionProjection, StoredEvent

POLICY_VERSION = 1
POLICY_NAME = "playback_v1_gap5000_tolerance2000"
TERMINAL_TYPES = frozenset({"stop", "end", "disconnect"})


def reduce_session(
    observations: list[StoredEvent],
    recovery: tuple[int, str] | None = None,
) -> SessionProjection:
    ordered = sorted(observations, key=lambda row: row.event.sequence)
    if not ordered or ordered[0].event.sequence != 0:
        return (
            SessionProjection(state="interrupted", ended_at=recovery[1])
            if recovery
            else SessionProjection()
        )
    state = "pending"
    start = ordered[0].event.occurred_at
    end = last = position = duration = receipt = None
    active = 0
    complete = False
    flags: set[str] = set()
    previous = None
    for row in ordered:
        event = row.event
        if end is not None or (recovery and event.sequence > recovery[0]):
            flags.add("after_terminal")
            continue
        if previous:
            a = previous.event
            dt = event.observed_monotonic_ms - a.observed_monotonic_ms
            contradictory = (
                event.event_type in {"heartbeat", "seek"}
                and event.observed_state != a.observed_state
            )
            if contradictory:
                flags.add("state_discontinuity")
            if event.sequence != a.sequence + 1:
                flags.add("sequence_gap")
            if (
                event.sequence == a.sequence + 1
                and a.observed_state == "playing"
                and event.event_type in {"heartbeat", "pause", "stop", "end"}
                and a.position_ms is not None
                and event.position_ms is not None
                and 0 < dt <= 5000
                and a.playback_rate == event.playback_rate
                and not contradictory
            ):
                dp = event.position_ms - a.position_ms
                if dp > 0 and abs(dp - dt * a.playback_rate) <= 2000:
                    elapsed = dp / a.playback_rate
                    # Cap before floor: an allowed subnormal rate can overflow
                    # division to infinity, but credit is still bounded by dt.
                    active += dt if elapsed >= dt else floor(elapsed)
                else:
                    flags.add("position_discontinuity")
        if event.position_ms is not None:
            position, receipt = event.position_ms, row.received_at
        if event.duration_ms is not None:
            duration = event.duration_ms
        last = event.sequence
        state = "ended" if event.event_type == "end" else event.observed_state
        if event.event_type in TERMINAL_TYPES:
            end = event.occurred_at
            complete = event.event_type == "end" and event.end_evidence is not None
        previous = row
    if recovery and end is None:
        state, end = "interrupted", recovery[1]
    return SessionProjection(
        state, start, end, last, position, duration, active, complete, receipt, tuple(sorted(flags))
    )
