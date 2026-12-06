# MediaMark

## Academic project

- Group name: **MediaMark (individual project)**
- Member: **Nazmus Sadat Arnob**
- Student ID: **2321082**
- Course: **CSE327, Section 5**
- Faculty: **IqN**

Local-first personal media tracking for Windows. The first working milestone is automatic VLC tracking, durable progress, a desktop dashboard, and user-initiated resume.

**Status:** automatic VLC tracking is user-confirmed; remembered credentials, media-focused frontend and verified open/resume are implemented locally in **v0.3.9**. Use `dist/MediaMark-Setup.exe`, then **MediaMark** from Start; saved library/VLC opt-in keep the same data root. See [installation](docs/development/INSTALLATION.md) and [resume evidence](docs/planning/B042_RESUME_REPORT.md). User-installed/native resume, full video/clean-machine and remote CI acceptance remain open. The [project blueprint](MEDIAMARK_CODEX_PROJECT.md) is the primary specification.

Local movies/shows and folders can now be imported in Library with reviewed filename/season/episode suggestions and played in MediaMark, with exact-file progress shared with VLC. In-app codec support depends on WebView2; native/codec acceptance remains open. See [local player evidence](docs/planning/B046_LOCAL_PLAYER_REPORT.md).

Start here:

- [Software requirements and use cases](docs/requirements/SRS.md)
- [Architecture and module ownership](docs/architecture/OVERVIEW.md)
- [Database design](docs/architecture/DATABASE.md) and [executable reference DDL](docs/architecture/schema.sql)
- [Playback contract and state rules](packages/event-contracts/README.md)
- [Architecture decisions](docs/decisions/README.md)
- [Risk register and open decisions](docs/planning/RISKS.md)
- [Prioritized backlog](docs/planning/BACKLOG.md) and [Phase 2 implementation plan](docs/planning/PHASE_2.md)
- [Test strategy](docs/testing/TEST_PLAN.md) and [Phase 1 validation record](docs/planning/PHASE_1_REPORT.md)
- [Development setup](docs/development/SETUP.md) and [Phase 2 progress](docs/planning/PHASE_2_PROGRESS.md)
- [Sidecar protocol](docs/architecture/SIDECAR_PROTOCOL.md) and [B-011 evidence](docs/planning/B011_SIDECAR_REPORT.md)
- [API security boundary](docs/architecture/API_SECURITY.md) and [B-012 evidence](docs/planning/B012_API_REPORT.md)
- [Storage/recovery contract](docs/architecture/STORAGE.md) and [B-013 evidence](docs/planning/B013_STORAGE_REPORT.md)
- [Event validation and hashing evidence](docs/planning/B014_EVENT_CONTRACT_REPORT.md)
- [Current foundation evidence](docs/planning/FOUNDATION_READINESS.md), [playback pipeline](docs/architecture/PLAYBACK_PIPELINE.md) and [first VLC connection](docs/development/VLC_CONNECTION.md)
- [VLC adapter implementation and proof limits](docs/planning/B041_VLC_ADAPTER_REPORT.md)

## Repository

`apps/desktop/` contains React/TypeScript/Vite/Tailwind, Tauri, dashboard and Library. `backend/` contains secure HTTP, owned service lifetime, SQLAlchemy/Alembic storage, transactional playback/catalog/replay and recovery tests. `packages/event-contracts/` holds the playback schema and canonical hash vectors. Real VLC probing is next. `scripts/validate_phase1.py` checks design artifacts, not application behavior.

After following development setup, preview the scaffold or run design validation:

```powershell
npm.cmd --prefix apps/desktop run dev
.\backend\.venv\Scripts\python.exe scripts/validate_phase1.py
```

Browser extension, Android, sync, AI, discovery, and metadata clients have no implementation directories yet. Read [AGENTS.md](AGENTS.md) before changing the project.

## Library and player (v0.3.0)

Library now opens with one card per imported show/movie. Open a show to choose a season and episode; advanced source matching remains under Manage catalog and source matches. Player tools add ten-second skips, speed, time remaining, scoped shortcuts, Previous/Next episode, supported picture-in-picture and local SRT/VTT captions. Artwork is decorative and offline. See [release evidence](docs/planning/B051_LIBRARY_PLAYER_REPORT.md) and [installation](docs/development/INSTALLATION.md).

v0.3.1 hardens interrupted player startup/activation and saved-position restore. See [hardening evidence](docs/planning/B044_PLAYER_HARDENING_REPORT.md). Native installed sound/playback and upgrade acceptance remain open.

v0.3.2 fixes Windows audio preparation failing after restart; see [cache restart evidence](docs/planning/B049_CACHE_RESTART_REPORT.md).

v0.3.3 reduces playback projection/read overhead and adds an isolated performance probe; see [measurements and limits](docs/planning/B044_PERFORMANCE_REPORT.md).

The v0.3.4 long-session runtime adds a bounded transactional cache and indexed event checks. See [runtime evidence and cold-read limits](docs/planning/B044_LONG_SESSION_RUNTIME_REPORT.md).

Developer-only concurrent/crash validation uses automatically isolated synthetic roots:

```powershell
.\backend\.venv\Scripts\python.exe scripts/reliability_playback.py --events 100000 --session-events 200 10000 --seconds 120 --crash-events 10000
```

See [B-044d method and results](docs/planning/B044_SUSTAINED_RELIABILITY_REPORT.md). This tool does not connect to VLC/Spotify or change the installed app.

v0.3.5 adds explicit keyboard focus destinations, native video key ownership and stronger control boundaries. See [scoped accessibility checks and remaining gates](docs/planning/B044_ACCESSIBILITY_REPORT.md).

v0.3.6 starts compatible H.264 MKV playback using short on-demand H.264/AAC sections, avoiding a full-file conversion wait where MSE is available. See [startup measurements and limits](docs/planning/B052_FAST_PLAYBACK_REPORT.md).

v0.3.7 reduces uncached-seek work to two-second compatibility sections, aligns their clocks and cancels abandoned conversions. See [seek buffering measurements and limits](docs/planning/B052A_SEEK_BUFFERING_REPORT.md).

v0.3.8 improves keyboard focus and feedback for import review, catalog changes and VLC connection actions. See [form behavior and limits](docs/decisions/ADR-028-form-feedback-and-focus.md).

v0.3.9 updates the in-app player with a larger video stage, grouped controls, a prominent save-and-close action and adjacent episode titles.
