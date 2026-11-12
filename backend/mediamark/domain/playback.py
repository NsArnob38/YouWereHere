"""Framework-free immutable playback evidence and reduction results."""

from dataclasses import dataclass


@dataclass(frozen=True)
class PlaybackEvent:
    schema_version: int
    event_id: str
    session_id: str
    device_id: str
    connector_instance_id: str
    source: str
    source_item_key: str
    sequence: int
    event_type: str
    occurred_at: str
    observed_monotonic_ms: int
    position_ms: int | None
    duration_ms: int | None
    playback_rate: float
    observed_state: str
    reason: str
    end_evidence: str | None = None


@dataclass(frozen=True)
class StoredEvent:
    event: PlaybackEvent
    ordinal: int
    received_at: str
    canonical_hash: str


@dataclass(frozen=True)
class SessionProjection:
    state: str = "pending"
    started_at: str | None = None
    ended_at: str | None = None
    last_sequence: int | None = None
    position_ms: int | None = None
    duration_ms: int | None = None
    active_time_ms: int = 0
    completed: bool = False
    position_received_at: str | None = None
    diagnostics: tuple[str, ...] = ()


class PlaybackError(ValueError):
    def __init__(self, code: str, status: int = 409):
        self.code = code
        self.status = status
        super().__init__(code)
