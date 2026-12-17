# Software Requirements Specification

Version 0.1 — 2026-10-27 — Phase 1 design baseline, pending implementation evidence.

## Purpose, actors, and scope

The active release targets Windows desktop and its YouTube browser extension. FR-026 through FR-028 document historical Android and sync work. FR-029 remains in scope for Windows. See [ADR-045](../decisions/ADR-045-windows-desktop-focus.md).

MediaMark is a private, single-user, Windows desktop media history and progress system. The local user enables collection, confirms identities, views activity, and requests resume. VLC is an external player, the simulation connector is a development actor, and optional metadata providers are untrusted external dependencies. No account or internet connection is needed for the first milestone.

The first milestone spans Phases 2–5: observe a local VLC file, persist sessions/progress, display a functional dashboard, restart safely, and reopen at a saved position. Phase 2 delivers a synthetic rehearsal of that path. Phase 3 adds offline catalog and confirmation first; provider enrichment may follow without blocking Phase 5. Phase 4 hardens events; Phase 5 proves VLC behavior. This resolves the overlapping phase table and first coding slice in blueprint sections 9–10; see ADR-004.

Definitions: a **media item** is a titled work or series; a **playable item** is an episode, movie, video, track, or provisional unknown unit; a **source asset** is one provider/device-specific representation; a **session** is one continuous observation epoch for one source asset; **active time** is observed evidence of playing, not proof of human attention. A rewatch is a new session after a prior completion; current progress can decrease. UI identity confidence, availability, and playback/completion status are separate dimensions.

Priority: Must blocks the stated phase gate; Should may be deferred with a recorded decision. All requirements are planned, not implemented.

## Functional requirements

| ID | Priority / gate | Requirement and measurable acceptance |
|---|---|---|
| FR-001 | Must / P2 | Launch one local backend and show readiness; repeated launch does not create competing writers. Startup failure shows a retryable diagnostic without a frozen window. |
| FR-002 | Must / P3 | Create, edit, list and search manual titles/playables offline; episode records have a parent series; changes survive restart. No external request occurs. |
| FR-003 | Must / P2 | Accept schema-v1 observations; identical event UUID/body retry returns duplicate success with one stored row; same ID/different body or same session sequence/different ID returns 409. |
| FR-004 | Must / P2, harden P4 | Persist raw events and session/progress projections in one transaction. A failed projection commits neither; replay with the same policy and mappings yields equivalent state. |
| FR-005 | Must / P2 | Simulation demonstrates snapshot/play, heartbeat, pause, resume, forward/backward seek, stop, and restart at 754000 ms. Paused idle adds zero active time. |
| FR-006 | Must / P5 | User enables VLC HTTP monitoring with stored credentials; probe version and endpoint; observe file changes, playing, pause, seeks, stop and disconnect. Diagnostics distinguish auth failure, unsupported response, and unavailable player. |
| FR-007 | Must / P5 | Preserve unmatched files as provisional playable identities. Unknown or ambiguous filenames never silently acquire a catalog identity. User confirmation persists across restart and reprojection. |
| FR-008 | Must / P2 basic, P5 full | Dashboard shows recently played items and saved positions with truthful loading and error states. History offers expandable dates, source filters, local folder and season groups, and one entry per exact local file or YouTube video. Rewatching updates that entry to its latest saved position, including backward movement. A local file can be played from History at its current bookmark in MediaMark or VLC. By P5, Home, Library, History, Continue Watching, Connections and Settings provide functional routes. |
| FR-009 | Must / P5 | User-requested resume validates the saved local path, opens through a bounded VLC command adapter, then seeks and verifies observed position within 2 seconds of requested offset when supported. Missing files and unsupported commands show actionable errors. |
| FR-010 | Must / P2, harden P4 | On backend crash/restart retain committed progress, mark open observations interrupted, and never credit downtime. Reconnect starts a new session with a current snapshot. |
| FR-011 | Must / P4 | Completion requires credible natural-end evidence; stop or seek-to-end alone cannot mark complete. Unknown duration remains incomplete absent reliable explicit end evidence. Rewatch preserves prior completed-session history. |
| FR-012 | Must / P5 | Diagnostics show connector enabled state, connection status, last successful poll and sanitized last error. Metadata or player failure leaves library/history usable. |
| FR-013 | Must / P2 | All data routes require a scoped runtime credential; malformed/oversized/unsupported-version events fail explicitly; denied requests create no rows. |
| FR-014 | Must / P2 recovery; P12 UI | Before a schema migration, make and verify a consistent backup; failure leaves the original usable. Restore is explicit and tested on a copied database; never downgrade destructively in place. |
| FR-015 | Must / P6 | Opt-in Chrome extension observes regular YouTube watch pages through a scoped local writer. MediaMark reconnects with existing Chrome permission, persists revocation, shows available thumbnails and opens saved videos at their bookmarked second. Live multi-tab, Shorts and broader ad coverage remain acceptance gates. See ADR-032 through ADR-034. |
| FR-016 | Should / P3 or later | Optional provider metadata is cached with provenance, rate limits and attribution; disabled/offline providers do not block manual catalog or tracking. |
| FR-017 | Must / P5 | Collection can be disabled; no polling while disabled. App exit ends collection in milestone scope; closing to a tray/background collector requires a separate explicit feature decision. |
| FR-018 | Must / P5, user request | Disclosed one-time VLC setup remembers consent and credential, detects normal launches while MediaMark runs, reconnects after player/app restart and shows filename/directory/progress. Pause survives restart; Forget removes MediaMark's vault entry. Private metadata stays outside immutable events; see ADR-014. |

