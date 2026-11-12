# Test and validation plan

Phase 1 validates design artifacts only. The application test suites below are planned. Synthetic fixtures contain no real user activity. Every implementation item updates this matrix and records commands/environment/results; a mock contract is not evidence of live integration.

Current B-011 implementation evidence is in [the sidecar report](../planning/B011_SIDECAR_REPORT.md): Python protocol/frozen/native-process checks, Rust ownership/failure tests and mocked frontend lifecycle UI tests exist. The matrix below remains the complete target; do not interpret those narrow checks as satisfying API/storage/media/clean-VM gates.

B-012 adds [API/security evidence](../planning/B012_API_REPORT.md): Host/Origin/auth/scope, framing/size/time/rate, redacted errors and live source/frozen HTTP tests. Source protocol tests inject a service factory and need no sockets; live tests prove the actual listener separately. Native portable smoke verifies IPv4 loopback/production Origin. At the B-012 snapshot, denial checks used an in-memory handler; B-013 adds actual database-backed denial checks below. The full matrix still includes unimplemented behavior.

B-013 adds [storage evidence](../planning/B013_STORAGE_REPORT.md): actual temporary-database mutation-denial checks, ORM/migration agreement, transaction/lease/thread confinement, commit/reopen, interrupted upgrade/data transaction, corrupt/future/unversioned/incomplete-file preservation, WAL snapshots, failed-backup cleanup and new-copy restore. Source/frozen/native tests use isolated data roots and preserve a committed synthetic device through service restarts. There is no prior production revision yet; seeded cross-revision tests become applicable with `0002`. No clean-VM, disk-full/power-loss, backup UI or event/projection evidence is inferred.

B-014 adds [event-contract evidence](../planning/B014_EVENT_CONTRACT_REPORT.md): 170 source contract tests and 257 total backend tests pass. Shared fixtures run through JSON Schema and strict Pydantic validation; event/state combinations, required fields, numeric/Unicode/byte limits, duplicate-key decoding, canonical byte/hash vectors and meaningful content changes are covered. FR-003/NFR-007 validation and identity foundations are verified; actual duplicate/conflict intake, neighboring sequence checks, atomic projections and non-Python producers remain open.

The continuation adds real-file scoped intake/retry/conflict/rollback tests, pure evidence/replay tests, process-death playback recovery, catalog/rematch atomicity, dashboard/Library UI tests and a real HTTP browser flow across restart and explicit confirmation. The new VLC probe has synthetic-only transport/listener tests; no live VLC support is inferred. Current counts and packaging/CI limitations are in [foundation readiness](../planning/FOUNDATION_READINESS.md).

B-041 adds synthetic VLC scalar/URI/HTTP boundaries, native actual-socket ownership checks, conservative normalization/epochs, worker idempotent lost-ack handling, session-only password/scope/disable tests and a real local fake-player HTTP -> worker -> SQLite/reopen test. Browser coverage extends to actual protected connection routes and proves a non-VLC listener receives no credential-bearing connection. Frozen tests exercise httpx/client/Win32 imports and wrong-owner rejection. User basic state probes are separate from these synthetic tests; actual desktop collection/resume remains unverified. See [B-041 report](../planning/B041_VLC_ADAPTER_REPORT.md).

Title regression checks add decoded basename-only metadata, existing-item refresh, duplicate/immutable-event preservation, manual authority and rollback. The real HTTP worker/reopen test verifies the filename in progress/history; lost-ack coverage now includes labels. Native owner smoke is excluded during this fix's live user session; it is not marked passed. See [title-fix evidence](../planning/B041_TITLE_FIX_REPORT.md).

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

B-042: validate source/key/local readable file, reject missing/directory/UNC/device/ADS/reserved/network/reparse targets, verify seconds instead of milliseconds and correct source/process before commands, test no duplicate enqueue, unverified seek/out-of-range/owner changes and cancellation. API tests deny read-only credentials, bodies and queries. Frontend/browser tests send only a session ID after explicit click. Real VLC uses generated WAV/isolated config and injected cold launcher; verify persisted fresh snapshot and no controlled pause events/credit. Native fixture checks explicit breakaway survival plus ordinary backend cleanup. Never launch/control the user's VLC during tests. Installer/real native/compressed-video acceptance remains separate.

B-045 packaging: build the canonical installer, use read-only 7-Zip extraction into a temporary root, verify current native/backend payloads (including the exact expected Tauri NSIS marker patch), assert runtime/no user DB and start only the extracted backend against isolated synthetic data without system Python on PATH. Explicitly skip if Windows/7-Zip/build artifacts are unavailable. Never run a test installer against the user's registry/install/data profile. Installer wizard, actual repair/uninstall, shortcuts and installed native/clean-VM behavior require separate evidence.

B-043a frontend: retain real-API service restart/catalog/connector checks; add native-shell readiness gating, active sidebar navigation, read-only session detail disclosure, independently fetched History/Saved progress, strict duration validation and no guessed percentage for unknown duration. Explicit synthetic Playwright fixtures exercise populated/empty 1440/1000/480-pixel layouts, no document overflow and no external requests during the rendered scenario. Inspect browser screenshots for dashboard, Library and Connections. Browser fixtures never seed the normal app, and browser screenshot evidence does not close native WebView2/keyboard/clean-machine acceptance.

