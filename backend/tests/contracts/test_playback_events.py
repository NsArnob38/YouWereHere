"""Shared-schema agreement and strict typed event/canonicalization boundaries."""

import hashlib
import json
from itertools import product
from pathlib import Path

import pytest
from jsonschema import Draft202012Validator, FormatChecker
from pydantic import ValidationError

from mediamark.ingestion.canonical import canonical_event_bytes, canonical_event_hash
from mediamark.ingestion.events import (
    MAX_EVENT_BYTES,
    EventDecodeError,
    PlaybackEventV1,
    parse_event_json,
)

CONTRACT = Path(__file__).resolve().parents[3] / "packages/event-contracts"
REFERENCE = json.loads((CONTRACT / "fixtures/valid-sequence.json").read_text("utf-8"))
INVALID = json.loads((CONTRACT / "fixtures/invalid-events.json").read_text("utf-8"))
SCHEMA = Draft202012Validator(
    json.loads((CONTRACT / "playback-event.v1.schema.json").read_text("utf-8")),
    format_checker=FormatChecker(),
)


def accept_both(payload):
    SCHEMA.validate(payload)
    model = PlaybackEventV1.model_validate(payload)
    assert parse_event_json(json.dumps(payload)) == model
    assert parse_event_json(json.dumps(payload).encode()) == model
    assert model.wire_dict() == payload
    return model


def reject_both(payload):
    assert list(SCHEMA.iter_errors(payload))
    with pytest.raises(ValidationError):
        PlaybackEventV1.model_validate(payload)
    with pytest.raises(ValidationError):
        parse_event_json(json.dumps(payload))


@pytest.mark.parametrize("payload", REFERENCE, ids=lambda event: str(event["sequence"]))
def test_shared_reference(payload):
    accept_both(payload)


@pytest.mark.parametrize("case", INVALID, ids=lambda case: case["name"])
def test_shared_invalid(case):
    reject_both(case["event"])


@pytest.mark.parametrize(
    "kind,state",
    list(
        product(
            ("snapshot", "play", "pause", "heartbeat", "seek", "stop", "end", "disconnect"),
            ("playing", "paused", "stopped", "disconnected"),
        )
    ),
)
def test_all_event_state_pairs(kind, state):
    payload = REFERENCE[0] | {"event_type": kind, "observed_state": state}
    if kind != "snapshot":
        payload |= {"sequence": 1, "observed_monotonic_ms": 1}
    if kind == "end":
        payload |= {"reason": "natural_end", "end_evidence": "player_signal"}
    valid_states = {
        "snapshot": {"playing", "paused"},
        "heartbeat": {"playing", "paused"},
        "seek": {"playing", "paused"},
        "play": {"playing"},
        "pause": {"paused"},
        "stop": {"stopped"},
        "end": {"stopped"},
        "disconnect": {"disconnected"},
    }
    (accept_both if state in valid_states[kind] else reject_both)(payload)


@pytest.mark.parametrize(
    "field,value",
    [
        ("sequence", -1),
        ("sequence", 2147483648),
        ("observed_monotonic_ms", -1),
        ("observed_monotonic_ms", 9007199254740992),
        ("position_ms", -1),
        ("position_ms", 9007199254740992),
        ("duration_ms", 0),
        ("duration_ms", 9007199254740992),
        ("schema_version", 0),
        ("schema_version", 2),
        ("playback_rate", 0),
        ("playback_rate", -1),
        ("playback_rate", 16.01),
        ("source", "Upper"),
        ("source", "a\n"),
        ("source", "a" * 33),
        ("source_item_key", ""),
        ("source_item_key", "x" * 513),
        ("event_id", "ABCDEF00-0000-4000-8000-000000000000"),
        ("session_id", "20000000000040008000000000000001"),
        ("device_id", "30000000-0000-4000-8000-000000000001\n"),
        ("connector_instance_id", "not-a-uuid"),
        ("occurred_at", "2026-10-27T10:00:00Z"),
        ("occurred_at", "2026-10-27T10:00:00.000+00:00"),
        ("occurred_at", "2026-10-27T10:00:00.0000Z"),
        ("occurred_at", "2026-10-27T24:00:00.000Z"),
        ("occurred_at", "2025-02-29T10:00:00.000Z"),
        ("reason", "unknown"),
        ("event_type", "unknown"),
        ("end_evidence", None),
        ("end_evidence", "player_signal"),
        ("sequence", 1),
        ("observed_monotonic_ms", 1),
        ("password", "synthetic-secret"),
        ("received_at", "forbidden"),
        ("ingest_ordinal", 1),
        ("canonical_hash", "forbidden"),
        ("file_path", "synthetic-forbidden"),
        ("source_url", "synthetic-forbidden"),
    ],
)
def test_invalid_field_boundaries(field, value):
    reject_both(REFERENCE[0] | {field: value})


