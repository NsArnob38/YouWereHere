# Prioritized development backlog

## Current priority

**B-086 Windows release verification** is in progress. Extracted 0.4.25 startup, database upgrade, bookmark recovery, and isolated native and extension checks passed. The next gate is a clean NSIS install and upgrade in a disposable Windows environment, followed by installed playback, live Chrome reconnection and timestamped YouTube resume. [Verification record](B086_WINDOWS_VERIFICATION.md)

Android items B-081 and B-082 and cross-device sync items B-083 and B-090 are retired from active development. The Android portion of B-084 is historical. Windows account sign-in and Taste Wall remain in scope. [ADR-045](../decisions/ADR-045-windows-desktop-focus.md)

**B-087 Cross-site anime bookmarks** is in progress. Chrome observes approved HTTPS players and delivers scoped checkpoints to Windows History. The existing catalog can link website and VLC sources to a shared bookmark. The next slice is proposing episode matches and applying a saved position when switching players. [ADR-046](../decisions/ADR-046-cross-site-anime-bookmarks.md)

The 0.3.14 browser build improves discovery and approval of embedded player hosts. Independent capture from two approved sites passed in the Brave fixture. Live verification on the reported episode page remains open.

The 0.3.15 browser build covers Blogger's nested player and verifies both approval and capture in the Brave fixture. Live Animepahe checkpoint verification remains open.

The user's History screenshot confirms live Animepahe capture. The desktop development build groups its wrapped page titles with the existing show while keeping episode-specific bookmarks.

Extension 0.3.16 generalizes B-087 player discovery to nested hosts and alternate servers. Verify additional live sites as examples become available. Automatic matching across different episode identities remains open.

Windows 0.4.32 restores the missing main-window permission for same-site resume with extension 0.3.17. Verify installed launch and real site playback, including click-to-play players. Cross-site automatic matching remains open.

All entries are unimplemented unless explicitly marked otherwise. Priority P0 blocks first VLC demo; P1 hardens it; P2 is later scope. Dependencies, rather than phase names alone, define execution order. Size S/M/L is relative, not a delivery date. One item is one bounded change unless split further.

