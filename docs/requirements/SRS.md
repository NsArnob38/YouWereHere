# Software Requirements Specification

Version 0.1 — 2026-10-27 — Phase 1 design baseline, pending implementation evidence.

## Purpose, actors, and scope

CONTINUUM is a private, single-user, Windows desktop media history and progress system. The local user enables collection, confirms identities, views activity, and requests resume. VLC is an external player, the simulation connector is a development actor, and optional metadata providers are untrusted external dependencies. No account or internet connection is needed for the first milestone.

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
| FR-008 | Must / P2 basic, P5 full | Dashboard shows real persisted sessions and saved position; empty/error/loading states are truthful. By P5, Home, Library, History, Continue Watching, Connections and Settings provide functional routes. |
| FR-009 | Must / P5 | User-requested resume validates the saved local path, opens through a bounded VLC command adapter, then seeks and verifies observed position within 2 seconds of requested offset when supported. Missing files and unsupported commands show actionable errors. |
| FR-010 | Must / P2, harden P4 | On backend crash/restart retain committed progress, mark open observations interrupted, and never credit downtime. Reconnect starts a new session with a current snapshot. |
| FR-011 | Must / P4 | Completion requires credible natural-end evidence; stop or seek-to-end alone cannot mark complete. Unknown duration remains incomplete absent reliable explicit end evidence. Rewatch preserves prior completed-session history. |
| FR-012 | Must / P5 | Diagnostics show connector enabled state, connection status, last successful poll and sanitized last error. Metadata or player failure leaves library/history usable. |
| FR-013 | Must / P2 | All data routes require a scoped runtime credential; malformed/oversized/unsupported-version events fail explicitly; denied requests create no rows. |
| FR-014 | Must / P2 recovery; P12 UI | Before a schema migration, make and verify a consistent backup; failure leaves the original usable. Restore is explicit and tested on a copied database; never downgrade destructively in place. |
| FR-015 | Must / P6 | Opt-in YouTube extension observes permitted normal-tab playback with independent sessions and secure paired ingestion; test navigation, multi-tab, Shorts and ad exclusion before declaring support. |
| FR-016 | Should / P3 or later | Optional provider metadata is cached with provenance, rate limits and attribution; disabled/offline providers do not block manual catalog or tracking. |
| FR-017 | Must / P5 | Collection can be disabled; no polling while disabled. App exit ends collection in milestone scope; closing to a tray/background collector requires a separate explicit feature decision. |

## Nonfunctional requirements

| ID | Gate | Requirement and acceptance |
|---|---|---|
| NFR-001 | P2–5 | Core flow passes with network unavailable except loopback; no account, metadata API or AI dependency. |
| NFR-002 | P2 | API binds `127.0.0.1` only, rejects unexpected Host/Origin, uses explicit dev/production origin allowlists, no wildcard CORS. Authenticate reads as well as writes; no secrets in URLs/logs. Negative security tests required. |
| NFR-003 | P2 | Pure domain imports no framework/ORM/connector; protocols enforce dependency inversion. Unit tests run without network/player/GUI. Each connector has its own contract suite. |
| NFR-004 | P2–4 | SQLite FK enforcement on every connection; serialized writes and bounded busy retry; atomic ingestion and deterministic replay. Kill/restart and rollback tests preserve committed state. |
| NFR-005 | P5 target | On a documented Windows reference machine: warm event transaction p95 <=100 ms at 5 events/s, 100k stored events; dashboard query p95 <=250 ms; VLC changes visible <=5 s with default 1 s polling. Record environment and samples; targets remain unverified. |
| NFR-006 | P5 | Keyboard access to navigation, confirmation and resume; visible focus, labeled controls, dark-theme normal text contrast >=4.5:1. Test without artwork and with long titles. |
| NFR-007 | P2 | UUIDs and versioned schemas/API; UTC timestamps, integer millisecond positions, monotonic session observation clock. Unknown versions fail explicitly; migration and compatibility tests precede changes. |
| NFR-008 | P2 spike, P12 release | Package proof launches a Python sidecar on clean Windows without installed Python, confines its lifetime to the shell, and preserves data outside installation directory. Until tested, shipping support is unproven. |
| NFR-009 | P2–5 | Redacted structured diagnostics omit paths, titles, event bodies and credentials by default. Rotation <=10 MiB total default logs; no telemetry. Capture queue bounded; do not acknowledge undurable events. |
| NFR-010 | P2–5 | API errors include stable code and correlation ID; disconnect/backoff never blocks the UI. Startup readiness timeout 15 s; after graceful shutdown timeout 5 s kill only the owned child. Validate and adjust with evidence. |
| NFR-011 | P2 onward | pytest, API/migration checks, TypeScript checks, Vitest/RTL and Windows build checks in CI; real VLC/desktop smoke evidence separate from browser Playwright. No claimed feature completion without applicable evidence. |
| NFR-012 | Future gates | No protected-content scraping/DRM bypass. External APIs require license/scope review. Sync/export/history disclosure is opt-in. AI retrieval must enforce episode boundaries before generation and cite authorized evidence. |

## Use cases

| ID | Preconditions / main flow | Alternate flow / postcondition |
|---|---|---|
| UC-01 Track local playback | User opts in, VLC HTTP available. Poll -> normalize -> commit -> display position. | Unknown title retains provisional identity; outage marks disconnected without invented watch time. Committed events survive restart. |
| UC-02 Confirm identity | Detected provisional item exists. User creates/selects playable -> confirms mapping -> rebuilds affected progress. | Ambiguous result stays in review queue. A correction replaces current mapping without rewriting raw playback events. |
| UC-03 Continue watching | Saved position exists. User chooses Resume -> validate path -> command VLC -> verify snapshot. | Missing path, password failure or unsupported seek produces error; saved progress is retained. |
| UC-04 Recover | App interrupted after a committed event. Launch -> migrations/recovery -> saved dashboard -> new connector snapshot. | Failed upgrade restores by explicit recovery from verified backup; no interval is credited during downtime. |
| UC-05 Review privately | App running offline. Navigate library/history/connections and disable collection. | Empty/error states remain usable; disabling ends observation without completion. |

## Assumptions and exclusions

One local Windows user/device and one configured VLC endpoint are supported first. Multiple simultaneous VLC instances must be detected/reported as unsupported or explicitly configured in a later item; never silently merge them. Playback in a minimized player counts when fresh evidence shows playing; time spent paused, disconnected, or unobserved does not. Tracking while CONTINUUM is closed is outside the first milestone.

No AI, sync server, Android, Spotify OAuth, automatic catalog matching, discovery, notes, or broad media scanning in Phase 2. Ultimate scope remains in the blueprint and backlog; it is not acceptance for the first demo. Completion confidence, local identity limitations and packaging risks are recorded in [RISKS](../planning/RISKS.md). [TEST_PLAN](../testing/TEST_PLAN.md) maps requirements to verification.