## Nonfunctional requirements

| ID | Gate | Requirement and acceptance |
|---|---|---|
| NFR-001 | P2–5 | Core flow passes with network unavailable except loopback; no account, metadata API or AI dependency. |
| NFR-002 | P2 | API binds `127.0.0.1` only, rejects unexpected Host/Origin, uses explicit dev/production origin allowlists, no wildcard CORS. Authenticate reads as well as writes; no secrets in URLs/logs. Negative security tests required. |
| NFR-003 | P2 | Pure domain imports no framework/ORM/connector; protocols enforce dependency inversion. Unit tests run without network/player/GUI. Each connector has its own contract suite. |
| NFR-004 | P2–4 | SQLite FK enforcement on every connection; serialized writes and bounded busy retry; atomic ingestion and deterministic replay. Kill/restart and rollback tests preserve committed state. |
| NFR-005 | P5 target | On a documented Windows reference machine: warm event transaction p95 <=100 ms at 5 events/s, 100k stored events; dashboard query p95 <=250 ms; VLC changes visible <=5 s with default 1 s polling. Record environment and samples; warm service targets pass locally under B-044c; VLC visibility/native/soak acceptance remains unverified. |
| NFR-006 | P5 | Keyboard access to navigation, confirmation and resume; visible focus, labeled controls, dark-theme normal text contrast >=4.5:1. Test without artwork and with long titles. |
| NFR-007 | P2 | UUIDs and versioned schemas/API; UTC timestamps, integer millisecond positions, monotonic session observation clock. Unknown versions fail explicitly; migration and compatibility tests precede changes. |
| NFR-008 | P2 spike, P12 release | Package proof launches a Python sidecar on clean Windows without installed Python, confines its lifetime to the shell, and preserves data outside installation directory. Until tested, shipping support is unproven. |
| NFR-009 | P2–5 | Redacted structured diagnostics omit paths, titles, event bodies and credentials by default. Rotation <=10 MiB total default logs; no telemetry. Capture queue bounded; do not acknowledge undurable events. |
| NFR-010 | P2–5 | API errors include stable code and correlation ID; disconnect/backoff never blocks the UI. Startup readiness timeout 15 s; after graceful shutdown timeout 5 s kill only the owned child. Validate and adjust with evidence. |
| NFR-011 | P2 onward | pytest, API/migration checks, TypeScript checks, Vitest/RTL and Windows build checks in CI; real VLC/desktop smoke evidence separate from browser Playwright. No claimed feature completion without applicable evidence. |
| NFR-012 | Future gates | No protected-content scraping/DRM bypass. External APIs require license/scope review. Sync/export/history disclosure is opt-in. AI retrieval must enforce episode boundaries before generation and cite authorized evidence. |

