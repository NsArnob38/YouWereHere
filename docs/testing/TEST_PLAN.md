# Test and validation plan

Phase 1 validates design artifacts only. The application test suites below are planned. Synthetic fixtures contain no real user activity. Every implementation item updates this matrix and records commands/environment/results; a mock contract is not evidence of live integration.

Current B-011 implementation evidence is in [the sidecar report](../planning/B011_SIDECAR_REPORT.md): Python protocol/frozen/native-process checks, Rust ownership/failure tests and mocked frontend lifecycle UI tests exist. The matrix below remains the complete target; do not interpret those narrow checks as satisfying API/storage/media/clean-VM gates.

B-012 adds [API/security evidence](../planning/B012_API_REPORT.md): Host/Origin/auth/scope, framing/size/time/rate, redacted errors and live source/frozen HTTP tests. Source protocol tests inject a service factory and need no sockets; live integration tests prove the actual listener separately. Native portable smoke verifies IPv4 loopback and exact production Origin policy. Database writes cannot be tested until B-013; the denial test currently asserts that a test mutation handler is never reached. The full matrix still includes unimplemented behavior.

| Test group | Requirements | Evidence / tool / gate |
|---|---|---|
| Design artifacts | All design outputs | Python script validates JSON Schema, valid/invalid fixtures, DDL constraints and internal links; Mermaid parser check separately, P1. |
| Pure domain and reducer | FR-004,005,010,011; NFR-003,007 | pytest table fixtures for pause/resume/backward and forward seek, missing duration/position, rate changes, monotonic gaps, unknown EOF, rewatches; P2 basic/P4 exhaustive. |
| Event contract/API | FR-003,013; NFR-002,007 | Same fixtures through JSON Schema and Pydantic; canonicalization, unsupported fields/versions, strict numbers, unknown device/scope, duplicate and conflict races; FastAPI TestClient/httpx, P2. |
| Auth and hostile transport | FR-013; NFR-002,009 | Missing/invalid token, bad Host, null/foreign Origin, valid native absent Origin with token, oversized input, rate limit, secret redaction, data read denial, P2. |
| Persistence/UoW | FR-003,004; NFR-004 | Real temporary file SQLite, FK on every connection, unique races, failure injection between insert/projection/commit; ack only durable transactions, P2. |
| Migration and recovery | FR-010,014; NFR-004,008 | Alembic empty upgrade; prior-version seeded upgrade once applicable; interrupted upgrade, WAL online backup/restore, foreign_key_check/integrity_check, read-only/disk-full behavior, P2 onward. |
| Replay and ordering | FR-004,010,011 | Permute event arrival, sequence 0 late, gaps, terminal suffix, clock jumps, delayed old session, recovery markers, confirm/rematch then replay; compare canonical content, P4. |
| Offline catalog | FR-002,007; NFR-001 | CRUD/search and episode constraints without network; persistent manual corrections rebuild affected playable progress without altering raw events, P3. |
| React interaction | FR-008; NFR-006,010 | Vitest/RTL truthful empty/loading/error/data states, formatted positions, service retry, long/unknown titles, keyboard focus; P2 then P5 routes. |
| Browser UI E2E | FR-005,008,010 | Playwright against local test API: simulation -> persisted rows -> backend restart -> same progress. No desktop-shell claim, P2. |
| Native lifecycle/package | FR-001,010; NFR-008,010 | Windows desktop smoke: clean VM without Python, launch twice, occupied ports, startup timeout, close/crash/reopen, no orphan child, user-data path and secrets; P2 spike/P12 release. |
| VLC read contract | FR-006,007,012,017 | Mock sanitized captured status/playlist responses: missing URI, malformed JSON, unknown duration, 401, timeout, file switch, stop vs EOF, connection loss/reconnect; P5. |
| VLC live E2E/control | FR-006,009,010; UC-01–05 | Actual pinned Windows VLC + owned test media: play/pause/seek/stop, offline desktop restart at 12:34, explicit resume within 2 s tolerance, nonexistent path, disabled collection. Record version/config; P5. |
| Performance/accessibility | NFR-005,006,009 | 100k-event synthetic DB, measured p95 latency at 5 events/s on recorded reference machine; keyboard and contrast checks, bounded queue/log size, P5. |
| Degraded dependencies | FR-012,016; NFR-001 | Network disabled, provider timeout/rate limit/cache miss leave local UI responsive; no metadata needed for VLC path, P3/P5. |
| Future boundaries | FR-015; NFR-012 | YouTube real multi-tab/ad/Shorts tests P6; provider scope/rate tests when enabled; sync conflict recovery P9; pre-generation spoiler filtering P10. No current implementation. |

## Required event examples for Phase 4

1. Duplicate exact ID returns one event and unchanged active time. Conflicting ID/body and conflicting session sequence return 409.
2. Play -> advancing heartbeat -> pause -> idle -> play -> seek backward -> stop: offset follows the final evidence, not maximum offset; paused idle adds zero.
3. Valid fixture replay yields active 4000 ms, saved 754000 ms and no completion, independent of arrival permutation once all events arrive.
4. Wall clock moves backward but monotonic/sequence remains valid; progress remains deterministic. Monotonic inversion against a stored neighbor is rejected.
5. Missing sequence 0 remains pending; a gap credits zero across the gap; a late event recomputes only within the canonical session.
6. Terminal suffix is excluded; a late earlier stop invalidates a previously projected suffix. Crash recovery markers close observed prefix; new session never credits downtime.
7. Completion requires credible end; seeking near end then stopping remains incomplete. Rewatch progress can restart at zero while prior completion remains visible.
8. Mapping provisional to episode rebuilds both old and target playable progress. Parent-series progress is never written.

## Test mechanics and evidence policy

Inject deterministic clocks/IDs and fake transport at ports, not at domain behavior. Use real file-backed SQLite for WAL/concurrency/migration tests; in-memory DB alone cannot prove durability. Network unit tests deny external traffic. Store live VLC fixtures only after removing paths/titles/passwords; use owned/generated test media for real-player runs.

CI runs unit/API/migration and frontend checks on each implementation change; Windows job verifies builds and scoped lifecycle tests where automation is available. Native smoke may remain manual but must have an explicit result. Record test counts, tool versions, failures/skips and actual commands. Do not gate on invented coverage percentages or add tests that merely assert unchanged implementation details. Final milestone acceptance requires both automated evidence and live VLC desktop proof.
