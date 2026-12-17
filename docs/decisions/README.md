# Architecture decision log

These decisions establish the Phase 1 design baseline; implementation evidence is still required. Amend with a superseding ADR when behavior changes.

| ADR | Decision |
|---|---|
| [001](ADR-001-local-first.md) | Local-first modular monolith and process boundaries |
| [002](ADR-002-playback-events.md) | Immutable observations and deterministic projections |
| [003](ADR-003-playable-identities.md) | Shared playable identity and provisional tracking |
| [004](ADR-004-incremental-delivery.md) | Reconcile phases with simulation-first milestone |
| [005](ADR-005-development-dependencies.md) | Explicit interpreter and reproducible dependency locks |
| [006](ADR-006-sidecar-lifecycle-spike.md) | Frozen Python sidecar and Windows-owned lifecycle |
| [007](ADR-007-authenticated-local-api.md) | Authenticated loopback API and protocol-v2 readiness |
| [008](ADR-008-sqlite-storage-recovery.md) | Guarded SQLite migration, transactions and recovery |
| [009](ADR-009-event-validation-canonicalization.md) | Strict v1 event boundary and canonical hash bytes |
| [010](ADR-010-transactional-playback-foundation.md) | Transactional playback, synthetic rehearsal and desktop reads |
| [011](ADR-011-manual-catalog-and-vlc-probe-gate.md) | Offline confirmation, deterministic replay and live VLC probe gate |
| [012](ADR-012-opt-in-vlc-observation.md) | Explicit VLC observation, private session credentials and conservative progress |
| [013](ADR-013-observed-playable-labels.md) | Observed filenames as private provisional display labels |
| [014](ADR-014-remembered-vlc-tracking.md) | Explicit remembered VLC setup, Windows vault and private file details |
| [015](ADR-015-desktop-visual-foundation.md) | Offline media-focused shell, real-data cards and functional navigation |
| [016](ADR-016-single-windows-installer.md) | One canonical NSIS setup and stable current-user application |
| [017](ADR-017-verified-vlc-resume.md) | Scoped saved-session resume, verified seek and independent player lifetime |

| [018](ADR-018-local-import-and-playback.md) | Explicit local imports, restricted in-app playback and shared VLC bookmarks |

| [019](ADR-019-reviewed-folder-imports.md) | Explicit bounded folder imports and reviewed filename/episode suggestions |

| [020](ADR-020-local-audio-compatibility.md) | Actual E-AC-3 defect, bounded offline AAC compatibility copy and single volume UI |
| [021](ADR-021-grouped-library-and-player-tools.md) | Canonical title shelves, season details, saved episode switching and local player tools |
| [022](ADR-022-player-lifetime-and-restore-guards.md) | Cancelled startup/activation ownership and confirmed bookmark restoration |
| [023](ADR-023-playback-performance-measurement.md) | Isolated performance probe, direct event columns and exact-session projection reuse |
| [024](ADR-024-long-session-acceleration.md) | Long-session cache/transaction design, runtime parity and bounded concurrency/crash validation; cold/native gates separate |
| [025](ADR-025-keyboard-focus-and-accessibility.md) | Explicit navigation/player focus, native key ownership and scoped contrast/reflow evidence |
| [026](ADR-026-on-demand-compatible-playback.md) | Fast local H.264/AAC sections with authenticated on-demand seek and original bookmark identity |
| [027](ADR-027-short-sections-and-abandoned-seeks.md) | Two-second compatibility sections and request-scoped cancellation for abandoned seeks |
| [028](ADR-028-form-feedback-and-focus.md) | Focus and announced results for imports, catalog edits and VLC commands |
| [029](ADR-029-native-player-prototype.md) | Native libVLC playback and isolated bookmark proof |
| [030](ADR-030-native-player-in-main-window.md) | Main-window libVLC surface, controls and verified bookmarks |
| [031](ADR-031-youtube-session-pairing.md) | Opt-in YouTube session pairing and write-only Chrome credentials |
| [032](ADR-032-remembered-youtube-and-resume.md) | Remembered Chrome approval, native discovery and timestamped YouTube resume |
| [033](ADR-033-bundled-chrome-connection.md) | Automatic setup for the installed extension and a consent-aware Chrome popup |
| [034](ADR-034-youtube-thumbnails.md) | Authenticated, locally cached thumbnails for saved YouTube videos |
| [035](ADR-035-grouped-playback-history.md) | Playback history grouped by source, date, local folder and season |
| [036](ADR-036-play-local-history.md) | Exact-file bookmarks and playback from local History |
| [037](ADR-037-one-history-item-per-media.md) | One History entry and current bookmark per exact file or YouTube video |
| [038](ADR-038-native-player-subtitles.md) | Local subtitle files and track selection in the native player |
| [042](ADR-042-optional-app-account.md) | Optional Supabase sign-in on Windows |
| [043](ADR-043-startup-account-choice.md) | Startup welcome, offline guest entry and Google sign-in |
| [044](ADR-044-profile-taste-wall.md) | Read-only Taste Wall and optional YouTube watch-page labels |
| [045](ADR-045-windows-desktop-focus.md) | Windows desktop and the companion YouTube extension are the active scope |
| [046](ADR-046-cross-site-anime-bookmarks.md) | Proposed Chrome tracking and one local bookmark per confirmed anime episode |