Remembered VLC tracking: test no-consent/no-vault-access on a fresh root; automatic restart, persisted Pause and Forget; missing credentials/corrupt settings fail closed; vault/config write failure; closed-player/concurrent-edit guards; UTF-8/BOM/line endings and unrelated preferences/password preservation; scoped setup/start/forget and exact CORS; atomic file metadata/manual-title protection and immutable duplicate evidence. Use unique synthetic vault targets only. `test_vlc_normal_launch.py` generates audio and starts an owned VLC with isolated preferences (no HTTP launch flags/password arguments), checks file details, player restart and service restart, and cleans up its own process. It does not configure the user's VLC. Skip explicitly when the supported VLC installation is unavailable. Browser tests use session mode to avoid accessing real preferences or saved credentials.

Inject deterministic clocks/IDs and fake transport at ports, not at domain behavior. Use real file-backed SQLite for WAL/concurrency/migration tests; in-memory DB alone cannot prove durability. Network unit tests deny external traffic. Store live VLC fixtures only after removing paths/titles/passwords; use owned/generated test media for real-player runs.

CI runs unit/API/migration and frontend checks on each implementation change; Windows job verifies builds and scoped lifecycle tests where automation is available. Native smoke may remain manual but must have an explicit result. Record test counts, tool versions, failures/skips and actual commands. Do not gate on invented coverage percentages or add tests that merely assert unchanged implementation details. Final milestone acceptance requires both automated evidence and live VLC desktop proof.

## FR-019/020 local player

Use isolated generated files: idempotent/atomic imports, episode conflicts, manual-label preservation, exact-path cross-provider identity, backward seek, immutable uncertain-ack retries, decoder failure and missing-file bookmark preservation, route scope/redaction and no private paths in samples. Browser tests decode generated WAV through a test-only asset adapter and verify play/seek/pause/reopen; real VLC uses an isolated profile for bookmark handoff. Rust tests validate loopback authenticated asset resolution and reject arbitrary path IPC. Native picker/asset/audio, user codec matrix and installed/clean-VM acceptance remain open; browser mocks do not close these gates.

## FR-021 folder/filename organization

Synthetic parser cases cover the requested example, dotted/release tags, alternate markers, specials, Unicode, movie years and ambiguous/multiple episodes. Batch tests preserve gaps/seasons and enforce count/UTF-8 limits. Real SQLite tests verify series reuse, duplicate rollback and multi-page numeric ordering. Rust walks isolated generated nested trees and checks filtering/count/depth limits and network path rejection. Browser review uses a mocked folder picker and actual authenticated persistence/reload; native dialog and installed upgrade remain open.

## FR-022 audio evidence

Use generated nonzero 440-Hz PCM with unmuted media, assert decoded analyser samples exceed a noise floor, exercise volume/mute/unmute and retain pause/seek/bookmark assertions. Never call a zero-filled or muted fixture an audio-output test. Unit tests cover zero-volume recovery and native volumechange synchronization. Test physical/native WebView2 sound and user codecs separately; no browser test certifies speakers/Windows mixer.

## FR-023 codec regression

Generate timestamped H.264/E-AC-3 using the dev-only pinned imageio-ffmpeg executable. Actual installed VLC prepares the AAC copy in an isolated marked cache. Inspect codecs/duration/source preservation, uncertain/failing outputs, retry, cancellation, ownership and unsupported/cache failures. Real-API browser coverage measures nonzero converted PCM, one volume control and original-file progress identity. Do not include user files/frames/paths in fixtures. Private user-authorized actual-file probes are separate from the automated suite and do not close native/speaker/clean-VM gates.

## B-051 / FR-024 and FR-025

Grouped SQL tests cover series identity/count/search, escaped wildcards, cursors, numeric seasons/episode gaps and cross-season neighbors. API tests cover scope and bounded/unknown query rejection. LibraryBrowser tests cover shelf/detail/filter and active-player controls; PlayerTools covers seek clamp/speed/keyboard/subtitle bounds; LocalPlayer verifies save failure prevents Next and retry succeeds. A real-API browser scenario opens a show, selects seasons, verifies episode order, switches across gaps/seasons and asserts the previous persisted bookmark. Existing generated playback now exercises seeks/speed/shortcuts and local SRT cue loading/hide/show. Desktop/narrow synthetic screenshots are reviewed separately from native WebView2/installed/hardware acceptance. Installer payload checks grouped routes and neighbors without system Python.

## B-044a interrupted player lifecycle

Deferred startup/preparation/close responses verify cancellation, exact-session cleanup and failed-cleanup retry before any done callback. Activation unmount tests cover both sides of its issued start. Pre-metadata Retry saving must emit no observations; duration-boundary restore must never reset progress. The real-API generated-WAV scenario holds a successful startup response through Close, releases it, verifies retained progress and then restores an exact-duration bookmark. Native audio/WebView2, installed wizard/upgrade, clean-VM and remote CI remain independent.

## B-049a Windows audio-cache restart

Verify canonical marker bytes without platform newline translation, accept exact legacy Windows bytes, and prepare after a second cache lifetime. Assert generated leftovers alone are cleaned and unknown marker bytes preserve all files. Real generated E-AC-3 integration converts under both lifetimes, validates tracks/durations/source identity and removes owned outputs. Installer extraction seeds the old Windows marker before frozen startup and performs actual conversion. Native user-file/speaker acceptance remains separate.

## B-044b service performance

Run backend Python against scripts/benchmark_playback.py with --events 100000 --session-events 200 --samples 30 and then --session-events 10000. The script always uses an owned temporary root, validates canonical fixture rows/count/replay/final offset/integrity, and reports actual pacing/p95. Unit/integration guards verify normal data override isolation and dimension bounds; intake tests verify one selected reduction, late older-session fallback and replay equivalence. Do not enforce machine latency in CI or claim HTTP/native/concurrent/long-soak coverage. See [performance evidence](../planning/B044_PERFORMANCE_REPORT.md).
