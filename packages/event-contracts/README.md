# Playback event contract v1

The authoritative transport shape is [playback-event.v1.schema.json](playback-event.v1.schema.json), JSON Schema 2020-12. All example payloads are synthetic. HTTP and in-process connectors share validation and ingestion behavior. API `/api/v1` version and `schema_version` evolve independently; incompatible event changes require a new schema and compatibility tests, never reinterpret stored v1 events.

## Envelope and ownership

Producer assigns UUID event/session/device/connector IDs. `connector_instance_id` identifies one configured endpoint, not a process; sessions change on process restart/reconnect, file change, stop, or natural end. `sequence` begins at 0 and increments for every observation within a session; sequence 0 must be `snapshot`. Repeated events keep the same ID, sequence and body. The backend verifies the credential's device/connector scope; payload IDs alone grant no authority.

`source` is an opaque lower-case adapter name, not a domain switch. `source_item_key` is an opaque device-scoped asset identity; no filename/title matching in the core. One session is permanently bound to `(device_id, connector_instance_id, source, source_item_key)`. Changed binding returns 409. `occurred_at` is UTC RFC3339 with Z and exactly three fractional digits, diagnostic only. `observed_monotonic_ms` is milliseconds since the producer session observation clock started; first observation is 0. It never spans process restarts. Integer positions are media offsets, not elapsed watch time. Null position/duration is allowed; duration must be positive when known. Finite `playback_rate` greater than zero and at most 16 is required. `reason` qualifies inferred transitions; `end_evidence` is mandatory only for `end`.

Raw events contain only normalized evidence. Credential, local path, full URL and provider raw response are forbidden in the envelope. Local paths belong to the protected source-asset store, with user consent. Backend adds receive timestamp, ingest ordinal and canonical content hash; the producer cannot supply those.

## Semantic validation beyond JSON Schema

- Strict integer/finite-number handling, UUID format, UTC real-date validation and bounded size. No unknown fields; no booleans coerced to integers. Schema validators must enable format checks.
- Sequence 0 is snapshot with monotonic 0; later observations cannot use snapshot. For received neighbors, monotonic time is nondecreasing in sequence order. If insertion would contradict either neighbor, reject 422. Sequence gaps may arrive later; no active-time credit across gaps.
- `play` -> playing, `pause` -> paused; `stop`/`end` -> stopped; `disconnect` -> disconnected. `snapshot`/`heartbeat`/`seek` -> playing or paused. Schema encodes these pairs. A heartbeat/seek must preserve the previous observed state; a contradictory heartbeat is retained as a discontinuity diagnostic and establishes a fresh state baseline without crediting the interval.
- For adapters, detect jumps relative to expected position change (default tolerance 2000 ms) and emit `seek`; do not infer active time from a position jump. A terminal observation may carry a final position; null never resets saved position.

## Ordering, idempotency and durability

Canonical hash = SHA-256 of UTF-8 sorted-key compact JSON after strict typed validation, preserving required nulls, omitting absent `end_evidence` and normalizing `playback_rate` to a float in all producers/validators. UUIDs use lowercase canonical strings, timestamps canonical millisecond UTC strings before hashing; explicitly reject noncanonical wire values in Pydantic rather than hashing different spellings. No hashing of raw HTTP formatting.

B-014 implements this boundary in `backend/mediamark/ingestion/events.py` and `canonical.py`. `parse_event_json` bounds UTF-8 input to 16384 bytes, rejects duplicate decoded keys/non-finite JSON constants, then runs the same DTO used by in-process dictionary producers. Integer fields require actual integer JSON tokens/native ints (JSON Schema alone also accepts integral floats); rates allow integers/floats but never booleans or strings. Only `end` may contain `end_evidence`; explicit null evidence is invalid. The adapter-name schema pattern now rejects a final newline as intended.

Exact encoding: sort ASCII envelope keys, use separators `,` and `:`, literal Unicode (`ensure_ascii=False`), standard JSON control/quote/backslash escapes, no BOM/newline, no Unicode normalization. Reject lone surrogates. Float rendering follows Python's shortest-round-trip JSON encoding, including `1.0` and `1e-07`. SHA-256 output is lowercase hex. [Canonical vectors](fixtures/canonical-vectors.json) publish complete event/byte/hash examples. Other languages must match these vectors; default JavaScript serialization does not produce identical float spellings. See [ADR-009](../../docs/decisions/ADR-009-event-validation-canonicalization.md). The shared schema remains authoritative; the DTO's generated schema is not a replacement. Never log or serialize Pydantic validation input/context details. No HTTP event route, history-dependent checks or persistence is implemented in B-014.