## Current implementation traceability

B-042 implements the local FR-009 path in v0.1.1: explicitly selected saved session, regular local-file/key validation, authenticated control scope, pinned VLC open/pause/seconds-seek/observed <=2000-ms verification/resume, optional standard-profile cold launch under existing opt-in, cancellation and independent player lifetime. Missing files fail safely; uncertain controls do not claim success. Qualified epoch boundaries exclude control time from FR-004/010 active-time evidence. Real isolated generated-WAV proof is separate from user native/compressed-video acceptance. See [ADR-017](../decisions/ADR-017-verified-vlc-resume.md) and [resume evidence](../planning/B042_RESUME_REPORT.md).

B-045 advances NFR-008/011 with one stable user-facing NSIS setup, current-user MediaMark installation identity, no data-root change and reproducible locked packaging. Read-only extraction/runtime proof is narrower than actual install/repair/uninstall or clean-machine success. See [ADR-016](../decisions/ADR-016-single-windows-installer.md) and [distribution evidence](../planning/B045_DISTRIBUTION_REPORT.md).

B-043a advances FR-008/012 and NFR-006 with the user-requested media-focused shell, five functional read/catalog/connection destinations, real-data session feature/cards, explicit loaded-page summaries, truthful offsets/unknown durations and keyboard/responsive presentation. It introduces no remote artwork, fabricated history or resume command. The user confirms basic automatic tracking works (FR-018); remaining live matrix/native and full resume gates stay separate. See [ADR-015](../decisions/ADR-015-desktop-visual-foundation.md) and [frontend evidence](../planning/B043_FRONTEND_REPORT.md).

User-requested FR-018 (Must / P5): after a disclosed one-time setup, remember VLC opt-in and credential securely, detect normal VLC playback while MediaMark is open, reconnect after player/application restarts, and show observed filename, directory and saved progress. Pause must survive restart; Forget removes MediaMark's credential. No secret enters application files, event bodies or status. File details stay in local source metadata and never override manual identity. No collection while MediaMark is closed. See [ADR-014](../decisions/ADR-014-remembered-vlc-tracking.md) and [B-042a evidence](../planning/B042_AUTOMATIC_VLC_REPORT.md). This supersedes the session-only B-041 implementation boundary, and advances FR-006/012 without claiming FR-009 resume or other-player support.

The title correction for FR-007/008 stores observed filenames as provisional local display labels while preserving manual decisions and immutable event evidence. The user's screenshot confirms native Ready and saved paused VLC progress; the rebuilt title display still needs the user's check. Regression evidence is in the [title-fix report](../planning/B041_TITLE_FIX_REPORT.md).

B-041 (2026-10-29) adds the local implementation portion of FR-006/012/017: explicit VLC observation, native loopback ownership guard, scoped connection controls, memory-only password, bounded reads/retry and stop/disable semantics. The user supplied basic stopped/playing/paused probe evidence; automated provider fixtures and real HTTP with a fake player prove separate boundaries. Actual desktop collection/seek/EOF remains a live gate. FR-009 resume and saved credentials remain B-042. See [VLC implementation evidence](../planning/B041_VLC_ADAPTER_REPORT.md).

