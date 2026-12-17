# MediaMark — Codex Project Blueprint

> Status: Pre-implementation specification · Project: CSE327 Software Engineering + personal long-term application · Initial target: Windows desktop, local-first · Ultimate target: Windows + browser extension + Android + optional sync

> Active scope since 2026-12-15 is Windows desktop and its YouTube browser extension. The original Android and cross-device sync proposals below are historical. See [ADR-045](docs/decisions/ADR-045-windows-desktop-focus.md).

## 1. Product vision

MediaMark is a **local-first personal media operating system** that remembers what I watch and listen to across supported apps, identifies the media, preserves playback progress and history, and helps me rediscover shows, films, videos, and music. This is a **private personal-use application, not a commercial platform**.

The ultimate scope includes:
- Unified anime/movie/TV/YouTube/music library and activity timeline
- VLC/local media playback monitoring and resume
- YouTube browser extension for observed playback events
- Optional Spotify, Plex, Jellyfin and other provider adapters
- Automated media identification from filenames, URLs and catalog metadata
- Local progress, watches/rewatches, journal and searchable activity
- AniList, TMDB, MusicBrainz and optionally Wikidata metadata
- Spoiler-bounded continuity notes and grounded AI recaps
- Media relationship graph, discovery and personal statistics
- Android companion, offline queue and optional private cross-device synchronization
- Backups, imports/exports, privacy controls and reliability testing

**Do not build everything at once.** The first major vertical slice is: **open a supported local file in VLC → capture events → store session/progress → show it on a desktop dashboard → reopen/resume**, with manual title matching if automatic identification is not ready.

## 2. Target environment and stack

- Windows desktop development, VS Code + Codex
- Desktop shell: **Tauri 2** (React + TypeScript + Vite + Tailwind); evaluate platform prerequisites before scaffolding
- Local API: **Python 3.12+ FastAPI**, Pydantic, SQLAlchemy 2, Alembic
- Local persistence: **SQLite** (WAL mode where appropriate)
- IPC/updates: localhost authenticated HTTP; WebSockets only where actually beneficial
- Unit/API tests: pytest; frontend: Vitest/React Testing Library; E2E: Playwright (and desktop smoke tests where feasible)
- Browser extension: Manifest V3 + TypeScript
- Android later: Kotlin + Jetpack Compose + Room + WorkManager
- Optional sync later: FastAPI + PostgreSQL, authenticated device registration and cursor-based synchronization
- CI: GitHub Actions

Architecture must keep the frontend, domain rules, persistence, event processing, and integrations independently testable. Tauri must launch/manage the local Python service safely; investigate packaging this Python component for release instead of assuming Python is installed on the user's machine.

## 3. Engineering constraints

1. **Local-first**: core use cases work with no cloud, account, or AI service. External metadata may be stale/offline and must degrade gracefully.
2. **Private by default**: user media history never leaves the device without opt-in. Bind local server to loopback only; authenticate local event writers (including the extension); enforce origin checks, narrow CORS, least privilege and safe secret storage.
3. **Platform integrations are adapters**. No VLC/YouTube/Spotify-specific logic inside the core domain.
4. **Events are append-only, projections are derived**. Store raw normalized playback events and materialized session/progress state separately. Never assume higher timestamp = more complete, because rewatches and seeking exist.
5. **Version all APIs/events**, assign stable IDs (UUIDs) to events, sessions, devices and canonical media. Idempotent ingestion, replay capability and safe retries required.
6. **Uncertain media matching requires confirmation**. Never silently map to a low-confidence title; keep manual overrides persistent.
7. **AI is optional and evidence-bound**. Episode recaps require licensed/owned, episode-bounded notes or sources. Metadata APIs do not promise full episode synopses. No unrestricted AI plot guesses; cite evidence and mark uncertainty. Prevent spoiler leakage by filtering retrieval **before** the model sees content.
8. **No illicit streaming, DRM bypass, scraping protected content, or unauthorized downloads.** Follow API licenses, app policies, request limits and attribution rules. Avoid reproducing copyrighted episode scripts.
9. **No silent destructive migrations**. Add migration tests, backups and rollback/recovery strategy. Store secrets outside source control and never log them.
10. **Incremental work with tests**. Make small changes, run relevant tests, report exactly what passed/failed; do not mark unfinished work complete.
11. **CSE327 artifacts**: SRS, prioritized functional/nonfunctional requirements, use cases, diagrams (ERD, components, sequences, state machine), ADRs, test plan, sprint backlog and progress records.
12. **Do not add features merely because they are in ultimate scope**; build the current acceptance criteria first.