| ID | Priority / phase / size | Deliverable and acceptance | Depends on | Requirements |
|---|---|---|---|---|
| B-001 | P0 / 1 / L | Design baseline, diagrams, executable contract/DDL and validation record. Prepared in this iteration; runtime gates remain open. | — | All design coverage |
| B-010 | P0 / 2 / S | DONE: Python/Node selected; locked dependencies, backend package and browser build verified; MSVC/SDK/WebView2 found. Project-local Rust 1.99.1 installed/pinned; MSVC link probe passes. See PHASE_2_PROGRESS.md. | B-001 | NFR-007,008 |
| B-011 | P0 / 2 / M | LOCAL SPIKE VERIFIED: frozen sidecar, native release build, bounded owned lifecycle and relocated PATH-isolated process smoke pass. Clean-VM and visual normal-window-close gates remain OPEN; see B011_SIDECAR_REPORT.md. | B-010 | FR-001, NFR-008,010 |
| B-012 | P0 / 2 / M | DONE locally: FastAPI health/scoped ready, protocol-v2 bound-port bootstrap, exact origin/Host, body/header/rate limits and sanitized errors. Denied requests never reach a test mutation handler; no DB exists yet. See B012_API_REPORT.md. | B-010 | FR-001,013, NFR-002 |
| B-013 | P0 / 2 / M | DONE locally: 12-table Alembic 0001, SQLAlchemy/UoW, OS lease/FK/WAL/FULL settings, real storage readiness, verified online backup/new-copy restore, rollback and process-crash recovery tests. See B013_STORAGE_REPORT.md. | B-010 | FR-014, NFR-004 |
| B-014 | P0 / 2 / S | DONE locally: strict immutable Pydantic v1 event DTO, bounded unambiguous JSON decoding, canonical bytes/SHA-256 and shared vectors; 170 contract tests. See B014_EVENT_CONTRACT_REPORT.md. No event route yet. | B-012 | FR-003, NFR-007 |
| B-015 | P0 / 2 / M | DONE locally: scoped atomic intake, provisional assets/playables, reducer and bounded queries; concurrent retry/conflict/rollback evidence. | B-013,014 | FR-003,004 |
| B-016 | P0 / 2 / M | DONE locally: explicit isolated simulation, 754000 ms saved/4000 ms active, idempotent repeat and process-exit/startup recovery evidence. | B-015 | FR-005,010 |
| B-017 | P0 / 2 / M | DONE locally: persisted session/progress dashboard, accessible controls and truthful states; real HTTP/browser restart rehearsal. Native visual gate separate. | B-012,016 | FR-008, NFR-006 |
| B-018 | P0 / 2 / M | Implemented locally: single-instance activation, restricted owned restart and lifecycle. Native process/build evidence in FOUNDATION_READINESS; visual/window-close/clean-VM gates OPEN. | B-011,012,017 | FR-001, NFR-002,008,010 |
| B-019 | P0 / 2 / S | Windows CI workflow defined; local checks recorded. Remote CI execution OPEN pending an authorized push/run. | B-013,018 | NFR-011 |
| B-020 | P0 / 3 / M | DONE locally: offline title/playable create/edit/list/search and revisioned confirmation with atomic old/new progress rebuild. No destructive delete API or external metadata. | B-015 | FR-002,007, UC-02 |
| B-030 | P0 / 4 / L | Local replay/hardening implemented: gap/permutation, terminal suffix, skew, seek/rate/null, recovery and completion-history tests. Large-history performance remains B-044. | B-016,020 | FR-004,010,011, NFR-004 |
| B-040 | P0 / 5 / S | USER BASIC READ VERIFIED: VLC 3.0.23/API 3 stopped/playing/paused summaries supplied, local URI/duration present during playback; pinned seconds-based source checked. Full live EOF/control/seek support matrix remains OPEN. | B-018,030 | FR-006,009 |
| B-041 | P0 / 5 / L | IMPLEMENTED locally: independent bounded read transport/Windows owner guard, normalizer/worker, scoped session-password Connections UI, progress/retry/disable diagnostics. See B041_VLC_ADAPTER_REPORT.md. User desktop collection/seek/disconnect validation OPEN; no automatic EOF completion. | B-040 | FR-006,007,012,017 |
| B-042 | P0 / 5 / M | USER VERIFIED on their installed setup (2026-12-07): the saved entry reopened in VLC at the saved position after restarting MediaMark. Isolated VLC tests also pass. The full video and lifecycle test matrix remains open. See B042_RESUME_REPORT.md / ADR-017. | B-041,042a | FR-009 |
| B-042a | P0 / 5 / M | USER CONFIRMED automatic tracking works (2026-10-29). Remembered setup, Windows vault, reconnection/file details implemented and isolated real-VLC tests pass. The user reconfirmed timeline tracking and position saving on 2026-12-07. See B042_AUTOMATIC_VLC_REPORT.md and ADR-014. | B-041a | FR-006,012,018 |
| B-041a | P0 / 5 / S | Filename display correction: observed basename labels provisional playables without changing events or overriding manual matches. User screenshot confirms live paused progress; rebuilt native label validation remains open. See B041_TITLE_FIX_REPORT.md. | B-041 | FR-007,008 |
| B-043 | P0 / 5 / M | Core VLC demo user-verified on the installed setup (2026-12-07). MediaMark tracks VLC, saves the last position, and reopens the saved entry at that position after restart. A separately observed offline run and broader navigation and match-review acceptance remain open. | B-020,041,042 | FR-008, UC-01–05 |
| B-043a | P0 / 5 / M | User-prioritized frontend: dark media shell, offline decorative art, real-data feature/cards, History/Saved progress navigation and coordinated Library/Connections. Local browser/unit/build validation; native visual confirmation remains open. See B043_FRONTEND_REPORT.md and ADR-015. This does not close full B-043 resume acceptance. | B-042a | FR-008,012, NFR-006 |
| B-044 | P1 / 5 / M | Performance, accessibility, bounded retries/logs, interrupted lifecycle tests on reference Windows machine. | B-043 | NFR-005,006,009 |
| B-045 | P0 / 5 / S | User-requested single installer: canonical MediaMark-Setup.exe, stable current-user app/shortcut, retained data identity, reproducible NSIS build and read-only payload/runtime proof. Implemented locally; wizard/upgrade/installed UI and clean-VM/signing gates OPEN. See B045_DISTRIBUTION_REPORT.md / ADR-016. | B-043a | NFR-008,011 |
| B-050 | P2 / 3+ / M | Optional metadata adapter/cache/attribution; provider failure tests; does not block first VLC demo. | B-020 | FR-016 |
| B-060 | P2 / 6 / L | Revalidate browser constraints; paired MV3 extension, real-tab/ad/navigation/multi-tab contracts. | B-043 | FR-015 |
| B-060a | Verified / 6 / S | Chrome Manifest V3 probe verified for play, pause, seek and a live same-tab video change through an ad boundary. See [YouTube plan](B060_YOUTUBE_PLAN.md). | B-043 core VLC demo | FR-015 |
| B-060b | Active / 6 / M | User confirmed installed tracking. Includes remembered Chrome permissions, revocation, thumbnail caching and timestamped resume. Fresh install and live resume acceptance remain open. See [YouTube plan](B060_YOUTUBE_PLAN.md). | B-060a | FR-015 |
| B-070 | P2 / 7 / L | Filename parsing/scoring benchmark and review UX; uncertain matches require confirmation. | B-020,050 | FR-007 |
| B-080 | P2 / 8 / L | Assess Spotify/Plex/Jellyfin/Android independently with scopes and permissions. | B-060 | Future blueprint |
| B-090 | P2 / 9 / L | Sync ADR, authenticated devices/outbox/conflicts and offline queue tests before server implementation. | B-080 | Future blueprint |
| B-100 | P2 / 10 / L | Authorized evidence/notes, retrieval spoiler boundaries and grounded recap regression suite. | Tracking stable | NFR-012 |
| B-110 | P2 / 11 / L | Discovery graph/analytics reconciliation, no fabricated metrics. | Tracking stable | Future blueprint |
| B-120 | P2 / 12 / L | Packaging hardening, privacy/export/delete/restore controls and release test gates. | Prior enabled features | FR-014, NFR-008,012 |

