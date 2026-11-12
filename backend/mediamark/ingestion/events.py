"""Strict v1 transport DTO and bounded JSON decoding, independent of HTTP/storage."""

import json
import re
from datetime import datetime
from typing import Annotated, Literal, Self

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

MAX_EVENT_BYTES = 16 * 1024
MAX_SAFE_INTEGER = 9007199254740991
UUID_PATTERN = r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}"
UTC_PATTERN = r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}\.[0-9]{3}Z"
Milliseconds = Annotated[int, Field(ge=0, le=MAX_SAFE_INTEGER)]
CanonicalUUID = Annotated[str, Field(pattern=f"^{UUID_PATTERN}$")]
EventType = Literal["snapshot", "play", "pause", "heartbeat", "seek", "stop", "end", "disconnect"]
ObservedState = Literal["playing", "paused", "stopped", "disconnected"]


class PlaybackEventV1(BaseModel):
    """Immutable normalized evidence. No database/session-history checks happen here."""

    model_config = ConfigDict(
        strict=True,
        extra="forbid",
        frozen=True,
        allow_inf_nan=False,
        hide_input_in_errors=True,
        revalidate_instances="always",
    )

    schema_version: Annotated[int, Field(ge=1, le=1)]
    event_id: CanonicalUUID
    session_id: CanonicalUUID
    device_id: CanonicalUUID
    connector_instance_id: CanonicalUUID
    source: Annotated[str, Field(pattern=r"^[a-z][a-z0-9_]{0,31}$")]
    source_item_key: Annotated[str, Field(min_length=1, max_length=512, repr=False)]
    sequence: Annotated[int, Field(ge=0, le=2147483647)]
    event_type: EventType
    occurred_at: Annotated[str, Field(pattern=f"^{UTC_PATTERN}$")]
    observed_monotonic_ms: Milliseconds
    position_ms: Milliseconds | None
    duration_ms: Annotated[int, Field(ge=1, le=MAX_SAFE_INTEGER)] | None
    playback_rate: Annotated[float, Field(gt=0, le=16)]
    observed_state: ObservedState
    reason: Literal[
        "observed", "user_action", "file_changed", "connection_lost", "natural_end", "startup"
    ]
    end_evidence: Literal["player_signal", "near_end_observations"] | None = None

    @field_validator("event_id", "session_id", "device_id", "connector_instance_id")
    @classmethod
    def canonical_uuid(cls, value: str) -> str:
        if re.fullmatch(UUID_PATTERN, value) is None:
            raise ValueError("Expected a canonical lowercase UUID")
        return value

    @field_validator("source")
    @classmethod
    def adapter_name(cls, value: str) -> str:
        if re.fullmatch(r"[a-z][a-z0-9_]{0,31}", value) is None:
            raise ValueError("Invalid adapter name")
        return value

    @field_validator("source_item_key")
    @classmethod
    def unicode_key(cls, value: str) -> str:
        # Lone surrogate code points have no UTF-8 representation.
        try:
            value.encode("utf-8")
        except UnicodeEncodeError:
            raise ValueError("Expected valid Unicode text") from None
        return value

    @field_validator("occurred_at")
    @classmethod
    def canonical_timestamp(cls, value: str) -> str:
        if re.fullmatch(UTC_PATTERN, value) is None:
            raise ValueError("Expected millisecond UTC timestamp")
        datetime.strptime(value, "%Y-%m-%dT%H:%M:%S.%fZ")
        return value

    @field_validator("playback_rate", mode="before")
    @classmethod
    def numeric_rate(cls, value: object) -> float:
        if type(value) not in (int, float):
            raise ValueError("Expected a finite numeric playback rate")
        try:
            return float(value)
        except OverflowError:
            raise ValueError("Playback rate out of range") from None

    @model_validator(mode="before")
    @classmethod
    def evidence_not_null(cls, value: object) -> object:
        if isinstance(value, dict) and "end_evidence" in value and value["end_evidence"] is None:
            raise ValueError("End evidence must be omitted or a known value")
        return value

    @model_validator(mode="after")
    def observation_rules(self) -> Self:
        if self.sequence == 0:
            if self.event_type != "snapshot" or self.observed_monotonic_ms != 0:
                raise ValueError("Sequence zero requires snapshot and zero monotonic time")
        elif self.event_type == "snapshot":
            raise ValueError("Snapshot requires sequence zero")
        allowed = {
            "snapshot": ("playing", "paused"),
            "heartbeat": ("playing", "paused"),
            "seek": ("playing", "paused"),
            "play": ("playing",),
            "pause": ("paused",),
            "stop": ("stopped",),
            "end": ("stopped",),
            "disconnect": ("disconnected",),
        }
        if self.observed_state not in allowed[self.event_type]:
            raise ValueError("Event type and observed state disagree")
        if self.event_type == "end":
            if self.end_evidence is None or self.reason != "natural_end":
                raise ValueError("End requires natural-end reason and explicit evidence")
        elif self.end_evidence is not None:
            raise ValueError("Only end may carry end evidence")
        return self

    def wire_dict(self) -> dict[str, object]:
        """Preserve required nulls while omitting the absent optional evidence key."""
        return self.model_dump(exclude={"end_evidence"} if self.end_evidence is None else set())


class EventDecodeError(ValueError):
    """Stable sanitized decoding failure, safe for future transport error mapping."""

    def __init__(self, code: str) -> None:
        self.code = code
        super().__init__(code)


def _object(pairs: list[tuple[str, object]]) -> dict[str, object]:
    result: dict[str, object] = {}
    for key, value in pairs:
        if key in result:
            raise EventDecodeError("duplicate_json_key")
        result[key] = value
    return result


def _nonfinite(_: str) -> None:
    raise EventDecodeError("invalid_json")


def parse_event_json(payload: bytes | str) -> PlaybackEventV1:
    """Decode at most 16 KiB UTF-8 without duplicate-key/NaN ambiguity.

    ValidationError is intentionally distinct from a decoding error. Future API
    handlers must map either to sanitized errors, never serialize input details.
    In-process producers use PlaybackEventV1.model_validate on native dictionaries.
    """
    try:
        raw = payload.encode("utf-8") if isinstance(payload, str) else payload
        if len(raw) > MAX_EVENT_BYTES:
            raise EventDecodeError("event_too_large")
        decoded = json.loads(
            raw.decode("utf-8"), object_pairs_hook=_object, parse_constant=_nonfinite
        )
    except (UnicodeError, json.JSONDecodeError, RecursionError, ValueError) as exc:
        if isinstance(exc, EventDecodeError):
            raise
        raise EventDecodeError("invalid_json") from None
    return PlaybackEventV1.model_validate(decoded)