## 4. Bounded modules

| Module | Responsibility |
|---|---|
| `domain` | Media identities, sessions, event types, progress invariants |
| `ingestion` | Authenticated intake, schema validation, idempotency, event persistence |
| `projection` | Sessions, play duration, current progress, completed/rewatch status |
| `catalog` | Manual library, canonical media records, external identifiers |
| `matching` | Filename/URL parsing, candidate scoring, manual corrections |
| `connectors` | VLC, YouTube extension, Spotify, Plex, Jellyfin, others |
| `metadata` | Provider clients, caching, throttling, attribution |
| `continuity` | Episode-bounded notes, retrieval, grounded summaries, spoiler checks |
| `discovery` | Relationship graph and recommendations |
| `analytics` | Session metrics and personal time-series |
| `sync` | Later: device identities, outbox, change cursors, conflict policies |
| `ui` | Desktop views, settings, diagnostics, player links |

Favor a modular monolith over microservices for the first release. Use interfaces/protocols (e.g. `PlaybackConnector`, `MetadataProvider`) at boundaries, with explicit event-contract tests.

## 5. Suggested repository layout

```text
mediamark/
├── README.md
├── AGENTS.md
├── docs/
│   ├── requirements/SRS.md
│   ├── architecture/OVERVIEW.md
│   ├── architecture/diagrams/
│   ├── decisions/
│   ├── testing/TEST_PLAN.md
│   └── planning/BACKLOG.md
├── apps/
│   ├── desktop/                 # Tauri + React + TypeScript
│   ├── browser-extension/       # Later
│   └── android/                 # Later
├── backend/
│   ├── pyproject.toml
│   ├── mediamark/
│   │   ├── api/
│   │   ├── core/
│   │   ├── domain/
│   │   ├── db/
│   │   ├── repositories/
│   │   ├── services/
│   │   ├── connectors/vlc/
│   │   ├── matching/
│   │   ├── metadata/
│   │   └── analytics/
│   └── tests/
├── packages/event-contracts/    # Versioned schemas and sample fixtures
├── sync-server/                 # Deferred
└── .github/workflows/
```

Only create deferred directories when useful; avoid placeholder-heavy scaffolding.

## 6. Core data model (initial proposal)

- `media_items(id, kind, canonical_title, original_title, release_year, artwork_ref, created_at, updated_at)`
- `episodes(id, parent_media_id, season_number, episode_number, absolute_number, title, duration_ms)`
- `external_identifiers(id, media_id, provider, provider_item_id, scope, UNIQUE(provider, provider_item_id, scope))`
- `source_assets(id, provider, source_key, media_id NULL, file_path NULL, source_url NULL)`
- `devices(id, friendly_name, platform, last_seen_at)`
- `playback_sessions(id, device_id, source_asset_id, media_id NULL, started_at, ended_at NULL)`
- `playback_events(id, schema_version, session_id, device_id, source, type, occurred_at, received_at, position_ms NULL, duration_ms NULL, payload_json)`
- `media_progress(id, media_id, device_id NULL, position_ms, completed, last_session_id, updated_at)`
- `manual_matches(id, source_asset_id, media_id, confirmed_at)`
- `notes(id, media_id, episode_id NULL, position_ms NULL, body, created_at)`
- Later: `integrations`, `story_facts`, `media_relationships`, `sync_outbox`, `sync_cursors`, `device_keys`.