@pytest.mark.parametrize("field", REFERENCE[0].keys())
def test_required_fields(field):
    payload = REFERENCE[0].copy()
    del payload[field]
    reject_both(payload)


@pytest.mark.parametrize(
    "field",
    [
        "schema_version",
        "sequence",
        "observed_monotonic_ms",
        "position_ms",
        "duration_ms",
    ],
)
@pytest.mark.parametrize("value", [True, False, "1", 1.0])
def test_no_integer_coercion(field, value):
    # JSON Schema treats 1.0 as an integer; this contract intentionally requires
    # actual integer JSON tokens/native ints at the typed boundary.
    with pytest.raises(ValidationError):
        PlaybackEventV1.model_validate(REFERENCE[0] | {field: value})
    with pytest.raises(ValidationError):
        parse_event_json(json.dumps(REFERENCE[0] | {field: value}))


@pytest.mark.parametrize("value", [True, "1", float("inf"), float("-inf"), float("nan"), 10**400])
def test_rate_is_finite_numeric(value):
    with pytest.raises(ValidationError):
        PlaybackEventV1.model_validate(REFERENCE[0] | {"playback_rate": value})


@pytest.mark.parametrize("evidence", ["player_signal", "near_end_observations"])
def test_end_requires_evidence_and_natural_reason(evidence):
    payload = REFERENCE[-1] | {
        "event_type": "end",
        "reason": "natural_end",
        "end_evidence": evidence,
    }
    accept_both(payload)
    reject_both(payload | {"reason": "observed"})
    del payload["end_evidence"]
    reject_both(payload)


def test_limits_nulls_unicode_and_no_speculative_cross_field_restrictions():
    accept_both(
        REFERENCE[0]
        | {
            "position_ms": None,
            "duration_ms": None,
            "source_item_key": "বাংলা 🎬" * 64,
            "playback_rate": 16,
        }
    )
    accept_both(
        REFERENCE[1]
        | {
            "sequence": 2147483647,
            "observed_monotonic_ms": 9007199254740991,
            "position_ms": 9007199254740991,
            "duration_ms": 1,
            "occurred_at": "2024-02-29T00:00:00.000Z",
            "playback_rate": 0.5,
        }
    )
    # History-dependent binding/neighbor/terminal checks belong to B-015.
    accept_both(REFERENCE[1] | {"sequence": 5, "observed_monotonic_ms": 0})
    with pytest.raises(ValidationError):
        PlaybackEventV1.model_validate(REFERENCE[0] | {"source_item_key": "\ud800"})


@pytest.mark.parametrize(
    "payload,code",
    [
        (b"{}" + b" " * MAX_EVENT_BYTES, "event_too_large"),
        (b"\xff", "invalid_json"),
        ('"\ud800"', "invalid_json"),
        ('{"a":1,"a":2}', "duplicate_json_key"),
        ('{"playback_rate":NaN}', "invalid_json"),
        ('{"playback_rate":Infinity}', "invalid_json"),
        ('{"playback_rate":-Infinity}', "invalid_json"),
        ("{", "invalid_json"),
        ("[" * 2000, "invalid_json"),
    ],
)
def test_bounded_unambiguous_json(payload, code):
    with pytest.raises(EventDecodeError) as error:
        parse_event_json(payload)
    assert error.value.code == code
    assert str(error.value) == code


def test_exact_byte_limit_and_overflow_number():
    raw = json.dumps(REFERENCE[0]).encode()
    assert parse_event_json(raw + b" " * (MAX_EVENT_BYTES - len(raw))).sequence == 0
    with pytest.raises(EventDecodeError, match="event_too_large"):
        parse_event_json(raw + b" " * (MAX_EVENT_BYTES - len(raw)) + "é".encode())
    with pytest.raises(ValidationError):
        parse_event_json(
            json.dumps(REFERENCE[0]).replace('"playback_rate": 1.0', '"playback_rate": 1e400')
        )


