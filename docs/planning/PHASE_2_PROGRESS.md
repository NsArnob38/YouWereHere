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