Model episode playback at episode granularity: progress should reference the **playable item** (episode, movie, YouTube video, or track), not just the parent series. Evolve the preliminary model if a shared `playable_items` design offers better integrity. Specify constraints, indexes, foreign keys and migration paths before coding.

### Example canonical event (illustrative)

```json
{
  "schema_version": 1,
  "event_id": "a9676e6a-bbbe-4d6c-bf56-dc1bdd767f3a",
  "session_id": "e0e67179-8eca-4cb1-a050-b92fa6a199ea",
  "device_id": "5b62be27-7635-497b-bc85-8147a8b008df",
  "source": "vlc",
  "source_item_key": "local-file-stable-id",
  "event_type": "pause",
  "occurred_at": "2026-10-27T10:15:00Z",
  "position_ms": 965000,
  "duration_ms": 1440000
}
```

Define a robust ordering/deduplication policy, startup reconciliation, and active-time computation that does **not** count paused or background time without evidence of playing.

## 7. API and integration rules

### VLC (first required connector)
- Use VLC's opt-in local HTTP interface; `GET /requests/status.json` can provide playback state and timing. Confirm supported VLC versions and API responses before implementation.
- User enables interface and sets password. Do not hardcode secrets or expose VLC to public interfaces.
- Poll responsibly; detect a changed file, play/pause, seeks, end, disconnect/reconnect.
- Derive progress from position; provide explicitly user-initiated VLC resume/open command when supported.
- Handle local files not found, malformed titles, no duration, multiple VLC instances and app restarts.

### YouTube (second required connector)
- Browser extension observing playback in YouTube tabs with user permission; playback events sent to localhost securely.
- YouTube Data API does **not** provide arbitrary private full history/current positions. The embedded IFrame Player API is not a substitute for observing normal site tabs.
- Handle multi-tab sessions, Shorts and navigation; avoid ad tracking/misclassification. Be conservative about unsupported page variants.

### Spotify (optional, later)
- OAuth and only currently available permitted endpoints/scopes; development access restrictions change. No dependence on Spotify for the core MVP.
- If unavailable, offer alternate manual import/ListenBrainz metadata paths.

### Metadata
- AniList for anime; TMDB for movies/TV; MusicBrainz for music. Cache responses, honor rate limits and display required attributions.
- No assumption that these providers supply full episode scripts, detailed spoiler-labeled recaps, or playable media.

### Android (later)
- Kotlin + Compose + Room + WorkManager; collect only user-permitted and OS-exposed media session data. Some third-party apps do not expose reliable title/progress info.
- Local queue + explicit device sync. Android must not rely on permanent background processes.

## 8. UI / UX priorities

Initial desktop navigation: **Home**, **Library**, **History**, **Continue Watching**, **Connections**, **Settings**. Later add **Discover**, **Continuity**, **Insights**, **Devices**.

Design: clean, dark, restrained, media-artwork-forward; accessible contrast; keyboard support; clear source badges. Data states must distinguish *detected*, *matched*, *confirmed*, *partially watched*, *completed* and *unavailable*.

Show a connector diagnostics panel (connected/disconnected, last heartbeat, last error) and a media match review queue. Never fabricate activity: empty states should be meaningful.

## 9. Phased implementation and gates

| Phase | Deliverable | Quality gate |
|---|---|---|
| 1 — Define | SRS, use cases, diagrams, ADRs, architecture, backlog | Reviewable, testable requirements |
| 2 — Foundation | FastAPI + SQLite + migrations + React/Tauri shell + CI | Clean startup, API and migration tests |
| 3 — Catalog | Local manual library, metadata clients, search | Offline CRUD and provider failure tests |
| 4 — Events | Versioned event API, append-only log, session/progress projections | Event replay/idempotency/seek tests |
| 5 — VLC | Track, persist, reopen/resume local files | Real VLC end-to-end demo |
| 6 — YouTube | MV3 extension, activity tracking, resume URLs | Real-tab and multi-tab tests |
| 7 — Matching | Candidate matching and manual corrections | Curated filename accuracy benchmark |
| 8 — More sources | Spotify where permitted; Plex/Jellyfin; Android | Permission/error/reconnect tests |
| 9 — Sync | Optional private server + offline queue | Conflict/retry/data safety tests |
| 10 — Continuity | Episode-bounded notes + grounded AI recaps | Spoiler leakage regression suite |
| 11 — Discovery | Media graph, personal insights, natural language search | Metric reconciliation/graph tests |
| 12 — Release | Hardening, packaging, backup, privacy review | Security/E2E/performance gates |