Next verify remembered approval after restarting installed MediaMark and Chrome, then resume an existing bookmark on YouTube. The clean Windows installation and offline rehearsal remain open. [YouTube plan](B060_YOUTUBE_PLAN.md)

The History follow-up in v0.4.11 adds source filters, expandable dates and local origin folders with numeric season groups. [ADR-035](../decisions/ADR-035-grouped-playback-history.md)

The local History playback follow-up in v0.4.12 adds in-app playback and exact-file bookmarks that follow the latest recorded session. [ADR-036](../decisions/ADR-036-play-local-history.md)

## User-requested local player extension

B-046 (P0 / user addition): local imports, Movie/TV review, in-app supported-codec player and shared exact-file VLC bookmark are implemented for v0.2.0 under ADR-018 / FR-019/020. See [evidence](B046_LOCAL_PLAYER_REPORT.md). Next: user native picker/playback/codec and installed upgrade acceptance, then B-044 hardening. Existing clean-VM/remote-CI gates stay open; Spotify remains deferred.

B-047 (P0 / user addition): explicit folder/subfolder import, reviewed filename cleanup and season/episode organization under FR-021/ADR-019. See [folder evidence](B047_FOLDER_IMPORT_REPORT.md). This implements the bounded local parsing portion of B-070; metadata/scoring benchmarks remain deferred. Existing native/codec/installed/clean-VM gates remain open.

B-048 (P0 / audio incident): explicit mute/volume and sound-test diagnostics plus nonzero unmuted PCM regression implemented in v0.2.2. **User's silent-file issue remains OPEN:** same file audible in VLC, codec unknown; native output/Windows mixer/codec cause unconfirmed. Obtain Test sound result and address the evidenced cause; do not mark universal audio support complete. See [audio evidence](B048_AUDIO_REPORT.md).

