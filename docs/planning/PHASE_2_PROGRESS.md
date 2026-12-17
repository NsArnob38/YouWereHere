# Phase 2 progress

## 2026-10-30 verified VLC resume (B-042, v0.1.1)

Implemented scoped saved-session Resume in VLC on feature/progress/history cards. Local readable-file/key validation, observed seconds-based seek within 2000 ms, pause/seek/play confirmation, enabled remembered cold launch and cancellation are recorded in [ADR-017](../decisions/ADR-017-verified-vlc-resume.md). Pending evidence commits before a qualified disconnect; fresh ordinary snapshots after control prevent paused control time/temporary zero positions from entering progress. Explicit native breakaway keeps user-launched VLC independent while preserving backend job cleanup. App/data/vault identity unchanged; no schema/raw-event rewrite. See [resume report](B042_RESUME_REPORT.md).

PASS: **397 backend tests** against the fresh frozen build (native-owner smoke explicitly excluded while the user's app may be open), **46 frontend tests**, **2 browser scenarios**, **10 Rust lifecycle tests**, Ruff/format (69 Python files), Rustfmt/Clippy and locked **v0.1.1** frontend/frozen/native/NSIS package. Full backend suite includes read-only extraction/runtime verification of the single installer. Additional final real-VLC run passes with a cold stopped player opened via HTTP `in_play` using generated Unicode/ampersand/plus WAV; its resumed snapshot persists at the verified offset without controlled pause evidence. Native tests prove explicit player survival and normal/forced/abrupt backend cleanup. Static artifact/whitespace checks pass; no user data/preferences/credentials or live media touched.

Installer remains `dist/MediaMark-Setup.exe`; no named preview build created, no commit/push. User-installed/native resume and compressed-video/keyframe/EOF matrix, actual install/upgrade, clean-VM and remote CI remain open. The new lifecycle fixture initially triggered Clippy's unreaped-child warning; it now waits in a background fixture thread and final Clippy/tests pass. No test bypass/deletion.

## 2026-10-29 one installer / stable app (B-045)

The user requests one EXE instead of named preview versions. Delivered `dist/MediaMark-Setup.exe` (about 22.27 MiB), current-user NSIS installation and one MediaMark Start-menu identity. Future packaging uses `scripts/Package-Desktop.ps1` and the same output; no new user preview folders. Data root, application ID and credential namespace are unchanged. The current running app and old artifacts were left untouched. See [ADR-016](../decisions/ADR-016-single-windows-installer.md), [installation guide](../development/INSTALLATION.md) and [distribution evidence](B045_DISTRIBUTION_REPORT.md).

PASS: locked frozen/frontend/native/NSIS build, repeated canonical staging, hash verification, one read-only installer extraction/runtime integration and Ruff/format for the new Python test. Extracted frozen backend reads isolated synthetic history with Python removed from PATH. No actual installer execution/registry edits or user-data access. Wizard install/repair/uninstall, installed native UI, clean-VM/prerequisite provisioning, signing and remote CI remain open. Other behavior suites unchanged/not rerun. No commit/push.

## 2026-10-29 frontend visual foundation (B-043a)

The user confirms automatic VLC tracking works and requests the frontend next, using a dark media-library image as inspiration. [ADR-015](../decisions/ADR-015-desktop-visual-foundation.md) records this priority change before resume controls. Added a charcoal sidebar/workspace, orange accents, locally drawn fallback art, real-data featured session/cards, dedicated History/Saved progress views and coordinated Library/Connections. No backend, schema, credential policy or collection changes. See [frontend report](B043_FRONTEND_REPORT.md).

Local checks: 42 frontend unit tests and two browser scenarios pass; TypeScript/Vite passes. Wide/narrow, populated/empty and existing-screen screenshots are reviewed using isolated synthetic data. Native packaged frontend confirmation remains open; prior user confirmation establishes basic automatic tracking only. Final locked build/staging/artifact results follow when complete. No commit/push.

Final: locked frozen-sidecar/Tauri release build passed; copied into fresh `runtime/portable/MediaMark Frontend Preview` without overwriting the running app, and staged native executable hash matches the build. Artifact validation: 233 checks / 188 local link targets; `git diff --check` exit 0. Backend and Rust behavior/tests were unchanged and their suites were not rerun for this frontend-only change. Native rendering and full accessibility acceptance still need review in the new copy. No user data/preferences/credentials were inspected or modified by testing.

## 2026-10-29 remembered VLC tracking (B-042a)

Implemented the user's requested one-time setup, Windows credential persistence, normal-launch auto reconnect and observed file/folder details; [ADR-014](../decisions/ADR-014-remembered-vlc-tracking.md) supersedes session-only consent. Pause persists across restart, Forget removes MediaMark's credential and shutdown preserves the remembered opt-in. No collection while MediaMark is closed; no Spotify or resume control. Existing source metadata avoids schema changes and immutable events/manual identities remain protected. See [B-042a evidence](B042_AUTOMATIC_VLC_REPORT.md) and [updated setup guide](../development/VLC_CONNECTION.md).

PASS: 387 backend tests against the final fresh build (native-owner smoke explicitly excluded during the user's session), 35 frontend tests, one real-API browser scenario, real Windows vault round-trip and real isolated VLC normal launch/player restart/service restart with generated audio. User preferences/media/history were untouched. Final locked candidate build and artifact validation follow below; the user's packaged setup, native visual/clean-VM and remote CI gates remain open.

Final candidate: locked frozen-sidecar/Tauri release build passed and was copied into the fresh `runtime/portable/MediaMark Automatic Tracking` directory without overwriting the running build. Ruff/format passes for 65 Python files; artifact validation passes 224 checks/179 local link targets and Git whitespace checks pass. No commit or push performed.

Date: 2026-10-28. B-010 and local B-012/013/014 API/storage/event-validation work are complete; B-011 clean-VM/visual evidence remains open. Phase 2's ingestion/media/release exit gates remain open.

## B-010 delivered

- Python package metadata, minimal `mediamark` package, explicit development interpreter, pinned runtime/dev/packaging dependencies and uv lock.
- React/TypeScript/Vite/Tailwind scaffold, strict type checking, Tauri JavaScript dependencies, npm lock and future Vitest/RTL configuration.
- Truthful foundation page: no player connection, collection or fabricated activity.
- Project-local Rust 1.99.1/MSVC toolchain, pinned config and per-session environment helper; no global PATH change.
- Updated setup instructions, ADR-005 and backlog status. See [development setup](../development/SETUP.md) for exact commands.

## Prerequisite result

Python 3.14.2, Node 22.22.2/npm 10.9.7, MSVC 14.50.35717, Windows SDK 10.0.26100.0 and WebView2 155.0.4283.62 are present. Default Python remains 3.11.9. Rust was initially missing; Rust/Cargo 1.99.1 and rustup 1.29.2 are now installed under ignored project-local runtime storage. Tauri CLI reports all environment prerequisites present. A Rust MSVC compile/link/execute probe passes.

Status: B-010 is complete. Phase 2 itself and all application runtime gates remain open.

## Validation evidence

| Command / check | Result |
|---|---|
| uv `sync --locked --all-groups` | PASS: locked environment created, 51 installed packages including the project; uv lock resolves 52 packages across supported markers. |
| uv `pip check` | PASS: installed packages compatible on Python 3.14.2 x64. |
| uv `lock --check` | PASS: manifest and lock agree. |
| uv `build` | PASS: source distribution and wheel built. These contain the minimal package only, not a service executable. |
| Disposable ASGI/Pydantic + SQLAlchemy probe | PASS: typed JSON round trip, invalid integer rejected, SQLite JSON function available. No production API behavior tested. Initial synchronous TestClient probe emitted a deprecation warning; asynchronous transport is the selected replacement. |
| Ruff on `backend/mediamark` | PASS: minimal package passes configured checks. |
| `npm ci` | PASS: 122 packages installed from lock; audit reported zero vulnerabilities at execution time. |
| `npm run build` | PASS: strict TypeScript check and production Vite build. |
| `npm exec vitest -- --version` | PASS: Vitest 5.0.5 runs under Node 22.22.2. No application tests exist/run yet. |
| Phase 1 artifact validator | PASS: 87 artifact checks, including schema fixtures, 12-table DDL and 42 document links, revalidated under Python 3.14.2 / SQLite 3.50.4. Increased count is document links, not new application tests. |
| `npm run tauri -- info` | PASS after enabling local Rust: WebView2/MSVC/Rust/Cargo/rustup detected. Initial missing-Rust diagnostics are resolved. |
| Rust MSVC compile/link/execute probe | PASS: pinned Rust 1.99.1 compiles a disposable program for x86_64-pc-windows-msvc; generated executable runs. No Tauri application code tested. |
| Source whitespace and Git exclusions | PASS: 53 source files checked; local environments, Rust binaries and build output are ignored. |

At B-010 completion, no application tests or native packaging had run; that historical state is superseded below. By the end of B-011 there was no HTTP service. B-012 adds that service and its tests. Migration, simulated playback, clean-VM, CI and live VLC gates remain open; no collection was introduced.

## B-011 local spike

Added the frozen Python lifecycle process, strict private stdio bootstrap/shutdown protocol, Rust supervisor and kill-on-close Job Object, explicit native command ACL, Tauri configuration/Cargo lock, Windows icon, sidecar build/portable staging scripts and sanitized UI status. See [protocol](../architecture/SIDECAR_PROTOCOL.md), [ADR-006](../decisions/ADR-006-sidecar-lifecycle-spike.md) and [full evidence](B011_SIDECAR_REPORT.md).

Local results: release Tauri build passes; 16 Python tests, six Rust lifecycle tests and five frontend tests pass. Ruff, rustfmt and Clippy pass. Artifact validation passes 100 checks/55 local links; 77 text source files pass whitespace validation, with generated binaries/environments excluded from Git. A staged native executable in a path containing spaces starts its packaged child with system Python absent from PATH; abrupt parent termination removes that child. The Python bundle separately runs from a Unicode path. Rust tests verify graceful child shutdown, bounded timeout/forced cleanup and preservation of unrelated processes.

Unverified: clean Windows VM without Python; rendered native UI/real IPC display and normal window-close interaction. The computer-use helper failed to connect to its native pipe, so no screenshot or visual assertion is claimed. No NSIS installer or signed distribution was tested. These remain explicit B-011 packaging evidence gates, while API development can proceed per the Phase 2 plan.

## B-012 API/security

Implemented authenticated FastAPI liveness/readiness on an exclusive ephemeral loopback socket, scoped runtime credential, exact process Origin/Host/client checks, narrow preflight and bounded body/header/time/rate policies. Errors omit private request/exception contents. Protocol v2 acknowledges the real serving port; v1 is rejected. Rust derives the main-page Origin after navigation and exposes connection credentials only through restricted memory-only IPC. The frontend shows Ready only after authenticated HTTP, with storage explicitly not configured.

Evidence: [B-012 report](B012_API_REPORT.md), [API security](../architecture/API_SECURITY.md), [ADR-007](../decisions/ADR-007-authenticated-local-api.md). Current suites: 58 Python tests, eight Rust tests and 11 frontend tests, all passing. Current release build/portable stage pass. Source/frozen live HTTP and native loopback/origin/cleanup smoke pass. Ruff check/format, rustfmt, Clippy with warnings denied, 122 artifact checks/77 local links, backend lock consistency and whitespace across 88 text sources pass. Generated runtimes remain ignored and no test app/sidecar/fixture processes remain.

At the B-012 snapshot there was no database; B-013 supersedes that state below. No event-write API exists. Native visual IPC/CORS, normal window close and clean-VM distribution remain open.

## B-013 storage/recovery

Implemented 12 SQLAlchemy mappings, frozen Alembic revision `0001`, OS database ownership, local-root validation, FK/WAL/FULL/busy settings, explicit transactional DDL, a minimal device repository and thread-owned single-commit/default-rollback Unit of Work. Online backups are verified and restore only to new files. Unknown/corrupt schemas and incomplete main/WAL sets are preserved and refused. API/frontend readiness requires actual storage checks, run off the event loop. Protocol v3 privately supplies the root and sanitized storage failures.

Evidence: [B-013 report](B013_STORAGE_REPORT.md), [storage contract](../architecture/STORAGE.md), [ADR-008](../decisions/ADR-008-sqlite-storage-recovery.md). All 87 Python, nine Rust and 14 frontend tests pass, including 25 real-file migration/recovery tests covering actual process death during writes/upgrade, WAL snapshot/restore, failed backup/commit, ownership, URI paths and schema integrity. TypeScript/Vite and the locked native release/portable build pass, as do rebuilt frozen/native smoke tests. Ruff check/format, rustfmt, Clippy with warnings denied, backend lock consistency, 141 artifact checks/96 local link targets and whitespace/exclusion checks across 108 text sources pass. No test processes remain. Native tests use isolated roots, never the user's database.

This is not playback persistence: event ingestion/projections, simulation, full catalog/dashboard and VLC remain future items. There is no prior production revision to test seeded cross-version upgrades, and no backup/restore GUI. Clean-VM, visual/window-close, actual disk-full/power-loss and large-history performance evidence remain open.

## B-014 event validation/canonicalization

Implemented strict immutable v1 Pydantic evidence DTOs in `ingestion`, bounded UTF-8 JSON decoding with duplicate-key/non-finite rejection, per-event sequence/state/end checks and revalidated canonical bytes/SHA-256. Four shared vectors specify Unicode/null/end/scientific-rate encoding. Tightened the schema's adapter-name pattern after parity tests exposed a trailing-newline loophole; recorded strict integer and exact serialization decisions in ADR-009. Pure domain, HTTP routes, DB revisions, native/frontend runtime and dependency locks are unchanged.

Evidence: [B-014 report](B014_EVENT_CONTRACT_REPORT.md), [contract](../../packages/event-contracts/README.md), [ADR-009](../decisions/ADR-009-event-validation-canonicalization.md). PASS: 170 contract tests, 257 full backend tests, Ruff check and format (31 files). Existing frozen/native integration tests still exercise the B-013 artifact; new event modules are source-tested, not a newly packaged intake path. Frontend/Rust checks and a new native release were not repeated because those components did not change. Clean-VM/visual/VLC and cross-language encoding remain unverified. No commit/push performed.

No session-neighbor checks, event intake/deduplication or projection exists yet; B-014 validates individual observations and content identity only.

Artifact/cleanup checks also pass: 155 artifact checks including 110 local link targets, whitespace/exclusions across 115 text sources and `git diff --check`. No test app/sidecar/fixture processes remain. Mermaid sources are unchanged; only their inventory was checked in this item.

## B-015 through B-019 continuation; offline catalog/replay

B-015 now adds scoped atomic intake and provisional source/playable provisioning, immutable bindings, monotonic checks, concurrent idempotency/conflicts, pure session/progress reduction and paginated reads. B-016 adds isolated explicit simulation and startup recovery. B-017 adds persisted React views and browser HTTP/restart evidence. B-018 adds single-instance handling and restricted restart; B-019 adds a Windows workflow definition. Clean-VM, rendered native IPC/CSP/window-close and remote CI execution remain open, so full Phase 2 release completion is not claimed.

Following the user's request to continue to the first player-connection handoff, B-020 adds offline catalog/episode editing, search and revisioned source confirmation with atomic old/new progress rebuild. B-030 adds replay and tests for gaps/permutations, terminal suffixes, skew, rate/seek/null evidence, interrupted prefixes and completion history. No schema revisions or raw events were changed. Full performance and live player behavior are still separate gates. See [foundation readiness](FOUNDATION_READINESS.md), [ADR-010](../decisions/ADR-010-transactional-playback-foundation.md) and [ADR-011](../decisions/ADR-011-manual-catalog-and-vlc-probe-gate.md) for exact evidence and limitations.

Current verification: 326 backend tests, 25 frontend tests, nine Rust lifecycle tests and one real HTTP browser/restart/catalog-confirmation scenario pass. Python/Rust lint/format, TypeScript/Vite, locked native release/portable staging, frozen playback/catalog reads and native second-launch/owner cleanup pass. A bounded actual-lease check accounts for Windows post-exit handle cleanup. Source inventory checks cover 146 text files; backend lock is unchanged. No tests were removed or unverified VLC/clean-VM/visual/remote-CI gates marked complete.

## Next user-dependent work

B-040: installed VLC reports 3.0.23; source contract checked and a bounded developer read probe is prepared. The user must enable its local HTTP interface, bind to 127.0.0.1 and enter the chosen password at a local prompt. See [VLC connection guide](../development/VLC_CONNECTION.md). No VLC or Spotify connection, password reading, automatic polling, resume/control or support claim has been made. B-041/042 follows actual probe observations, not assumptions from simulation.

## 2026-10-29 VLC continuation (supersedes the handoff above)

The user supplied successful stopped/playing/paused VLC 3.0.23/API 3 probe summaries with local URI/position/duration available during playback. B-041 now adds explicit per-session enable/disable, native Windows endpoint ownership checks, bounded HTTP reads, provider normalization, sequenced event intake, retry/backoff and a Connections password/status screen. Passwords are memory-only; no auto-enable after restart or player control. The seconds-based response is checked against pinned source; actual desktop collector/seek/EOF evidence remains separate. See [ADR-012](../decisions/ADR-012-opt-in-vlc-observation.md), [B-041 report](B041_VLC_ADAPTER_REPORT.md) and the updated [connection guide](../development/VLC_CONNECTION.md).

Next: user validation in the rebuilt app, followed by B-042 Windows credential storage and explicit resume. Full clean-VM/native visual/remote CI gates remain open. B-041 stop retains the last position and does not infer completion.

B-041 verification: 359 backend tests (32 new adapter cases plus one real fake-player HTTP/storage integration), 31 frontend tests, nine Rust lifecycle tests and one expanded real-API browser scenario pass. Latest locked release/portable staging and frozen httpx/Windows ownership rejection pass. Ruff/format (59 Python files), rustfmt/Clippy, backend lock (52 packages), 205 artifact checks/160 local link targets, whitespace/exclusions across 158 text sources and `git diff --check` pass. No test app/sidecar/fixture processes remain. No commit/push performed; user collector validation still open.

## 2026-10-29 filename display correction

The user reports saved live progress and provides a native paused/0:33 screenshot, but titles remain generic. B-041a adds observed filename labels as local provisional catalog metadata, outside immutable events, with manual-match protection and transaction/retry regression coverage. Existing generic labels refresh on the next observation. See [ADR-013](../decisions/ADR-013-observed-playable-labels.md) and [title correction evidence](B041_TITLE_FIX_REPORT.md). This confirms the reported paused/live/native subset, while seek/restart/completion/control and updated title rendering remain separate user checks.

PASS: 371 backend tests with the native-owner smoke explicitly excluded during the user's live session, plus 52 targeted fresh-runtime checks; Ruff/format (60 Python files), TypeScript/Vite, locked release, 214 artifact checks/169 links, 161-source whitespace/exclusions and Git diff checks. A separate `runtime/portable/MediaMark Title Fix` candidate preserves the running installation. The user must close the old app, launch that build and reconnect to populate existing labels. No user data/password was inspected; no commit or push performed.

## 2026-10-30 local player extension

The user requests local movies/shows and playback in MediaMark with shared VLC progress. B-046 adds explicit imports and a WebView2 player through independent local-media boundaries, reuses existing schema/intake/policy, protects manual identities and retains the single installer. This is a scoped blueprint extension, not a universal codec engine or broad scanner. See [ADR-018](../decisions/ADR-018-local-import-and-playback.md) and [B-046 evidence](B046_LOCAL_PLAYER_REPORT.md) for current results and open native/codec gates.

## 2026-10-30 folder and filename organization

B-047 extends local imports with an explicit native folder walk, editable filename suggestions and persisted numerical episode ordering. No schema change, disk rename or background watcher. Each chunk preserves manual identity and existing intake. See [ADR-019](../decisions/ADR-019-reviewed-folder-imports.md) and [B-047 evidence](B047_FOLDER_IMPORT_REPORT.md).

## 2026-10-30 audio incident

The user reports no in-app sound, same file works in VLC. Earlier muted/silent synthetic media did not test audio output. B-048 adds clear audio controls and a local test tone, upgrades automated evidence to nonzero unmuted decoding, and preserves the open native/codec incident. See [audio report](B048_AUDIO_REPORT.md); do not claim the user's file is fixed without further evidence.

## 2026-10-30 actual E-AC-3 defect

The user supplied the affected media. Local read-only container inspection identified H.264/E-AC-3. Original decoded audio was zero; a full local video-copy/AAC result decoded nonzero audio at the same position with the original duration. B-049 implements bounded offline preparation through installed VLC, retaining original file/progress identity and removing duplicate custom volume controls. See [ADR-020](../decisions/ADR-020-local-audio-compatibility.md) and [codec evidence](B049_AUDIO_CODEC_REPORT.md). Native installed/speaker acceptance remains separate.

## User-prioritized library and player (v0.3.0)

B-051 adds canonical title shelves, searchable show/movie cards, season/episode details and manual save-before-switch navigation. Player adds ten-second seeks, speed, scoped shortcuts, time remaining, supported PiP and local SRT/VTT. Schema/event policy and shared exact-file VLC identity are unchanged. See [validation and native limits](B051_LIBRARY_PLAYER_REPORT.md) and [ADR-021](../decisions/ADR-021-grouped-library-and-player-tools.md).

## 2026-11-11 player lifecycle hardening

B-044a addresses reproduced asynchronous close/activation and restore guards in v0.3.1 without backend/event/schema changes. Local close waits for exact pending session cleanup; unmounted activation cannot restart, Retry saving requires metadata restore and duration-boundary bookmarks never reset to zero. See [hardening evidence](B044_PLAYER_HARDENING_REPORT.md) and [ADR-022](../decisions/ADR-022-player-lifetime-and-restore-guards.md). Installed WebView2/audio and upgrade acceptance remain user-dependent; no connection credentials are needed.

## 2026-11-11 audio preparation restart defect

The user supplied a screenshot of pre-playback preparation failure. Isolated reproduction found the Windows CRLF cache marker rejected on next startup; v0.3.2 writes exact bytes and accepts the two exact known legacy/canonical forms. Existing cache ownership and bookmarks need no deletion/reimport. See [B-049a report](B049_CACHE_RESTART_REPORT.md) and ADR-020 addendum. User episode/speaker acceptance remains open.

2026-11-11 user acceptance: the user confirms the updated audio/playback issue is working after v0.3.2. This closes the reported preparation/audio incident for that installed setup; it does not independently verify every codec, subtitle/PiP, full VLC handoff matrix or clean-machine installation. Next bounded work is B-044b performance measurement.

## 2026-11-11 performance hardening

B-044b adds isolated repeatable large-history measurement and a bounded event-read/projection-reuse optimization in v0.3.3. Normal-history latency targets pass locally; long-session and broader release gates are reported separately, not inferred. See [performance report](B044_PERFORMANCE_REPORT.md) and [ADR-023](../decisions/ADR-023-playback-performance-measurement.md).

## 2026-11-19 long-session design and parity

Completed the B-044c design/parity slice under ADR-024. A test-only constant-state append candidate matches unchanged full replay across randomized prefixes, gaps/late terminals, recovery and 10k-observation histories. Fifty new cases and 53 adjacent tests pass. The implementation contract specifies commit-only cache publication, explicit mutation tracking, bounded ownership and full-replay fallback. Production/runtime/schema and installer remain v0.3.3; long-session NFR-005 and runtime integration are still open. See [design report](B044_LONG_SESSION_DESIGN_REPORT.md).

## Runtime continuation - 2026-11-19

B-044c runtime integration is implemented locally in v0.3.4: indexed neighbor validation, pure append state, a Database-owned 128-entry LRU and commit/read-only publication guards. Schema, event contract and policy-v1 remain unchanged. Cold, late, recovered and invalidated histories retain full replay. The prior design-only status above is historical. See [runtime validation and measurements](B044_LONG_SESSION_RUNTIME_REPORT.md) for acceptance and remaining release gates.

Local runtime gate: 531 source tests and six browser scenarios pass. Long-profile write/history p95 are 16.194/5.695 ms at 4.990 actual writes/s, with forced full replay API equality. Cold history remains 1453.066 ms. Next is B-044d sustained concurrent/restart validation; no Spotify setup is needed for that slice.

Release artifact v0.3.4 built and verified: seven fresh installer/frozen checks pass (538 backend cases total), plus six browser scenarios, strict TypeScript/Vite, Ruff/format and 336 artifact checks. Canonical installer hash and acceptance limits are in the runtime report. Installed upgrade/clean-machine/remote CI remain open.

## 2026-11-26 bounded concurrent and crash validation

B-044d adds a developer-only automatically isolated reliability runner and 11 small CI cases, with no application/schema/dependency/package change. 542 backend source tests pass in 33.63 seconds; Ruff/format pass across 90 Python files. Two 120-second 100k-event profiles accept 591 new events and 118 duplicate retries each; all paginated results/raw-column digests/bookmarks/counts/integrity agree with cache-disabled full replay. Write p95 25.462/25.139 ms at actual 4.917/4.920 Hz. Cold long history is 1493.668 ms; one normal write takes 245.123 ms. Three owned 10k-event process terminations preserve commit/rollback/recovery semantics, each with one disclosed transient `storage_in_use` retry. No immediate native restart or hours-long/exact-rate guarantee is inferred. See [complete evidence and limitations](B044_SUSTAINED_RELIABILITY_REPORT.md).

The stable installer remains v0.3.4. User data/player/settings and the installed build were not modified; no commit or push was performed. Next: B-044e keyboard/contrast review and a separate isolated native restart acceptance check; cold-history and broader native/installed/clean-VM/remote-CI gates stay open.

## 2026-11-26 keyboard and focus hardening

B-044e / ADR-025 adds explicit page/show/player focus destinations and request/connection-owned Library search focus, while preserving forms, polling cancellation and playback save/lifetime guards. Native video/form/editable/modified key events keep their own behavior. Enabled-control boundaries, navigation focus visibility, 320px/200% CSS reflow and long-title wrapping/clamping are improved. Release v0.3.5 retains the stable single installer and application/data/vault identity. See [accessibility report](B044_ACCESSIBILITY_REPORT.md) for final counts, scoped contrast data and package evidence.

This is scoped browser/DOM evidence, not full NFR-006 or native screen-reader/video-control certification. No user database/credentials/player preferences or running installation is changed. Next bounded UI work is B-044f form-completion focus/announcements; native restart/installed/AT/clean-machine, cold-history and remote-CI gates remain open.

Final v0.3.5 validation: 73 frontend unit cases, ten browser scenarios, seven fresh final installer/frozen cases, strict TypeScript/Vite and locked Tauri/NSIS packaging pass. Scoped measurements cover 125 text nodes and 17 enabled control boundaries; minima 5.124:1/3.893:1, with 96 complex-background measurements explicitly skipped. 353 artifact checks/308 links and whitespace validation pass. Canonical installer size/hash and full limits are recorded in the accessibility report. No commit or push was performed.

## 2026-11-26 fast compatibility playback

The user's slow local-player report reprioritizes B-052 before further form accessibility work. Whole-file audio conversion was a startup barrier; a generated five-minute fixture took 23.948 seconds. ADR-026 adds scoped authenticated, on-demand six-second H.264/AAC sections, lazy local hls.js loading, original full-timeline bookmarks, owned cancellation and atomic bounded output. Compatible files keep their direct path; unsupported-MSE runtimes retain the earlier fallback. No source/event/schema identity changes or external streaming are introduced. Compatibility video/stereo quality and native/user-file limits are explicit.

See [B-052 evidence](B052_FAST_PLAYBACK_REPORT.md) for final timing/check counts and v0.3.6 installer hash. Native installed/user-file/speaker, clean-machine/registry-reinstall/remote-CI and previous unrelated gates remain open. No user media/database/VLC settings or installed application was used or modified by automated tests; no commit/push was performed.

Final v0.3.6 release validation: 558 backend source cases plus seven fresh installer/frozen cases (565 total), 78 frontend unit cases and eleven browser scenarios pass. Strict TypeScript/Vite, Ruff/format and locked Tauri/NSIS packaging pass. The stable installer is ready for normal close/install/restart; the user's installed application was not replaced automatically.

## 2026-11-26 seek buffering correction

B-052a / ADR-027 follows the user's seek-buffering report before B-044f. v0.3.7 uses two-second on-demand sections, request-local cancellation, owned TS clock normalization and decoder preroll/tail trimming with independently decodable frames. Sustained audio/video, repeated seek and saved-position restore pass locally: 569 backend source, 78 frontend and eleven browser cases. Latest generated-media far seek is 1.936 seconds, buffered return 0.243 seconds, reopen 0.951 seconds; these are not universal native targets. See [complete evidence and final installer verification](B052A_SEEK_BUFFERING_REPORT.md). Exact user-file/native/installed acceptance and previous unrelated release gates remain open. No user data/settings/installed app was modified and no commit/push was performed.

B-052a bounded implementation/package gate: DONE locally. Stable v0.3.7 installer built; seven fresh final packaged cases pass (576 backend cases total), with TypeScript/Vite, locked NSIS and artifact validation passing. User-installed/native affected-file acceptance remains OPEN.

## 2026-11-27 form feedback and focus

B-044f improves import review, advanced catalog forms and VLC action feedback in v0.3.8. See [ADR-028](../decisions/ADR-028-form-feedback-and-focus.md) for focus destinations, live regions and the folder picker limitation.

Validated 83 frontend unit tests, all 11 browser scenarios and a targeted rerun with catalog focus assertions. Seven installer payload and frozen backend checks passed in 19.72 seconds. TypeScript, Vite, locked NSIS packaging and 382 artifact checks passed. The full backend source suite, installed upgrade and native assistive technology checks were outside this run.

The v0.3.8 installer is available at `dist/MediaMark-Setup.exe`. It is 23,840,973 bytes with SHA-256 `cfb5aaf68e9a94b5ab0f64fe23eeea4fff73056913478e2cc481549816871d67`.

## 2026-11-27 native restart follow-up

The relocated desktop smoke now attempts an immediate restart after forced owner exit with seeded playback. A running MediaMark desktop in the same Windows session stopped the test at its single-instance preflight. The current release executable was staged and its checksum matched the release build. Desktop readiness after restart remains open.

An isolated Rust supervisor probe used the v0.3.8 frozen backend. The first owner was killed, and the second was launched immediately against the same synthetic root. The process spawn returned in 7.0 ms, its readiness marker was observed in 731.2 ms, and storage retained the 754000 ms bookmark. This is one supervisor observation. All ten Rust sidecar lifecycle tests also passed.

The relocated v0.3.8 desktop subsequently passed after the existing window closed. The first relaunch returned from spawn in 77.2 ms and reached observed loopback health in 3404.6 ms after relaunch began. It acquired the same database lease and retained the 754000 ms bookmark. The shell test passed in 7.15 seconds. Windows process and socket discovery contributes to the observed timing.

## 2026-11-27 player layout

v0.3.9 responds to the user's player screenshot. The video frame and grouped toolbar form one main panel. Save and close is visually prominent, and episode buttons display their actual adjacent titles. Sound help and the VLC handoff sit below playback. Native controls and save-before-switch semantics follow [ADR-021](../decisions/ADR-021-grouped-library-and-player-tools.md).

Validated 83 frontend unit tests, 11 browser scenarios, seven installer payload and frozen backend checks, and one isolated native restart. Reviewed browser captures at 998 and 320 pixels with no player overflow. The next episode description and save-before-switch were verified in the same browser scenario. The second v0.3.9 desktop launch reached observed loopback health in 2959.1 ms and retained the 12:34 bookmark. Installed visual and native assistive technology acceptance remain open.

Locked NSIS packaging, TypeScript/Vite and 386 artifact checks passed. The canonical v0.3.9 installer is 23,844,159 bytes with SHA-256 `430ca2ea20b4b9ce3b536fe7302f2b4175728d913c20b2411bd77d8adfedcb37`.

## 2026-12-04 native libVLC prototype

The development-only [libVLC prototype](../decisions/ADR-029-native-player-prototype.md) rendered and decoded audio from the original affected episode. Two isolated runs on libVLC 3.0.23 x64 began video and audio output in 353 and 322 ms. The second run verified 7:00 and three other landings in 10?105 ms with 1920?1080 video. Playback advanced 8022 ms during a 4003 ms observation at 2?, with 195 displayed frames and 291 audio output buffers. After database reopen, the saved bookmark restored within 10 ms of the saved position. The generated H.264/E-AC-3 fixture also exercised the same route. Timing uses observed frames and player position, not audio/video capture or physical speaker verification. The Tauri player and installer were unchanged.

## 2026-12-04 native player in the main window

ADR-030 wires libVLC, its owned child surface, and playback controls into the main Tauri player. In a fresh isolated Windows source run using the supplied episode, the visible native child matched the 699 ? 393 UI slot and rendered 241 distinct screen colors in a sampled frame. The UI seeked to 7:00 and then jumped ten seconds. At 2?, the native clock advanced 8440 ms in 4214 ms with 202 displayed frames and 265 audio output buffers. Save and close persisted 438543 ms. Reopening in the native player displayed 438500 ms. Audio counters confirm output buffers, with physical speaker checks still open.

The tested runtime was the official portable x64 libVLC 3.0.23 supplied to the debug build. The current installer and installed app were unchanged. The native controls cover play/pause, timeline and ten-second seeks, rate and volume. Fullscreen, external subtitles and picture in picture remain on the compatibility path. See [ADR-030](../decisions/ADR-030-native-player-in-main-window.md).

Verified the locked Windows debug build, four Rust unit tests, 29 targeted backend cases, TypeScript, 85 frontend unit tests, 11 browser scenarios, and 396 artifact checks. The native test used the source shell with its rebuilt frozen sidecar and a separate data root. Installer and clean-machine verification remain outside this source integration.

## Native fullscreen follow-up

The reported pixelation and stuck audio came from the installed v0.3.9 browser player. The running process used the installed executable and had no libVLC module loaded. Windows had a 32-bit VLC installation. The isolated source test used the previously verified x64 runtime, a separate app identifier and a temporary database while the installed app was left alone. The native HWND rendered in a 1920 × 938 fullscreen slot with the controls below it.

## v0.4.0 installed update

Built and verified the stable installer with the hash-pinned VideoLAN 3.0.23 x64 runtime and notices. All seven installer and frozen-sidecar checks passed. The 61,070,091-byte setup has SHA-256 `b0118944a31b96c845fa1d4f00c8c9d2fb965feb45fcb9beec8f7d171423fb02`. Applied a normal close and in-place current-user update. The registered path was unchanged, and the library database and VLC settings fingerprints matched before and after installation.

The actual installed executable loaded the packaged runtime in an isolated data root. It rendered native fullscreen video, sought to 18:26 and skipped ten seconds, displayed 265 frames and reported 374 audio output buffers over 10.64 seconds at 1×, and advanced 8.43 seconds in 4.22 seconds at 2×. Save and close persisted 1135343 ms and reopen restored 1135300 ms. The Exit fullscreen button passed. One scripted Escape attempt timed out after using the speed selector. The regular installed app was then opened with its existing library, and its backend returned HTTP 200 on loopback health. Physical speaker and clean-machine checks remain open.

On the affected episode, the fullscreen source test reached 18:26 and performed a 10-second skip. At 1×, the native clock advanced 10858 ms over 10865 ms, displaying 271 frames and reporting 381 audio output buffers. The longest interval between observed clock advances in that sample was 236 ms. At 2×, it advanced 8438 ms over 4221 ms, with 202 frames and 266 audio buffers. Escape exited fullscreen and the saved position reopened within 79 ms. Source test and audio output counters do not establish behavior in the old installed player or physical speaker output. The stable installer was left unchanged.

## v0.4.2 fullscreen playback dock

The persistent strip is now a centered dock with icon controls and a filled timeline. It hides after 2.6 seconds of playback inactivity and keeps the video at the same size. In the isolated installed Windows test, the native surface measured 1920 × 1080 with the dock visible and hidden. The test verified that the HWND cutout cleared on hide and returned on a WebView pointer event, Tab focused playback controls, pausing kept the dock open, Escape exited after pausing, and the bookmark was saved. Physical cursor wake over the native child was not verified because the isolated window could not obtain foreground input in the harness.

TypeScript, 85 frontend unit tests, 11 browser scenarios, four Rust tests and seven installer/frozen sidecar cases passed across the fullscreen update. The 61,083,226-byte stable installer has SHA-256 `939555232e7cf2e53604d9239fdde3d1ca797b8f967ae6cc8753d4ad99af005e`. The installed version is 0.4.2 at the existing location. Library database and VLC settings fingerprints matched across the installer run, and the regular app reopened with loopback health HTTP 200.

## v0.4.3 fullscreen dock corners

The native window cutout uses the dock's rounded CSS geometry in device pixels. In the installed Windows build, a synthetic clip verified that video remained visible immediately outside all four curved corners and that all four straight edges cleared for the controls. Hiding the dock restored the complete 1920 × 1080 surface. Pointer events in WebView, Tab, Escape and bookmark saving passed in that same run. A direct launch from the installer extraction did not open native playback, so native acceptance is based on the installed build.

TypeScript, 85 frontend tests, five Rust tests and seven installer and frozen sidecar checks passed. The 61,075,252-byte stable installer has SHA-256 `19a96ef6e8e29a890b42f681e2cbf962b87a155844409fd230601401491a2281`. The normal 0.4.3 upgrade preserved the library database and VLC settings fingerprints. The regular app reopened and returned loopback health HTTP 200.

## 2026-12-07 installed VLC milestone

The user confirmed that MediaMark tracks the VLC timeline, saves the last-played position, and resumes at that position in VLC from the saved entry after a MediaMark restart. This verifies the core playback loop on their installed setup. See the [resume evidence](B042_RESUME_REPORT.md) for the broader checks still open.

## 2026-12-07 release verification

GitHub exposed two source-map dependency problems: an unavailable trace-mapping version range and an unpublished gen-mapping tarball URL in the lockfile. The frontend pins the published trace-mapping 0.3.31 and gen-mapping 0.3.13 releases. The native libVLC symbol signatures are explicit and strict Clippy passes.

The initial backend run passed 576 cases, including the isolated real-VLC setup, tracking and resume case. The portable native restart case requires exclusive use of the app identifier, so it was run separately with the regular app closed. These checks run on the existing Windows machine. Windows Sandbox was unavailable, so clean-machine installation and a network-disconnected run remain open.

## 2026-12-08 consolidated playback history

MediaMark v0.4.13 groups Home recent activity and History by exact local file or YouTube video before pagination. The latest bookmark replaces the prior position, including backward seeks and rewatches. Local bookmarks are shared between VLC and MediaMark. See [ADR-037](../decisions/ADR-037-one-history-item-per-media.md).

Validation passed in 401 backend unit and contract cases, 94 frontend unit cases, nine focused browser cases, an isolated real-VLC round trip, and a read-only extraction and smoke test of the Windows installer. The installer was built at dist/MediaMark-Setup.exe. The existing installed app and personal library were untouched.

## 2026-12-08 native subtitle selection

MediaMark v0.4.14 adds a subtitle picker and track selector to the native playback dock, including fullscreen. Local SRT and VTT tracks apply to the current playback session. See [ADR-038](../decisions/ADR-038-native-player-subtitles.md).

TypeScript, 95 frontend unit tests, nine Rust tests including the isolated libVLC subtitle test, two focused browser tests, strict Clippy and the read-only installer smoke test passed. An isolated libVLC frame-capture check also detected rendered caption pixels on generated video. The stable Windows installer was built and verified. The installed user copy was untouched.

## 2026-12-12 Windows account sign-in

Windows v0.4.15 adds optional email account creation, sign-in, saved session verification and device sign-out with the hosted MediaMark Supabase project. Refresh tokens are kept in Windows Credential Manager. Account setup is documented in [the Supabase guide](../development/SUPABASE_SETUP.md) and [ADR-042](../decisions/ADR-042-optional-app-account.md). Existing local profiles and playback remain available.

Validation passed in 403 backend cases, 97 React unit cases, two browser accessibility cases, and the frozen Windows installer payload test. The hosted project advertises email signup and requires confirmation. The user's live email confirmation and sign-in, profile linking and bookmark synchronization remain unverified.

## 2026-12-12 Startup welcome and Google sign-in

Moved account entry to the startup welcome on Windows, with offline guest entry, the Google browser flow, existing email sign-in and saved account continuation. Windows Connections remains the place for player integrations. [ADR-043](../decisions/ADR-043-startup-account-choice.md) records the callback and device credential handling. The hosted project's public settings currently show Google disabled. [Supabase setup](../development/SUPABASE_SETUP.md) lists the one-time configuration steps.

Packaged Windows 0.4.16. Validation covered 405 backend unit/contract cases, 100 React cases, six accessibility and seven playback browser cases, the Windows installer payload check. Google exchanges used synthetic browser callbacks. Hosted Google sign-in and the Windows installer upgrade still required verification at this point.

Windows 0.4.17 fixes the local service's CORS preflight allowlist for account writes. The allowlist accepts only the known account operations from the desktop origin. The subsequent request still requires the account scope and a runtime credential. Regression coverage verifies the sign-in, refresh, sign-out and Google routes with browser preflight headers, including the installer payload. A hosted check confirmed that Supabase directs the browser to Google's sign-in page with the configured project callback.

## 2026-12-12 Desktop Profile Taste Wall

Windows 0.4.18 adds a read-only Profile with Shows, YouTube channels and Video types. It counts distinct recent items per source and can be entered from the sidebar or avatar. The updated Chrome extension supplies channel handles and reported categories when available. Database revision `0002` preserves earlier activity and adds optional fields for those labels. The wall uses device-local history. [ADR-044](../decisions/ADR-044-profile-taste-wall.md)

Validation passed in 432 backend unit, contract and migration cases, 101 desktop unit cases, six accessibility browser cases and two Chrome extension browser cases. The extension browser fixture exercised channel and category capture through the playback API. Live YouTube markup and the user's installed setup still need acceptance.

## 2026-12-12 Midnight welcome screen

Windows 0.4.19 uses the user's selected Midnight design. The split layout becomes a single column in narrow windows. The existing Google, guest, email and saved-account actions remain available. Browser tests verify first launch, keyboard guest entry, 320-pixel reflow and decoding of the locally bundled artwork and Google mark.

## 2026-12-12 Taste Mosaic

Windows 0.4.20 applies the selected Mosaic layout to Profile. Two featured show tiles use a local decorative landscape, channel handles use colored cards, and video types show counts in compact rows. The responsive layout stacks the shelves in narrow windows. [ADR-044](../decisions/ADR-044-profile-taste-wall.md)

Windows 0.4.21 centers the profile mark in its round top-bar button. The browser regression measures the glyph against the button at 1280- and 320-pixel widths.

YouTube extension development build 0.3.5 supports absolute and legacy watch-owner links and saves late channel metadata while a watched video remains paused. Taste Wall adds category bars using provider labels or clearly marked offline title estimates. Existing titles can contribute immediately in a desktop development build. Old videos without owner metadata acquire channel labels on a later observation. [ADR-044](../decisions/ADR-044-profile-taste-wall.md)

Windows 0.4.22 includes the category bars and extension 0.3.5 in the stable installer. The channel shelf displays the three highest counts from the recent history sample. A unit test verifies the cap, ordering and recency tie-break.

Windows 0.4.23 includes extension 0.3.6, which also reads the video-ID-matched category already available in the YouTube player. It keeps the existing watch-page metadata route and sends only the category label from the player. A Chrome regression verifies a current-player category when the page has no genre tag and the initial player response belongs to another video. The desktop adds specific title and channel-handle signals for estimates. The stable installer payload test passed.

Windows 0.4.24 adds 20 general YouTube topics plus Conspiracy & Mystery, a Documentary subject breakdown, and fact-check labels. Classification uses existing saved titles and optionally a 160-character description excerpt from the matching player response. Migration `0003` preserves prior history and credentials. Extension 0.3.7 carries the excerpt in optional observation metadata while the event body stays on v1. Both earlier database revisions passed upgrade checks, and the extracted installer payload saved and returned an excerpt through scoped YouTube history.

Windows 0.4.25 consolidates Topics, Documentaries and Conspiracy & Mystery under Profile's YouTube categories tab. It pages through all locally saved videos, deduplicates rewatches by YouTube ID, retains old metadata after re-pairing, and expands each group into a newest-first title list. The overview keeps its recent shelves. The installer payload test verified category history from the packaged local service. [ADR-044](../decisions/ADR-044-profile-taste-wall.md)

## 2026-12-15 Windows desktop focus

Windows desktop and the YouTube extension are the active scope. Android and PC-to-tablet bookmark sync are retired from the active roadmap. B-086 tracks the next Windows release verification milestone. [ADR-045](../decisions/ADR-045-windows-desktop-focus.md)

B-086 started with the existing 0.4.25 package. A fresh extracted Windows launch created empty history, and an extracted launch with a 0.4.14 fixture migrated the database and retained its 12:34 bookmark across abrupt restart. The clean wizard upgrade and live installed Chrome checks remain open. [Verification record](B086_WINDOWS_VERIFICATION.md)

## 2026-12-15 Cross-site anime bookmarks

B-087 defines an opt-in Chrome integration and a site-independent episode bookmark. A synthetic catalog regression verifies two separate source identities linked to one episode, retention of the earlier 12:34 bookmark while the second source has no position, a later rewind to 12:00, and replay after reopening the database. The catalog and intake suites passed 34 tests. Real site adapters and browser handoff require the initial episode-page examples. [ADR-046](../decisions/ADR-046-cross-site-anime-bookmarks.md)

B-087 Chrome development build 0.3.8 adds **Track this site** for ordinary HTTPS pages. Chrome keeps the explicit site opt-in and saves a bounded history of clearly labeled HTML5 episodes in the browser profile. The popup shows the most recent saved episode and timestamp for the current site. The Chromium scenario used generated video and fixture host permissions to verify opt-in, short-preview rejection, isolation from an unapproved site, restart, rewind, and stop. Both existing YouTube browser scenarios also passed. This slice uses generic detection; live-site coverage, desktop intake, and shared episode bookmarks remain open. The distribution installer was not rebuilt.

## 2026-12-16 Anime websites in desktop History

Chrome development build 0.3.9 sends new episode checkpoints to the running Windows service through a separate write credential. History has an Anime websites filter and shows the source host. The popup distinguishes a desktop acknowledgement from a Chrome-only save. Confirming sources through the catalog lets browser and VLC observations share one bookmark and one entry in All activity.

The Chromium fixture exercises the actual extension, local authenticated API, SQLite, and desktop History UI. It saves 12:34, checks the desktop shows that point and the host, restarts Chrome, then saves 12:00 and confirms the database still contains it after reopening. The fixture substitutes native discovery and uses synthetic media. A catalog regression covers two websites and a VLC source linked to the same episode. Automatic matching, timed handoff, live-site verification and installed Chrome registration remain open. [ADR-046](../decisions/ADR-046-cross-site-anime-bookmarks.md)

Chrome development build 0.3.10 reattaches approved observers on startup and after navigation if a registration is missing. The Chromium episode test relaunches the profile and saves progress to MediaMark before opening the popup. Both the episode and YouTube fixtures remove a registered observer and verify that the next page load restores capture. All three Chromium checks passed with synthetic pages and fixture permissions. [ADR-046](../decisions/ADR-046-cross-site-anime-bookmarks.md)

Windows 0.4.26 packages extension 0.3.11 and the Anime websites History filter. The reported episode page uses an iframe. The episode observer now covers same-origin player frames and offers an explicit permission for a visible player on a separate origin. The same embedded-player capture scenario passed in Chromium and Brave with generated video and isolated profiles. The reported site's live playback and the installed upgrade remain open. [ADR-046](../decisions/ADR-046-cross-site-anime-bookmarks.md)

Windows 0.4.27 repairs native browser discovery after the addition of the separate anime writer. The current user's two-grant Credential Manager record measured 1,194 bytes, above the original 1,024-byte read limit. The browser bridge now checks a browser-specific bound consistently at publication and discovery. The fixed reader discovered both grants for the running app without changing its approval. An isolated Windows vault regression verified the two-grant round trip. [ADR-046](../decisions/ADR-046-cross-site-anime-bookmarks.md)

Chrome development build 0.3.12 observes same-origin embedded players from the parent document. This covers players written into an initially empty iframe after page load. The Brave fixture now generates that delayed frame and verifies the desktop bookmark, then checks a separate cross-origin player with explicit permission. The desktop bridge on the reported installation returned both live grants. The updated extension has not been exercised on the user's open episode tab.

Windows 0.4.28 and extension 0.3.13 add anime covers from approved episode pages. The browser prefers declared portrait artwork, encodes a bounded JPEG, and uploads it only after the desktop accepts playback progress. MediaMark caches it locally for History and Saved progress. The Brave fixture verified that a portrait beats the first square image, denied an anonymous cover read, and found the cached cover after SQLite reopened. The reported episode page advertised a same-origin portrait after its square site icon. Live capture from the user's browsing session remains unverified. [ADR-046](../decisions/ADR-046-cross-site-anime-bookmarks.md)

Windows 0.4.29 groups Anime websites History into expandable show blocks with one poster, numbered seasons and episodes, and a timestamp for each saved episode. Absolute-numbered episodes appear under Episodes. Loading older history adds its rows to existing show blocks while preserving individual bookmarks. The locked Windows installer build, 106 desktop unit tests and extracted installer payload test passed. The installer wizard was not run. [ADR-046](../decisions/ADR-046-cross-site-anime-bookmarks.md)

Extension 0.3.14 improves discovery of an embedded player outside the viewport and clarifies the one-time host approval. The Brave regression verifies approval of an offscreen frame and independent capture from a second approved episode site, with both bookmarks persisted in SQLite. The reported episode page serves a Blogger frame. Live checkpoint delivery from that page remains unverified. [ADR-046](../decisions/ADR-046-cross-site-anime-bookmarks.md)

Extension 0.3.15 detects Blogger's nested `youtube.googleapis.com` player after playback starts. The reported Animepahe page embeds Blogger, and opening that player revealed the inner frame with a 1,415-second video. The Brave regression uses the same host chain with synthetic media. It rejects inner playback before approval and persists the checkpoint under the original episode site after approval. A bookmark from the live episode remains unverified. [ADR-046](../decisions/ADR-046-cross-site-anime-bookmarks.md)

The user's History screenshot confirms a live Animepahe capture and shows its page title creating a second show block. The desktop development build recognizes the site's title wrapper, places the saved episode in the existing show block, and keeps the timestamp and source. The regression also checks that unrelated and confirmed titles retain the word Watch. All 107 desktop unit tests and the production frontend build passed. [ADR-046](../decisions/ADR-046-cross-site-anime-bookmarks.md)

Extension 0.3.16 adds generic nested player discovery and multiple approved server paths per episode site. Brave and Chromium fixtures exercised unfamiliar hosts, a heading-only episode label, ambiguous frames, explicit nested approval, switching servers and retaining the saved episode after restart. Both Chromium YouTube scenarios passed. Live coverage across additional sites remains open. [ADR-046](../decisions/ADR-046-cross-site-anime-bookmarks.md)

Windows 0.4.31 bundles extension 0.3.17. History and Saved progress can reopen an episode in Brave or the default browser. Brave and Chromium fixtures verified seeking to 12:34 and 12:13 on synthetic players with a simulated desktop launch. The extracted installer payload, 372 backend contract cases, three native URL tests and 107 desktop tests passed. The desktop suite passed on rerun after a local player timing failure. The installed browser launch and live-site seek remain open. [ADR-046](../decisions/ADR-046-cross-site-anime-bookmarks.md)

Windows 0.4.32 fixes a missing Tauri permission that blocked both episode launch buttons in 0.4.31. The local main window now has a dedicated episode bookmark grant. Four native bookmark tests including the generated permission check and 107 desktop tests passed. Installed launch and live seeking still need verification. [ADR-046](../decisions/ADR-046-cross-site-anime-bookmarks.md)

Extension 0.3.18 reproduced the startup reset failure on the previous code in isolated Brave. The updated Brave fixture passed with a forced reset at 12:34 and a nested player at 12:13 after fragment removal. Live site confirmation remains open. [ADR-046](../decisions/ADR-046-cross-site-anime-bookmarks.md)

Extension 0.3.19 corrects episode numbers from the top-level path before saving and binds embedded checkpoints to the path at playback. The Brave fixture verified same-tab navigation with a stale title and reuse of the corrected bookmark after a fresh load. [ADR-046](../decisions/ADR-046-cross-site-anime-bookmarks.md)

Extension 0.3.20 scopes popup status to the current page and adds paused seek capture and Save current position. Isolated Brave verified a paused 19:01 checkpoint after a show change, manual saves on nested and direct players, and persistence after reopening storage. [ADR-046](../decisions/ADR-046-cross-site-anime-bookmarks.md)

Extension 0.3.21 removes the manual save action. Isolated Brave verified automatic periodic and paused saves without opening the popup during playback, tab close delivery, pre-consent exclusion and restart persistence. [ADR-046](../decisions/ADR-046-cross-site-anime-bookmarks.md)

Extension 0.3.22 adds automatic player access for opted-in sites. Isolated Brave and Chromium passed with simulated permission grants, previously unknown nested hosts, an excluded site, automatic checkpoints and return to manual approval after disabling the option. Native browser prompts and live site behavior still need confirmation. [ADR-046](../decisions/ADR-046-cross-site-anime-bookmarks.md)