**Academic semester target:** Phases 1–7 if feasible. **First demo:** Phases 1–5. Ultimate scope is a long-term roadmap, **not** a single-sprint requirement.

## 10. Initial executable milestone (first coding slice)

After completing and reviewing Phase 1 specifications:
1. Scaffold minimal FastAPI service with `/health` and versioned `/api/v1` routes.
2. Configure SQLite, SQLAlchemy and Alembic; create first migration.
3. Define Pydantic event contract and fixtures.
4. Implement a **simulation connector** that emits known playback sequences.
5. Implement idempotent persistence and derived session/progress.
6. Build a basic dashboard listing incoming sessions and latest position.
7. Add tests for play → pause → resume → seek → stop, duplicate event and process restart.
8. Wire Tauri shell to safely start/shutdown local backend; do not assume shipping Python is solved without verifying packaging approach.
9. Only then start the real VLC adapter.

### Acceptance scenarios

- Given no internet, adding a manual media item and recording playback still works.
- Given two identical events with same `event_id`, only one persists.
- Given a pause followed by idle time, active watch time does not increase.
- Given playback stopped at 12:34, restart app and display saved progress.
- Given an ambiguous filename, request confirmation instead of selecting an unsafe match.
- Given loss of VLC or external metadata, the app stays usable and clearly displays degraded status.

## 11. Codex workflow / working agreement

For each task:
1. Read `MEDIAMARK_CODEX_PROJECT.md`, `AGENTS.md`, existing ADRs and relevant module docs.
2. Summarize the goal and propose a brief file-level plan.
3. Implement **one bounded work item** with minimal coherent changes.
4. Add/update tests and documentation.
5. Run applicable commands if available; explicitly disclose anything not run.
6. Report changed files, behavior, tests/results, assumptions and next task.
7. Do not refactor unrelated modules or bypass failures by deleting tests.
8. Do not introduce cloud dependencies, background collection or data exfiltration without an explicit request.
9. Never claim integration works without a real or mocked contract test; distinguish both.

### Suggested Phase 1 documentation tasks for Codex

- Create `docs/requirements/SRS.md` (functional/nonfunctional requirements with IDs and acceptance criteria)
- Create `docs/architecture/OVERVIEW.md` and Mermaid component/ERD/state/sequence diagrams
- Create `docs/decisions/ADR-001-local-first.md` and `ADR-002-playback-events.md`
- Create `docs/testing/TEST_PLAN.md` with test matrix
- Create `docs/planning/BACKLOG.md` prioritizing the first VLC vertical slice
- Create `AGENTS.md` with concise repository rules referencing this blueprint
- Explain unknowns and risks (VLC API, Tauri-Python packaging, browser extension messaging and API quota)

## 12. Definition of success

### First demonstrable release
A Windows user launches MediaMark, plays a video in VLC, sees a correctly recorded playback session and progress, closes/reopens MediaMark, and resumes from the saved position. Data remains local. Tests pass. External metadata is optional.

### Ultimate release
All enabled supported connectors report reliably; Windows and Android synchronize with conflict recovery; data is exportable and restorable; media relationships and insights are useful; continuity answers rely on evidence with spoiler boundaries; the system is usable offline for its core features.

---

**Project principle:** Build the tracking truth first; enrich it with metadata, intelligence and synchronization only after the event foundation is trustworthy.