The 2026-10-28 continuation verifies FR-003/004 intake idempotency/atomicity, FR-005/010 synthetic persistence/recovery, FR-002/007 offline manual catalog/confirmation and the basic FR-008 dashboard through source/real-file/browser evidence. NFR-003/004/007 boundaries and replay are tested. FR-013 scopes and redaction extend to new routes. NFR-011 has a workflow definition, with remote execution still open. Native distribution/visual gates, performance, real VLC/resume and full Phase 5 navigation remain open. See [foundation evidence](../planning/FOUNDATION_READINESS.md) and [current pipeline](../architecture/PLAYBACK_PIPELINE.md); simulation does not prove FR-006/009 live behavior.

The tables above state target requirements. The historical [B-014 evidence](../planning/B014_EVENT_CONTRACT_REPORT.md) covers single-event validation/canonical identity only; the continuation above supersedes its then-open intake/projection work. Pydantic stays at transport/application boundaries, preserving NFR-003's pure domain. No full live-player requirement completion is implied by DTO or synthetic tests. Detailed evidence is recorded in [Phase 2 progress](../planning/PHASE_2_PROGRESS.md).

## Use cases

| ID | Preconditions / main flow | Alternate flow / postcondition |
|---|---|---|
| UC-01 Track local playback | User opts in, VLC HTTP available. Poll -> normalize -> commit -> display position. | Unknown title retains provisional identity; outage marks disconnected without invented watch time. Committed events survive restart. |
| UC-02 Confirm identity | Detected provisional item exists. User creates/selects playable -> confirms mapping -> rebuilds affected progress. | Ambiguous result stays in review queue. A correction replaces current mapping without rewriting raw playback events. |
| UC-03 Continue watching | Saved position exists. User chooses Resume -> validate path -> command VLC -> verify snapshot. | Missing path, password failure or unsupported seek produces error; saved progress is retained. |
| UC-04 Recover | App interrupted after a committed event. Launch -> migrations/recovery -> saved dashboard -> new connector snapshot. | Failed upgrade restores by explicit recovery from verified backup; no interval is credited during downtime. |
| UC-05 Review privately | App running offline. Navigate library/history/connections and disable collection. | Empty/error states remain usable; disabling ends observation without completion. |

## Assumptions and exclusions

One local Windows user/device and one configured VLC endpoint are supported first. Multiple simultaneous VLC instances must be detected/reported as unsupported or explicitly configured in a later item; never silently merge them. Playback in a minimized player counts when fresh evidence shows playing; time spent paused, disconnected, or unobserved does not. Tracking while MediaMark is closed is outside the first milestone.

No AI, sync server, Android, Spotify OAuth, automatic catalog matching, discovery, notes, or broad media scanning in Phase 2. Ultimate scope remains in the blueprint and backlog; it is not acceptance for the first demo. Completion confidence, local identity limitations and packaging risks are recorded in [RISKS](../planning/RISKS.md). [TEST_PLAN](../testing/TEST_PLAN.md) maps requirements to verification.

## User-requested local player extension (2026-10-30)

- **FR-019 (Must):** explicitly select up to 50 regular local media files, review titles and movie/episode classification, assign a reviewed series/season/episode order, and persist references atomically without copying/scanning files. Reimport must preserve manual/confirmed labels. List imported files with truthful saved offsets and missing-file errors.
- **FR-020 (Must):** play supported local files in MediaMark, restore saved offsets, observe actual pause/seek/play and persist through the existing event intake. The same exact file/device shares playable progress with VLC; latest activation owns the bookmark. Save before explicit handoff; no inferred completion or concurrent mirroring. Unsupported codecs must offer VLC without resetting the bookmark.

Traceability: B-046, ADR-018, `test_local_media.py`, publisher unit tests, generated-media browser playback and isolated real-VLC handoff tests. Native WebView2/codec/installed acceptance remains open. See [local player evidence](../planning/B046_LOCAL_PLAYER_REPORT.md).

## FR-021: Folder imports and filename organization (Must, user addition)

