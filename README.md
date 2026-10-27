# MediaMark

Local-first personal media tracking for Windows. The first working milestone is automatic VLC tracking, durable progress, a desktop dashboard, and user-initiated resume.

**Status: Phase 2 in progress.** Tauri supervises a frozen FastAPI service with authenticated loopback readiness and a React status screen. Database persistence and playback tracking are not implemented; clean-machine packaging remains unverified. The [project blueprint](MEDIAMARK_CODEX_PROJECT.md) is the primary specification.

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

## Repository

`apps/desktop/` contains React/TypeScript/Vite/Tailwind, the Windows Tauri shell and the typed readiness client. `backend/` contains the secure FastAPI transport and owned service lifetime; SQLAlchemy/Alembic are installed for the next storage work. `packages/event-contracts/` holds the playback contract. `scripts/validate_phase1.py` validates design artifacts; it is not an application test suite.

After following development setup, preview the scaffold or run design validation:

```powershell
npm.cmd --prefix apps/desktop run dev
.\backend\.venv\Scripts\python.exe scripts/validate_phase1.py
```

Browser extension, Android, sync, AI, discovery, and metadata clients have no implementation directories yet. Read [AGENTS.md](AGENTS.md) before changing the project.
