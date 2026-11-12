"""Canonical v1 content encoding; never hash raw transport formatting."""

import hashlib
import json

from mediamark.ingestion.events import PlaybackEventV1


def canonical_event_bytes(event: PlaybackEventV1) -> bytes:
    # Revalidate even objects made with Pydantic's unchecked model_copy/construct.
    validated = PlaybackEventV1.model_validate(event.wire_dict())
    return json.dumps(
        validated.wire_dict(),
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False,
        allow_nan=False,
    ).encode("utf-8")


def canonical_event_hash(event: PlaybackEventV1) -> str:
    return hashlib.sha256(canonical_event_bytes(event)).hexdigest()
