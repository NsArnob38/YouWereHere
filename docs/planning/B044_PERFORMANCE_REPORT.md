# B-044b: Playback performance measurement and bounded optimization

2026-11-11, v0.3.3. NFR-005 and ADR-023. This is one bounded performance slice, not full B-044 completion.

## User acceptance recorded

The user confirms v0.3.2 is working after the audio-cache fix. This closes the reported audio/preparation incident for their setup. It does not independently verify all codecs, native subtitles/PiP, full VLC resume matrix or clean-machine installation.

## Changes

The playback repository now reads only the columns required for immutable StoredEvent construction. Intake reuses its same-transaction reduction for progress only if it belongs to the exact selected session. A late older-session observation retains selected-session reduction; catalog/replay/recovery defaults remain unchanged. No schema, event, policy, dependency or UI change.

Files: repositories/playback.py, ingestion/service.py and ports.py; intake equivalence/read-count tests; scripts/benchmark_playback.py and probe isolation tests; release versions, ADR-023 and planning/requirement/test documentation.

## Method and interpretation

All data is synthetic in automatically created temporary roots, never the user's root or normal data override. Build canonical validated rows in owned UoWs, replay projections, assert seeded count and final offset/integrity. Warm 5 operations, measure 30 samples with nearest-rank p95 and 50-row pages. Final write and read phases are separate; writes request 5 Hz and report achieved cadence. Timing includes service validation/intake/commit/projection or repository/UoW reads, excluding fixture generation, HTTP/native rendering and concurrent UI load. No unstable CI latency assertions.

Exploratory before/after (same combined-loop profile of 100,000 events / 200 per session): write p95 27.916 -> 22.299 ms; session-history p95 311.715 -> 218.005 ms; progress p95 10.309 -> 9.536 ms. This demonstrates reduced work, but does not establish sustained 5-Hz pacing because reads shared the original loop. Final separated-phase normal and long-session measurements follow below.

Tests, reference environment, release evidence and open targets are recorded after execution. The broader performance/accessibility/logging/native/CI/clean-machine gates remain separate.

## Final measurements

Reference machine: Windows 11 build 26200, Intel Core i5-13600KF (14 cores/20 logical processors), 31.9 GiB RAM; x64 Python 3.14.2, SQLite 3.50.4, temporary database on the local system volume. Storage model/type was not characterized. No concurrent benchmark/build/test load was intentionally run during final measurement. These are warm service-level results on this machine, not clean-VM/HTTP or cross-machine guarantees.

| 100k-event profile | Write p95 | Session-history p95 | Progress p95 | Achieved writes/s | Result |
|---|---:|---:|---:|---:|---|
| 500 sessions, 200 observations each | 20.664 ms | 199.980 ms | 6.243 ms | 4.991 | Service latency targets pass |
| 10 sessions, 10,000 observations each | 175.608 ms | 1554.027 ms | 4.367 ms | 4.985 | Write and history latency targets fail |

Both profiles request pages of 50; the long profile has only ten stored sessions, but its history query still reduces all 100k observations for diagnostics. Long writes remain able to sustain approximately 5 Hz locally but exceed the 100-ms latency target. No data loss, progress-reset or integrity failure occurred. The benchmark checks the expected final bookmark and SQLite integrity; it is not a soak, concurrent-client or crash test.

Raw synthetic evidence: [normal profile](../testing/performance/2026-11-11-normal.json), [long profile](../testing/performance/2026-11-11-long.json), [exploratory before](../testing/performance/2026-11-11-exploratory-before.json) and [exploratory after](../testing/performance/2026-11-11-exploratory-after.json). Exploratory pacing is only a requested cadence; use final separated-phase achieved rates for claims.

## Next bounded work

B-044c: design long-session projection/diagnostic acceleration with replay-equivalent state and upgrade/recovery validation before implementation. Keep full immutable evidence and out-of-order/recovery behavior. Do not drop diagnostics, cap visible history or change policy-v1 to manufacture a passing benchmark. Full B-044 remains open, along with keyboard/contrast review, concurrent/soak/native packaging and remote CI gates. No Spotify/YouTube work is required for this slice.

## Executed release validation

PASS: 415 backend source cases, excluding native-owner and installer/frozen checks during packaging, followed by seven fresh installer/frozen cases in 23.33 seconds (422 distinct backend cases this iteration). These include full contract/replay/recovery/migration/catalog coverage, exact-session projection reuse with distinct receipt clocks, late older-session fallback, and probe dimension/data-root isolation. All six real-API browser scenarios passed in 55.8 seconds, including generated E-AC-3 after restart, save/reopen/close races, numeric episode navigation, folder review, catalog correction and service restart.

PASS: strict TypeScript/Vite; Ruff/format over 82 Python sources including the developer script; 311 design artifact checks/266 local links; git diff whitespace checks; locked Tauri/NSIS release build. Frontend unit and Rust unit/Clippy suites were not repeated because their runtime source did not change. Native-owner activation was excluded to avoid affecting a running app. No installed wizard, native speaker/visual, clean-machine or remote-CI execution is claimed by these automated checks. The user's separate audio success is recorded above.

Canonical v0.3.3 dist/MediaMark-Setup.exe is 23,643,964 bytes; SHA-256 `4ee9c3475697f71844270fa42fa5f5a7ef4c50ab55cb6e731ddbd5b4c5d74093`. Fresh payload tests verify extracted native/frontend bytes and run the relocated frozen backend, grouped library and actual synthetic conversion with no system Python on PATH. The developer benchmark is not a shipped runtime feature and introduces no runtime dependency. No user database/credentials/configuration/running app was inspected or modified; no commit or push was performed.