B-049 (P0 / actual audio defect): affected supplied MKV inspected; H.264/E-AC-3 silent browser decode reproduced, compatible AAC copy decoded successfully. Bounded offline preparation and one native volume UI implemented in v0.2.3; generated regression and package evidence in [codec report](B049_AUDIO_CODEC_REPORT.md). Supersedes B-048's unknown cause; user installed/speaker acceptance remains OPEN. Do not expand this to universal codecs/streaming or claim physical audio from browser PCM.

B-051 (P0 / user addition): v0.3.0 title-card Library with season details and expanded player under FR-024/025 / ADR-021. Implemented locally; see [library/player evidence](B051_LIBRARY_PLAYER_REPORT.md). Native caption/PiP/audio, installed upgrade and prior clean-VM/CI gates remain open. No Spotify work is included.

B-044a (P1 / bounded B-044 slice): v0.3.1 player cancellation/late startup/activation and bookmark restoration guards implemented under ADR-022. See [hardening evidence](B044_PLAYER_HARDENING_REPORT.md). This does not close B-044 performance/accessibility/logging, B-043 installed demonstration, clean-VM or remote-CI gates. Next user-dependent gate: updated installed app playback, sound/captions and same-file VLC bookmark handoff.

B-049a (P0 / reported preparation failure): v0.3.2 repairs Windows audio-cache ownership markers rejected on restart. Exact canonical/legacy marker handling and conversion-after-restart regression; see [cache restart evidence](B049_CACHE_RESTART_REPORT.md). Updated installed episode/audio acceptance remains open.

2026-11-11 user acceptance: the user confirms the updated audio/playback issue is working after v0.3.2. This closes the reported preparation/audio incident for that installed setup; it does not independently verify every codec, subtitle/PiP, full VLC handoff matrix or clean-machine installation. Next bounded work is B-044b performance measurement.

B-044b (P1 / bounded performance slice): v0.3.3 adds a temporary-root 100k-event probe, removes unused ORM event hydration and reuses only the exact selected same-transaction projection. Preserve replay/late-event/receipt/completion invariants. See [performance evidence](B044_PERFORMANCE_REPORT.md) / ADR-023 for normal/long-session measurements and remaining gates.

B-044c (P1 / next ready hardening design): long-session writes/history exceed NFR-005 (176/1554 ms p95 at 10k observations per session). Design replay-equivalent projection/diagnostic acceleration, with migration/backup/recovery review if persistent state is added. Preserve out-of-order/terminal/recovery/receipt/manual correction behavior; require passing long-profile and parity evidence before closing. Depends on B-044b; no external account required.

2026-11-19 B-044c design/parity gate: DONE as a bounded slice. ADR-024 selects a database-lifetime bounded cache and indexed neighbors, with commit-only publication, invalidation and full-replay fallback. Fifty new candidate cases pass; runtime remains v0.3.3. See [design evidence](B044_LONG_SESSION_DESIGN_REPORT.md).

B-044c runtime integration (P1 / original acceptance plan, now passed for warm local service targets): implement ADR-024 under the existing lease/UoW, validate rollback/commit failure/eviction/recovery/remap/concurrency and cached-versus-full API parity, then rerun actual normal/long/cold profiles. Warm runtime performance/correctness now pass; cold/native/soak gates remain OPEN. No persistent schema change is selected; do not claim application speed from pure-kernel timings.

## Runtime continuation - 2026-11-19

B-044c runtime integration is implemented locally in v0.3.4: indexed neighbor validation, pure append state, a Database-owned 128-entry LRU and commit/read-only publication guards. Schema, event contract and policy-v1 remain unchanged. Cold, late, recovered and invalidated histories retain full replay. The prior design-only status above is historical. See [runtime validation and measurements](B044_LONG_SESSION_RUNTIME_REPORT.md) for acceptance and remaining release gates.