def test_hash_formatting_rate_normalization_and_golden_vectors():
    vectors = json.loads((CONTRACT / "fixtures/canonical-vectors.json").read_text("utf-8"))
    for vector in vectors:
        model = parse_event_json(json.dumps(vector["event"]))
        assert canonical_event_bytes(model).decode() == vector["canonical_json"]
        assert canonical_event_hash(model) == vector["sha256"]
        # Independent verification of the published bytes/hash pair.
        assert hashlib.sha256(vector["canonical_json"].encode()).hexdigest() == vector["sha256"]
        reversed_keys = dict(reversed(list(vector["event"].items())))
        varied = parse_event_json(json.dumps(reversed_keys, indent=4, ensure_ascii=True))
        assert canonical_event_hash(varied) == vector["sha256"]
    integer = PlaybackEventV1.model_validate(REFERENCE[0] | {"playback_rate": 1})
    floating = PlaybackEventV1.model_validate(REFERENCE[0])
    assert type(integer.playback_rate) is float
    assert canonical_event_hash(integer) == canonical_event_hash(floating)
    assert b'"position_ms":null' in canonical_event_bytes(
        PlaybackEventV1.model_validate(REFERENCE[0] | {"position_ms": None})
    )
    assert b"end_evidence" not in canonical_event_bytes(floating)


@pytest.mark.parametrize("field", REFERENCE[0].keys())
def test_every_envelope_field_affects_hash(field):
    original = PlaybackEventV1.model_validate(REFERENCE[0])
    changes = {
        "schema_version": 2,
        "event_id": "10000000-0000-4000-8000-000000000099",
        "session_id": "20000000-0000-4000-8000-000000000099",
        "device_id": "30000000-0000-4000-8000-000000000099",
        "connector_instance_id": "40000000-0000-4000-8000-000000000099",
        "source": "other",
        "source_item_key": "other",
        "sequence": 1,
        "event_type": "play",
        "occurred_at": "2026-10-28T00:00:00.000Z",
        "observed_monotonic_ms": 1,
        "position_ms": None,
        "duration_ms": None,
        "playback_rate": 2,
        "observed_state": "paused",
        "reason": "observed",
    }
    payload = REFERENCE[0] | {field: changes[field]}
    if field in {"sequence", "event_type", "observed_monotonic_ms"}:
        payload |= {"sequence": 1, "event_type": "play", "observed_monotonic_ms": 1}
    if field == "schema_version":
        with pytest.raises(ValidationError):
            PlaybackEventV1.model_validate(payload)
    else:
        assert canonical_event_hash(
            PlaybackEventV1.model_validate(payload)
        ) != canonical_event_hash(original)


def test_model_frozen_and_unchecked_copy_cannot_be_hashed():
    model = PlaybackEventV1.model_validate(REFERENCE[0])
    with pytest.raises(ValidationError):
        model.sequence = 5
    with pytest.raises(ValidationError):
        canonical_event_hash(model.model_copy(update={"position_ms": -1}))
    with pytest.raises(ValidationError):
        canonical_event_hash(model.model_copy(update={"schema_version": True}))


@pytest.mark.parametrize("payload", ["null", "[]", '"text"', "1", "true"])
def test_json_root_must_be_event_object(payload):
    with pytest.raises(ValidationError):
        parse_event_json(payload)


def test_escaped_duplicate_key_is_rejected():
    raw = json.dumps(REFERENCE[0])
    with pytest.raises(EventDecodeError, match="duplicate_json_key"):
        parse_event_json(raw[:-1] + ', "sour\\u0063e": "other"}')


def test_end_evidence_changes_hash():
    event = REFERENCE[-1] | {
        "event_type": "end",
        "reason": "natural_end",
        "end_evidence": "player_signal",
    }
    assert canonical_event_hash(PlaybackEventV1.model_validate(event)) != canonical_event_hash(
        PlaybackEventV1.model_validate(event | {"end_evidence": "near_end_observations"})
    )


def test_opaque_unicode_identity_is_not_normalized():
    composed = PlaybackEventV1.model_validate(REFERENCE[0] | {"source_item_key": "é"})
    decomposed = PlaybackEventV1.model_validate(REFERENCE[0] | {"source_item_key": "e\u0301"})
    assert canonical_event_hash(composed) != canonical_event_hash(decomposed)
    assert canonical_event_bytes(composed).decode().endswith('"source_item_key":"é"}')


def test_maximum_string_lengths_and_smallest_positive_rate():
    accept_both(
        REFERENCE[0]
        | {
            "source": "a" * 32,
            "source_item_key": "🎬" * 512,
            "playback_rate": 5e-324,
        }
    )
