"""Pure append state; full policy-v1 reducer remains the cold/fallback oracle."""

from dataclasses import dataclass, replace
from math import floor

from mediamark.domain.playback import SessionProjection, StoredEvent
from mediamark.projection.reducer import POLICY_NAME, POLICY_VERSION, TERMINAL_TYPES, reduce_session


class FullReplayRequired(ValueError):
    pass


@dataclass(frozen=True)
class ReductionState:
    projection: SessionProjection = SessionProjection()
    previous: StoredEvent | None = None
    has_origin: bool = False
    recovery: tuple[int, str] | None = None
    raw_count: int = 0
    raw_ordinal: int = 0
    policy: tuple[int, str] = (POLICY_VERSION, POLICY_NAME)

    @classmethod
    def load(cls, rows: list[StoredEvent], recovery: tuple[int, str] | None = None):
        ordered = sorted(rows, key=lambda row: row.event.sequence)
        return cls(
            reduce_session(rows, recovery),
            ordered[-1] if ordered else None,
            bool(ordered and ordered[0].event.sequence == 0),
            recovery,
            len(ordered),
            max((row.ordinal for row in ordered), default=0),
        )

    def append(self, row: StoredEvent):
        if self.policy != (POLICY_VERSION, POLICY_NAME):
            raise FullReplayRequired("policy_changed")
        metadata = {
            "previous": row,
            "raw_count": self.raw_count + 1,
            "raw_ordinal": max(self.raw_ordinal, row.ordinal),
        }
        event = row.event
        previous = self.previous.event if self.previous else None
        if self.recovery is not None:
            raise FullReplayRequired("recovery_boundary")
        if previous and (
            (
                event.session_id,
                event.device_id,
                event.connector_instance_id,
                event.source,
                event.source_item_key,
                event.schema_version,
            )
            != (
                previous.session_id,
                previous.device_id,
                previous.connector_instance_id,
                previous.source,
                previous.source_item_key,
                previous.schema_version,
            )
        ):
            raise FullReplayRequired("checkpoint_binding")
        if previous and event.sequence <= previous.sequence:
            raise FullReplayRequired("not_a_tail_append")
        has_origin = self.has_origin if previous else event.sequence == 0
        if not has_origin:
            return replace(self, **metadata)
        old = self.projection
        flags = set(old.diagnostics)
        if old.ended_at is not None:
            flags.add("after_terminal")
            return replace(
                self, projection=replace(old, diagnostics=tuple(sorted(flags))), **metadata
            )
        active = old.active_time_ms
        if previous:
            elapsed = event.observed_monotonic_ms - previous.observed_monotonic_ms
            contradictory = (
                event.event_type in {"heartbeat", "seek"}
                and event.observed_state != previous.observed_state
            )
            if contradictory:
                flags.add("state_discontinuity")
            if event.sequence != previous.sequence + 1:
                flags.add("sequence_gap")
            if (
                event.sequence == previous.sequence + 1
                and previous.observed_state == "playing"
                and event.event_type in {"heartbeat", "pause", "stop", "end"}
                and previous.position_ms is not None
                and event.position_ms is not None
                and 0 < elapsed <= 5000
                and previous.playback_rate == event.playback_rate
                and not contradictory
            ):
                delta = event.position_ms - previous.position_ms
                if delta > 0 and abs(delta - elapsed * previous.playback_rate) <= 2000:
                    credited = delta / previous.playback_rate
                    active += elapsed if credited >= elapsed else floor(credited)
                else:
                    flags.add("position_discontinuity")
        terminal = event.event_type in TERMINAL_TYPES
        projected = SessionProjection(
            state="ended" if event.event_type == "end" else event.observed_state,
            started_at=old.started_at if previous else event.occurred_at,
            ended_at=event.occurred_at if terminal else None,
            last_sequence=event.sequence,
            position_ms=event.position_ms if event.position_ms is not None else old.position_ms,
            duration_ms=event.duration_ms if event.duration_ms is not None else old.duration_ms,
            active_time_ms=active,
            completed=event.event_type == "end" and event.end_evidence is not None,
            position_received_at=row.received_at
            if event.position_ms is not None
            else old.position_received_at,
            diagnostics=tuple(sorted(flags)),
        )
        return replace(self, projection=projected, has_origin=has_origin, **metadata)