B-044c warm runtime acceptance: DONE locally. 531 source tests pass; 100k/10k-per-session writes/history p95 16.194/5.695 ms, full replay API equality and integrity verified. Cold history 1453.066 ms remains outside target. B-044d (P1 / next ready): bounded sustained concurrent/restart/crash validation in isolated roots, with actual cadence, warm/cold separation and replay parity; investigate cold-history acceleration only with evidence. Broader B-044 and installed/native/clean-VM/remote-CI gates remain OPEN.

## 2026-11-26 B-044d bounded reliability acceptance

DONE for two 120-second concurrent service profiles at 100k events and three owned 10k-event crash fixtures. 542 backend source cases pass, including 11 new probe cases. All pages match cache-disabled replay; immutable evidence, expected bookmarks/counts and integrity/FKs pass. Write p95 25.462/25.139 ms; actual writes 4.917/4.920 Hz versus requested 5 Hz. Cold long history 1493.668 ms; one 245.123-ms normal-profile write and one startup lock retry per killed child are disclosed. See [evidence and limits](B044_SUSTAINED_RELIABILITY_REPORT.md). No runtime/schema/package change; v0.3.4 installer retained.

B-044e (P1 / next ready): keyboard/focus/contrast review of Home, grouped Library, player tools and Connections using synthetic data; preserve scoped shortcuts, cancellation and one native volume control. Record browser versus native acceptance separately. B-044d follow-up: isolated native restart acceptance for the post-kill cleanup window; the developer runner's retries do not prove application retry behavior. Exact-rate/hour-scale endurance, cold-history, native/installed/clean-VM and remote-CI gates remain OPEN. No Spotify setup is required.

## 2026-11-26 B-044e accessibility hardening

Implemented locally in v0.3.5 under ADR-025: page/show/player focus destinations, Library search intent without remounting catalog forms, native/editable/modified-key ownership, stronger enabled-control boundaries and narrow/long-title layout fixes. Focus intent is scoped to its current API connection so reconnection cannot replay a stale search request. See [scoped verification and release evidence](B044_ACCESSIBILITY_REPORT.md). Full NFR-006/native AT/complex-gradient contrast acceptance remains OPEN.

B-044e bounded browser/release gate: DONE locally. 73 frontend unit cases, ten browser scenarios and seven fresh final installer/frozen cases pass; strict TypeScript/Vite and locked NSIS build pass. Scoped text/boundary minima 5.124:1/3.893:1; skipped complex backgrounds and native/advanced form limits remain explicit. One canonical v0.3.5 installer is ready; the installed app was not replaced by automation.

B-044f (P1 / next ready): keyboard focus and status announcements through import review completion/cancellation, advanced catalog save/cancel, and connection setup/pause/forget success/failure. Use synthetic/isolated state, preserve secrets/consent/cancellation and avoid automated real user setup. Native restart/installed/AT/clean-machine, cold-history and remote-CI gates remain separate. No Spotify pairing is needed.

## 2026-11-26 user-reported local playback delay

B-052 (P0 / user incident) takes priority over B-044f. v0.3.6 uses authenticated six-second, on-demand H.264/AAC compatibility sections for supported MKVs instead of blocking on complete-file preparation. Keep direct files direct, original identity/full timeline and pause/save/close ownership; preserve the completed-MP4 fallback where MSE is unavailable. See [ADR-026](../decisions/ADR-026-on-demand-compatible-playback.md) and [startup/seek/audio/package evidence](B052_FAST_PLAYBACK_REPORT.md). Synthetic startup is about two seconds rather than a roughly 24-second whole-file conversion wait for the five-minute fixture. Exact user-file/installed native acceptance remains OPEN; no universal instant-play claim.

B-052 bounded implementation/package gate: DONE locally. Final v0.3.6 installer passes seven fresh packaged checks; 558 source backend, 78 frontend and eleven browser cases also pass. Next acceptance is the affected file in the installed app; B-044f remains the next unrelated development slice after incident acceptance.

## 2026-11-26 seek buffering correction

