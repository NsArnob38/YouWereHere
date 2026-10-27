# Prioritized development backlog

All entries are unimplemented unless explicitly marked otherwise. Priority P0 blocks first VLC demo; P1 hardens it; P2 is later scope. Dependencies, rather than phase names alone, define execution order. Size S/M/L is relative, not a delivery date. One item is one bounded change unless split further.

| ID | Priority / phase / size | Deliverable and acceptance | Depends on | Requirements |
|---|---|---|---|---|
| B-001 | P0 / 1 / L | Design baseline, diagrams, executable contract/DDL and validation record. Prepared in this iteration; runtime gates remain open. | — | All design coverage |
| B-010 | P0 / 2 / S | DONE: Python/Node selected; locked dependencies, backend package and browser build verified; MSVC/SDK/WebView2 found. Project-local Rust 1.99.1 installed/pinned; MSVC link probe passes. See PHASE_2_PROGRESS.md. | B-001 | NFR-007,008 |
| B-011 | P0 / 2 / M | LOCAL SPIKE VERIFIED: frozen sidecar, native release build, bounded owned lifecycle and relocated PATH-isolated process smoke pass. Clean-VM and visual normal-window-close gates remain OPEN; see B011_SIDECAR_REPORT.md. | B-010 | FR-001, NFR-008,010 |
| B-012 | P0 / 2 / M | DONE locally: FastAPI health/scoped ready, protocol-v2 bound-port bootstrap, exact origin/Host, body/header/rate limits and sanitized errors. Denied requests never reach a test mutation handler; no DB exists yet. See B012_API_REPORT.md. | B-010 | FR-001,013, NFR-002 |
| B-013 | P0 / 2 / M | SQLite/UoW/Alembic 0001 and backup recovery; upgrade, FK, rollback and restore tests. | B-010 | FR-014, NFR-004 |
| B-014 | P0 / 2 / S | Pydantic event model mirrors shared schema; positive/negative fixtures and canonical hash tests. | B-012 | FR-003, NFR-007 |
| B-015 | P0 / 2 / M | Atomic idempotent intake, source provisioning and minimal reducer; retry/conflict/rollback fixtures. | B-013,014 | FR-003,004 |
| B-016 | P0 / 2 / M | Simulation and restart recovery: 754000 ms saved; paused time unchanged; 4000 ms active time for reference fixture. | B-015 | FR-005,010 |
| B-017 | P0 / 2 / M | React dashboard with persisted session/progress queries, truthful empty/loading/failure states, keyboard navigation. | B-012,016 | FR-008, NFR-006 |
| B-018 | P0 / 2 / M | Tauri lifecycle integrated, single instance, no orphan child, restricted IPC/CSP, Windows smoke. | B-011,012,017 | FR-001, NFR-002,008,010 |
| B-019 | P0 / 2 / S | CI with Python/API/migration, TypeScript/Vitest and Windows build jobs; document manual packaging evidence. | B-013,018 | NFR-011 |
| B-020 | P0 / 3 / M | Offline manual catalog/playable CRUD and search; confirm source identity with persistent revisions and affected progress rebuild. | B-015 | FR-002,007, UC-02 |
| B-030 | P0 / 4 / L | Event hardening: gaps, permutations, terminal suffix, clock skew, seek/rate, replay, recovery boundaries, rewatch history. | B-016,020 | FR-004,010,011, NFR-004 |
| B-040 | P0 / 5 / S | Probe real VLC read/control API; sanitized responses, chosen release support matrix, loopback configuration guide. | B-018,030 | FR-006,009 |
| B-041 | P0 / 5 / L | Independent VLC adapter, poll/backoff/diagnostics, file changes, seek/pause/disconnect, degraded modes. | B-040 | FR-006,007,012,017 |
| B-042 | P0 / 5 / M | User-requested open/resume with validated path, credential vault and observed seek verification; missing-file tests. | B-041 | FR-009 |
| B-043 | P0 / 5 / M | Functional navigation and match review; offline VLC -> dashboard -> restart -> resume demo with recorded evidence. | B-020,041,042 | FR-008, UC-01–05 |
| B-044 | P1 / 5 / M | Performance, accessibility, bounded retries/logs, interrupted lifecycle tests on reference Windows machine. | B-043 | NFR-005,006,009 |
| B-050 | P2 / 3+ / M | Optional metadata adapter/cache/attribution; provider failure tests; does not block first VLC demo. | B-020 | FR-016 |
| B-060 | P2 / 6 / L | Revalidate browser constraints; paired MV3 extension, real-tab/ad/navigation/multi-tab contracts. | B-043 | FR-015 |
| B-070 | P2 / 7 / L | Filename parsing/scoring benchmark and review UX; uncertain matches require confirmation. | B-020,050 | FR-007 |
| B-080 | P2 / 8 / L | Assess Spotify/Plex/Jellyfin/Android independently with scopes and permissions. | B-060 | Future blueprint |
| B-090 | P2 / 9 / L | Sync ADR, authenticated devices/outbox/conflicts and offline queue tests before server implementation. | B-080 | Future blueprint |
| B-100 | P2 / 10 / L | Authorized evidence/notes, retrieval spoiler boundaries and grounded recap regression suite. | Tracking stable | NFR-012 |
| B-110 | P2 / 11 / L | Discovery graph/analytics reconciliation, no fabricated metrics. | Tracking stable | Future blueprint |
| B-120 | P2 / 12 / L | Packaging hardening, privacy/export/delete/restore controls and release test gates. | Prior enabled features | FR-014, NFR-008,012 |

Phase 2 work queue: B-013 storage -> B-014 -> B-015 -> B-016 -> B-017 -> B-018 -> B-019. B-011's clean-machine/visual evidence remains open alongside this queue and blocks packaging completion claims. See [current progress](PHASE_2_PROGRESS.md); do not begin actual VLC until B-040.