Explicitly select a local folder and discover supported media in subfolders, with reported limits/skips. Propose cleaned display labels and show/season/episode from explicit filename markers; preserve episode gaps and allow review/correction before importing. Sort stored library pages by show and numeric season/episode. Preserve originals, manual choices, event identity and shared VLC bookmarks. Ambiguous names require review; no external matching or continuous scan is enabled. Bulk requests remain bounded and disclose partial successes. Traceability: B-047/ADR-019, filename parser/batch tests, local-media contract/pagination tests, Rust traversal tests and real-API browser folder review.

## FR-022: Audio controls and truthful diagnosis

Expose accessible synchronized mute/volume controls, restore zero-volume audio through explicit Unmute, and offer a short local sound test that never changes playback history/position. Verify actual nonzero decoded synthetic PCM; do not infer audible/native/codec success from muted playback or timing alone. User-reported file-specific silence remains open until reproduced/resolved. Traceability: B-048, ADR-018 audio incident, PlayerAudio tests and unmuted-tone browser regression.

## FR-023: Compatible in-app Dolby/DTS audio (Must, user defect)

For selected H.264 MKV with detected E-AC-3/AC-3/DTS audio, prepare a private local stereo-AAC MP4 with copied video through installed VLC, show preparation/failure honestly and use only completed source/duration-validated output. Keep original files, source identity, immutable evidence and shared VLC bookmarks unchanged. Restrict job/cache/space/time and stop owned work at shutdown. No duplicate volume slider. Verify actual decoded nonzero audio from generated codec fixtures and keep installed/hardware acceptance separate. Traceability: B-049/ADR-020; metadata/lifecycle tests, real-VLC conversion and real-API browser PCM/progress regression.

## FR-024: Title shelves and season details (Must, user addition)

Show one title card per imported canonical series or standalone playable, searchable and filterable before bounded pagination. Opening a show exposes available seasons and numerically ordered episodes with their own saved offsets. Group the stored collection by identity, preserve episode gaps and manual decisions, and keep advanced catalog/matching accessible. Decorative offline covers must not claim real posters or fetched identities. Traceability: B-051/ADR-021, grouped repository/API tests, LibraryBrowser tests and real-API shelf/season evidence and repository pagination checks.

## FR-025: Expanded local player (Must, user addition)

Add clamped ten-second seeks, playback speed, actual time remaining, focused-player shortcuts and supported-only picture-in-picture. Allow explicit bounded local UTF-8 SRT/VTT captions for the current session, with hide/show/remove. Previous/Next must resolve stored numeric episode order, pause/save/drain/close before switching, and retain the current player on failure. Keep native volume, shared VLC progress and original compatibility-copy identity; no autoplay or inferred completion. Traceability: B-051/ADR-021, PlayerTools/LocalPlayer tests and real-API browser playback/save-before-switch regression. Native caption/PiP/speaker acceptance remains separate.

B-044a hardens FR-020/025 and NFR-004/010/011: cancelling local startup must settle and close any returned session before handoff; unmounted activation cannot append evidence; Retry saving cannot bypass metadata restoration; offsets at/beyond duration never become an implicit zero bookmark. See [ADR-022](../decisions/ADR-022-player-lifetime-and-restore-guards.md) and [hardening evidence](../planning/B044_PLAYER_HARDENING_REPORT.md).

FR-023 restart acceptance: compatible audio preparation must work after a second app/cache lifetime, including the exact legacy Windows CRLF ownership marker. Unknown markers must fail safely without deleting existing files; bookmarks and source remain unchanged. Traceability: B-049a, ADR-020 addendum, cache restart contracts, generated real-VLC repeated conversion and legacy-marker installer-payload proof.

NFR-005 measurement refinement (B-044b / ADR-023): use an explicit temporary-root developer probe with 100k canonical synthetic events, 5 warmups/30 nearest-rank samples, 50-row pages and separately paced 5-Hz writes. Report actual cadence, normal and long-session distribution, reference environment and failures. This is service-level sequential evidence, not native HTTP/concurrent/soak acceptance. Same-transaction projection reuse must preserve exact selected-session receipt, completion history, late-event and replay results.