B-052a / ADR-027 follows the user's seek-buffering report before B-044f. v0.3.7 uses two-second on-demand sections, request-local cancellation, owned TS clock normalization and decoder preroll/tail trimming with independently decodable frames. Sustained audio/video, repeated seek and saved-position restore pass locally: 569 backend source, 78 frontend and eleven browser cases. Latest generated-media far seek is 1.936 seconds, buffered return 0.243 seconds, reopen 0.951 seconds; these are not universal native targets. See [complete evidence and final installer verification](B052A_SEEK_BUFFERING_REPORT.md). Exact user-file/native/installed acceptance and previous unrelated release gates remain open. No user data/settings/installed app was modified and no commit/push was performed.

B-052a bounded implementation/package gate: DONE locally. Stable v0.3.7 installer built; seven fresh final packaged cases pass (576 backend cases total), with TypeScript/Vite, locked NSIS and artifact validation passing. User-installed/native affected-file acceptance remains OPEN.

B-044f implementation (2026-11-27): import, catalog and connection form feedback and focus are implemented in v0.3.8 under [ADR-028](../decisions/ADR-028-form-feedback-and-focus.md). Native picker, AT and installed acceptance remain open.

B-044f local implementation and packaging checks passed. The next bounded release check is an isolated native restart through the post-kill window identified by B-044d. Affected-file playback acceptance remains open for B-052a.

B-044d native follow-up on v0.3.8: the isolated Rust supervisor and bundled backend restarted on the first attempt and retained the synthetic bookmark. The full relocated desktop test is ready to run once the existing MediaMark desktop is closed. See [progress and evidence](PHASE_2_PROGRESS.md).

B-044d native follow-up passed on the relocated v0.3.8 desktop. The first relaunch reached loopback health and retained the 12:34 bookmark. The later player layout request is tracked as a bounded presentation update in v0.3.9. See [progress and evidence](PHASE_2_PROGRESS.md).

B-052 native follow-up: [ADR-029](../decisions/ADR-029-native-player-prototype.md) records the Windows libVLC proof for the actual file and generated media. Tauri host integration, playback controls, output on the user's speakers and candidate runtime distribution still need separate acceptance.

B-052 native follow-up: [ADR-030](../decisions/ADR-030-native-player-in-main-window.md) integrates the HWND surface and native playback controls. The isolated Tauri run on the affected file verified visible pixels, fast-forward, 2? output and restoration. Runtime distribution and installed acceptance are open.

B-052 fullscreen dock follow-up shipped locally in v0.4.2. Isolated installed playback verified unchanged fullscreen surface dimensions across show and hide, keyboard access, Escape after pause and bookmark saving. Physical cursor, multi-monitor and native assistive technology acceptance remain open. See [progress and evidence](PHASE_2_PROGRESS.md).

B-052 dock edge correction shipped locally in v0.4.3. The installed Windows clipping check verified that all four curved corners retain the video underneath them. See [progress and evidence](PHASE_2_PROGRESS.md).

The v0.4.13 follow-up consolidates History and Home activity before pagination. A local file shares its bookmark between MediaMark and VLC, and a YouTube video shares its bookmark across extension reconnections. See [ADR-037](../decisions/ADR-037-one-history-item-per-media.md).

The v0.4.14 local player follow-up adds native SRT/VTT selection and a track selector under FR-025. See [ADR-038](../decisions/ADR-038-native-player-subtitles.md).

B-084 / FR-029 covers the startup welcome on Windows, offline guest entry, Google sign-in, existing email sign-in and device sign-out. Hosted end-to-end Google acceptance requires enabling the provider as documented in [ADR-043](../decisions/ADR-043-startup-account-choice.md).

B-085 / FR-030 adds the Windows Profile Taste Wall and local YouTube channel/category capture. [ADR-044](../decisions/ADR-044-profile-taste-wall.md)

Extension 0.3.18 follow-up for ADR-046 ? verify resume from installed History on live embedded players, including an initial reset and click-to-play.

Verify extension 0.3.19 on live Next and Previous navigation with a stale tab title. Existing incorrectly labeled bookmarks remain separate pending review.


Verify extension 0.3.21 on live players with the popup closed, including pause, seek, tab changes and recovery after browser shutdown.

Check extension 0.3.22 with real Chrome and Brave permission prompts, host changes, browser restart, disabling a site and revoking automatic player access.
