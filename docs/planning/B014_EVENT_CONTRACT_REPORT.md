# B-014 event validation and canonicalization evidence

Date: 2026-10-28. Status: complete locally. Playback ingestion, progress projection and player tracking remain unimplemented.

## Delivered files

- `backend/mediamark/ingestion/events.py`: strict immutable Pydantic v1 DTO, per-event semantic checks and bounded UTF-8 JSON parser with duplicate-key rejection.
- `backend/mediamark/ingestion/canonical.py`: revalidated canonical bytes and SHA-256 hashing.
- `backend/tests/contracts/test_playback_events.py`: shared-schema/DTO tests and canonicalization regressions.
- `packages/event-contracts/fixtures/canonical-vectors.json`: four synthetic canonical byte/hash examples, including real Unicode, nulls, end evidence and scientific rate notation.
- Shared schema adapter-name pattern corrected to reject trailing newline. Contract README, ADR-009, architecture, requirements traceability, backlog, progress and contributor instructions updated.

## Decisions and boundaries

See [ADR-009](../decisions/ADR-009-event-validation-canonicalization.md) for precise Unicode/float encoding and schema reconciliation. No dependencies, database schema, API routes, native protocol or frontend behavior changed. Pydantic remains outside the pure domain. The DTO preserves opaque identity and permits unknown position/duration and position beyond reported duration; it does not invent provider-specific restrictions.

Validation covers canonical lowercase UUID strings, real millisecond UTC dates, strict bounded integer fields, finite positive normalized rates, required fields/nulls, event/state pairs, sequence-zero snapshot/time rules and end-only evidence/natural-end reason. Neighboring observations, session identity and authorization require B-015 context. The parser's 16 KiB raw-byte gate is separate from HTTP middleware; B-015 must wire it into the actual endpoint. In-process producers validate native dictionaries through the same DTO. Future API handlers must return sanitized errors rather than Pydantic input/context contents.

## Verification

Environment: existing locked Python 3.14.2 backend environment on Windows; dependencies unchanged.

| Command | Result |
|---|---|
| `python -m pytest backend/tests/contracts -q` | PASS: 170 tests. All eight reference events and nine invalid fixtures run through schema and DTO; all event/state pairs, bounds, strict types, required fields, end variants, Unicode, exact byte limit, decoding failures, hash formatting/field sensitivity and unchecked-copy rejection covered. |
| `python -m pytest backend/tests -q` | PASS: 257 tests, including the existing API, protocol, real storage and source/frozen/native integration suites. |
| `python -m ruff check backend/mediamark backend/tests` | PASS. |
| `python -m ruff format --check backend/mediamark backend/tests` | PASS: 31 files formatted. |
| `python scripts/validate_phase1.py` | PASS: 155 artifact checks, including 110 local link targets, reference DDL/fixtures and inventory of six unchanged Mermaid files (not Mermaid syntax). |
| Source inventory / whitespace / `git diff --check` | PASS: 115 text sources checked; generated runtimes/databases excluded. No test app, sidecar or fixture processes remain. |

The schema/DTO parity test exposed the trailing-newline adapter-name loophole, fixed in the schema and documented in ADR-009. All tests remain present. Canonical vectors were generated independently using the specified standard-library encoding and are checked against both published hashes and production code.

No new desktop/frozen release build, frontend/Rust checks, clean-VM, visual native, real VLC or cross-language serializer execution is claimed for this boundary-only change. Existing frozen integration tests exercise the B-013 artifact; the new modules are source-tested and will need packaging inclusion/closure evidence when wired into B-015. Python minors other than 3.14.2 were not run. No commit or push was performed.

## Next bounded item

**B-015:** wire authenticated event intake through this decoder/DTO, enforce device/connector scope and immutable session bindings, check neighboring monotonic observations, provision provisional source/playable identities, deduplicate/conflict-check, and atomically insert events plus minimal session/progress projections. Add real-file rollback/retry/conflict tests and paginated queries. B-016 then provides the explicit simulation/restart rehearsal; VLC remains Phase 5.