NFR-004/005/011 continuation (2026-11-19, B-044c design/parity): proposed long-session acceleration must preserve every SessionProjection field and exact receipts/terminal/recovery behavior, publish cached state only after commit, and replay cold/stale/out-of-order histories. The pure append candidate passes differential tests; runtime/transaction/cache and NFR-005 performance acceptance remain open. See [ADR-024](../decisions/ADR-024-long-session-acceleration.md), [implementation contract](../architecture/SESSION_ACCELERATION.md) and [evidence](../planning/B044_LONG_SESSION_DESIGN_REPORT.md).

## Runtime continuation - 2026-11-19

B-044c runtime integration is implemented locally in v0.3.4: indexed neighbor validation, pure append state, a Database-owned 128-entry LRU and commit/read-only publication guards. Schema, event contract and policy-v1 remain unchanged. Cold, late, recovered and invalidated histories retain full replay. The prior design-only status above is historical. See [runtime validation and measurements](../planning/B044_LONG_SESSION_RUNTIME_REPORT.md) for acceptance and remaining release gates.

NFR-004/005/011 validation continuation (B-044d, 2026-11-26): measure bounded concurrent service workloads with actual worker cadence and separate cold/warm results. Real process termination must preserve committed event/projection atomicity, reject recovered old-epoch writes, deduplicate uncertain committed acknowledgements, retain bookmarks/receipts and agree with cache-disabled full replay. Startup cleanup retries must be disclosed rather than counted as immediate native restart success. No product or policy requirement is relaxed. See [method and evidence](../planning/B044_SUSTAINED_RELIABILITY_REPORT.md).

NFR-006/011 continuation (B-044e / ADR-025, v0.3.5): explicit page/show/player navigation needs a logical focus destination, while background refresh and stale search intent must not steal focus. Custom player keys must preserve native video, form/editable and modified-key behavior. Validate scoped enabled text/control contrast, visible focus and long-title reflow at 320px/200% CSS zoom using synthetic browser fixtures. Native assistive technology, complex artwork/gradient contrast and advanced form completion remain separate acceptance gates. See [accessibility evidence](../planning/B044_ACCESSIBILITY_REPORT.md).

FR-020/023 and NFR-001/004/005/011 latency continuation (B-052 / ADR-026): explicit in-app playback of supported H.264 MKV with E-AC-3/AC-3/DTS may use short on-demand H.264/AAC renditions instead of waiting for a complete file. Retain the original full timeline/source identity, verified bookmark restore, immutable observations, one volume control and save-before-handoff. Protect every manifest/fragment/cancel request with existing loopback/auth/scope rules; validate bounded owned output before publication and settle cancellation. Originals remain unchanged; rendition quality/stereo and MSE/full-fallback limits must be disclosed. No universal instant-play target is inferred from synthetic timing. See [measured evidence](../planning/B052_FAST_PLAYBACK_REPORT.md).

FR-020/023 and NFR-004/005/011 seek continuation (B-052a / ADR-027): bound uncached-seek work to two-second compatibility sections, settle abandoned requests without closing playback, and preserve a continuous source timeline across independent converter clocks. Test decoder preroll/tail trimming, wraparound, active/queued/late cancellation, sustained video/audio across boundaries, repeated seeks and actual saved-position restoration. Keep converter-only, browser and native performance distinct. See [seek evidence](../planning/B052A_SEEK_BUFFERING_REPORT.md).

NFR-006 continuation (B-044f / ADR-028): import review, catalog writes and VLC connection actions expose acknowledged outcomes and defined keyboard focus destinations. Preserve a review after an empty picker result and remaining entries after partial import. A later focus choice takes precedence over asynchronous results. See [ADR-028](../decisions/ADR-028-form-feedback-and-focus.md).

