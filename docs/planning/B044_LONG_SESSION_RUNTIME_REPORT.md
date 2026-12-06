# B-044c runtime integration report

Date: 2026-11-19. Release: v0.3.4. Scope: long-session service performance under ADR-024.

## Behavior and architecture

Warm ordered observations use indexed sequence neighbors and an immutable append state instead of loading the entire session. History diagnostics reuse a Database-owned LRU of at most 128 sessions. The existing full reducer remains unchanged and independent: cold loads, late observations, recovery, replay and unknown mutations use authoritative full reduction. Catalog labels and current playable selection still come from SQLite.

Cache values publish only after successful commit or exception-free verified read-only exit. Failed reducers, flushes, commits and rollbacks discard staging; explicit write intent, ORM before-flush and Core SQL mutation tracking prevent false read-only publication. Unknown writes also invalidate captured append generations. Connection metadata detaches on UoW exit. Cache close, eviction and separate database roots cannot share state. Injected reducers remain observable. Raw terminal suffixes advance raw metadata without moving the terminal bookmark.

No persistent table, migration, event contract, policy-v1, privacy consent or external integration changed. Originals, credentials, the user database and the running installation were untouched.

## Files

Production: projection/incremental.py, db/reduction_cache.py, db/database.py, repositories/unit_of_work.py, repositories/playback.py, ingestion/service.py and ports.py. Validation: contracts/test_reduction_cache.py, performance/test_append_candidate.py and scripts/benchmark_playback.py. Architecture, requirements, backlog, progress, AGENTS and version manifests are updated.

## Validation

PASS: 531 backend source tests (native-owner and fresh payload/frozen checks excluded from this invocation). The 50 differential cases run against both the prototype and production append kernel: 100 cases total. Sixteen isolated cache cases cover warm no-full-scan behavior, reducer/flush/commit failures, read-only exit, flushed and unflushed ORM writes, Core mutation, generation invalidation, recovery/replay, separate roots/reopen, eviction/disabled cache, concurrent duplicate writers/readers, policy/binding mismatch and terminal raw watermarks. Existing migration/backup/recovery, catalog correction and ingestion contracts remain green.

Both final profiles use 100k canonical synthetic events, 5 warmups, 30 nearest-rank samples, page size 50 and separate writer/read phases. Actual writer cadence was 4.990 Hz in both profiles on Windows 11 AMD64 / Python 3.14.2 / SQLite 3.50.4.

| Profile | Write p95 | History p95 | Progress p95 | Cold history |
|---|---:|---:|---:|---:|
| 200 observations/session | 22.538 ms | 24.493 ms | 6.612 ms | 131.197 ms |
| 10,000 observations/session | 16.194 ms | 5.695 ms | 3.630 ms | 1453.066 ms |

Warm service targets (write <=100 ms, pages <=250 ms) pass for both profiles. The previous long profile measured 175.608/1554.027 ms write/history p95; environment timings vary, and these results establish a local target pass rather than a universal speed guarantee. The long-profile short concurrent writer/history-reader burst measured 15.278/16.579 ms p95 at a requested 5 Hz per worker; achieved concurrent cadence was not separately recorded. It is not a soak test. Both profiles verify expected bookmarks, exact session/progress API equality after forced full replay, and SQLite integrity.

Raw evidence: [normal](../testing/performance/2026-11-19-runtime-normal.json), [long](../testing/performance/2026-11-19-runtime-long.json). Cold long history still exceeds the page target; NFR-005 cold/universal latency and broader native/concurrent-soak acceptance remain OPEN. No persistent checkpoint is justified or silently introduced by a warm-target pass.

## Limits and next work

The cache is ephemeral: restart, eviction and invalidation can still cause slow cold reads. Timings are local service measurements on synthetic temporary databases, not native HTTP/UI or a soak guarantee. Broader B-044 remains open: sustained concurrent/crash testing, keyboard/contrast review, installed upgrade/native visual checks, clean-machine and remote CI gates. No Spotify connection is required for this release. The next bounded slice is sustained concurrent/restart validation before considering persistence or cold-history acceleration.

PASS: all six real-API Playwright browser scenarios (44.1 seconds), including audio preparation, save/reopen races, season navigation, folder review, service restart and synthetic dashboard states. Ruff and format pass across 88 Python files; 336 artifact checks cover 291 local links, schema/contracts and SQLite invariants (not Mermaid rendering). Whitespace checks pass. Frontend unit and Rust unit/Clippy suites were not repeated because their runtime sources did not change; TypeScript/Vite and the locked native release build run during packaging. Native-owner tests are excluded to avoid affecting a running app. No installed wizard/native speaker/clean-machine/remote-CI acceptance is claimed.

## Packaged artifact

PASS: locked Tauri/NSIS release build with strict TypeScript/Vite and rebuilt frozen Python. Seven fresh installer/frozen-backend tests pass in 18.21 seconds, including read-only payload extraction, matching native/frontend bytes and isolated relocated backend execution without system Python on PATH. Total backend validation: 538 distinct cases (531 source + 7 packaged); six browser scenarios also pass. Payload proof does not establish installed upgrade or clean-VM success.

Canonical `dist/MediaMark-Setup.exe` v0.3.4: 23,658,971 bytes. SHA-256 `075948ef6f81532fa369ce0a51229bf738adcb26e55da0228e49f9639438cb05`. Close MediaMark before running the stable installer, then launch MediaMark from Start. This task built the installer without modifying the running installation. No commit or push was performed.