Check event ID first: same canonical body -> 200 duplicate; different body -> 409. Unique `(session_id, sequence)` with another event -> 409 even if content otherwise matches. Duplicate retries never acquire a new ingest ordinal or update receive time. Persist before ack. When storage is busy, bounded retries may return 503; retry the unchanged event. Single writer/UoW serializes ingestion with SQLite uniqueness as final race protection.

Process events by sequence, not wall time or arrival. First terminal event in sequence ends a session; stored suffix events are excluded from projection and flagged `after_terminal`. A late earlier terminal can therefore invalidate a previously projected suffix; recompute the session. An event arriving before sequence 0 is stored as pending; project nothing until 0 arrives. Then project all ordered observations, but no interval across missing sequence numbers. Out-of-order insertion recomputes the affected session and playable progress atomically. Set a maximum accepted sequence of 2147483647; bound event intake to prevent unbounded reordering abuse.

Each session has immutable `first_ingest_ordinal = min(ordinal of its events)`. For one playable/device, choose the projectable session with a known position and greatest first ingest ordinal, then its last non-null projected position. Sessions with no known position remain visible in history without replacing saved progress; if none has a known position, no progress row exists. Thus late delivery from an already known old session cannot rewind a newer session. A previously unseen old session received later can still win: this is an explicit single-device online ordering limitation; offline multi-device sync must replace this policy in a versioned ADR. UI history exposes the source/session used. Never take MAX(position), MAX(occurred_at), or combine clocks across devices.

## Active time policy v1

For adjacent observations A,B in sequence:

1. Require sequence adjacency, A.state=playing, B.type in {heartbeat,pause,stop,end}, known positions at A and B, positive monotonic delta <=5000 ms, unchanged rate, no contradictory state transition, and no terminal at A. Snapshot/play/seek at B establish baselines and credit no preceding interval. No interval from wall timestamps, disconnect, recovery or an absent observation.
2. Let `dt=B.monotonic-A.monotonic`, `dp=B.position-A.position`, `expected=dt*A.rate`. Require `dp>0` and `abs(dp-expected)<=2000`; otherwise flag discontinuity and credit zero.
3. Credit `min(dt, floor(dp/A.rate))` milliseconds of elapsed playing time. Sum only these intervals. Rate changes reset baseline and credit zero for that pair. This deliberately undercounts uncertainty and polling quantization instead of inventing attention.

Paused intervals contribute zero, as do sequence gaps and observation outages. Minimized/background playback with fresh playing evidence contributes normally; foreground focus alone is not evidence. Active time is an estimate, not attention or unique content coverage. Policy constants and version are persisted in projection metadata; changing them requires replay and updated fixtures.

## State machine and completion

States: pending, playing, paused, stopped, ended, disconnected, interrupted. Snapshot initializes playing/paused; play resumes; pause pauses; seek changes offset while preserving state; heartbeat refreshes observation; stop ends without completion; disconnect ends with uncertain outcome. File switch emits stop(reason=file_changed), then a new session snapshot. EOF emits end only with trustworthy evidence; ordinary stopped state is insufficient. P5 may infer end only from consecutive near-end advancing observations followed by stop within the 5 s evidence window; mark `end_evidence=near_end_observations`. Seek-to-end alone cannot satisfy this evidence. Keep inference visible.

Completed session = accepted end with explicit `end_evidence`; stopped/unknown never implies completed. Progress `completed` reflects whether any canonical session completed, while `current_session_completed` reports the selected latest session. Starting another session preserves completion history and records a rewatch candidate, not a proven full rewatch. No global watch counter is implemented in the first slice.

On startup, open session rows receive a derived `interrupted` recovery marker (no fabricated raw playback event). Replay takes original events plus persisted recovery boundaries as inputs. Recovered session is terminal for projection; a retry of an existing ID still succeeds, but new events for a recovered session return 409 `session_closed`. Producers begin a new UUID session after restart or disconnect; never bridge elapsed clocks. A recovery marker stores the highest event sequence it closes and affects only that prefix. See [state diagram](../../docs/architecture/diagrams/state.mmd).

## Fixtures and expected observations

`fixtures/valid-sequence.json` has 8 observations: snapshot at 0, heartbeat at 2000, pause at 3000, play at 9000, heartbeat at 10000, seek to 754000 at 11000, pause at 12000, stop at 14000. Expected position 754000, active time 4000 ms, not completed. Pause after seek has no advancing position and credits zero. `fixtures/invalid-events.json` contains schema-invalid examples. Phase 2 will add reducer fixtures for duplicates, gaps, ordering permutations, crash recovery and all terminal variants; Phase 1 validates shapes only, not a reducer implementation.