NFR-006 and FR-020 player layout follow-up: keep playback timing, seek, speed, subtitle and picture-in-picture controls together. Show available adjacent episode titles and reflow player controls at narrow widths. See [ADR-021](../decisions/ADR-021-grouped-library-and-player-tools.md).

FR-020/023 native continuation: when a compatible x64 libVLC runtime is available, allow the main Windows player to open an imported original, render inside its own surface, and publish observed progress with the existing playback contract. Provide a compatibility path and validate save/restore across native lifetimes. See [ADR-030](../decisions/ADR-030-native-player-in-main-window.md).

FR-025 native-player subtitle follow-up (v0.4.14). The playback dock opens a local SRT or VTT file for the active player and offers track selection and Subtitles off. See [ADR-038](../decisions/ADR-038-native-player-subtitles.md).

## FR-029 Optional MediaMark account

Windows shows the welcome screen at startup. Users can continue offline as guests, sign in through Google in their system browser, or sign in to an existing email account. A verified session opens the same local workspace. Users can return to the welcome screen to verify a saved sign-in or sign out on that device. Device secure storage protects saved refresh tokens. See [ADR-043](../decisions/ADR-043-startup-account-choice.md).

## FR-030 Profile Taste Wall

Windows Profile summarizes recently watched shows, YouTube channels and video types from distinct device-local history items. Channel and category labels appear when the enabled extension observes them. The wall displays activity without playback or media links. See [ADR-044](../decisions/ADR-044-profile-taste-wall.md).

The YouTube categories tab groups the entire YouTube history saved locally in MediaMark. Topic bars show one main topic per distinct video and groups expand to show saved titles. A locally estimated topic is labeled as estimated. Videos with insufficient evidence appear as Uncategorized. Documentary and conspiracy or mystery breakdowns show subjects independently of the main-topic counts and identify fact-checks when metadata supports that label.

## FR-031 Cross-site anime episode tracking

On supported sites, the user can enable the browser extension to save anime playback locally. The user can confirm that source pages represent the same episode and keep one current bookmark across them. The bookmark survives restarts and remains available if a source goes offline. On a second source, the user can see the previous timestamp and explicitly request a seek when supported. A later confirmed position, including a rewind, updates the same bookmark. Ambiguous source pages stay separate until confirmed. [ADR-046](../decisions/ADR-046-cross-site-anime-bookmarks.md)

History and Saved progress show a locally cached cover when an approved anime site supplies a usable same-origin image. A failed or unavailable image leaves the bookmark usable.

Anime websites History presents one expandable show block with its poster, nested seasons, and individual episode bookmarks. The view groups episodes across the loaded history pages and keeps absolute episode numbers when a season is unavailable.

History and Saved progress offer same-site resume in Brave or the default browser when a saved or hash-verified episode page is available. The approved extension seeks a supported player to the saved position after playback starts.
Only the trusted local main window may invoke the episode launcher. Distinguish browser startup failures from invalid bookmarks and desktop command errors.

On approved HTTPS episode sites, the extension should discover embedded HTML5 players across unfamiliar hosts and remember separately approved player chains for alternate servers. Require explicit episode evidence and refuse ambiguous frame selection. Keep player URLs and stream addresses out of the bookmark.

Episode resume must tolerate a stripped launch fragment and an early player reset without replacing the bookmark with startup samples.

When an approved site switches episodes in the same tab, a single explicit episode marker in its URL path takes priority over a stale heading or tab number. Reject late checkpoints for a previous episode path.


On approved sites, automatically checkpoint during playback, on pause, seek and end with the popup closed. Show only the current path?s save status and distinguish browser storage from desktop confirmation.

Users may grant HTTPS access once per browser profile to discover new embedded players on explicitly enabled episode sites. Require no additional player approvals in this mode. Keep site-level opt-in, automatic access revocation and the narrower per-player mode.
