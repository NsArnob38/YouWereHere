# CONTINUUM

Local-first personal media tracking for Windows. The first working milestone is automatic VLC tracking, durable progress, a desktop dashboard, and user-initiated resume.

**Status: Phase 1 design artifacts prepared; application functionality is not implemented.** The [project blueprint](CONTINUUM_CODEX_PROJECT.md) is the primary specification. No dependencies, runtime services, or external integrations are installed by this scaffold.

Start here:

- [Software requirements and use cases](docs/requirements/SRS.md)
- [Architecture and module ownership](docs/architecture/OVERVIEW.md)
- [Database design](docs/architecture/DATABASE.md) and [executable reference DDL](docs/architecture/schema.sql)
- [Playback contract and state rules](packages/event-contracts/README.md)
- [Architecture decisions](docs/decisions/README.md)
- [Risk register and open decisions](docs/planning/RISKS.md)
- [Prioritized backlog](docs/planning/BACKLOG.md) and [Phase 2 implementation plan](docs/planning/PHASE_2.md)
- [Test strategy](docs/testing/TEST_PLAN.md) and [Phase 1 validation record](docs/planning/PHASE_1_REPORT.md)

## Repository

`apps/desktop/` will contain React, TypeScript, Vite, Tailwind, and Tauri 2. `backend/` will contain Python 3.12+, FastAPI, Pydantic, SQLAlchemy 2, and Alembic. `packages/event-contracts/` holds the language-neutral contract. `scripts/validate_phase1.py` validates design artifacts; it is not an application test suite.

Run design validation using a Python environment with `jsonschema` installed:

```powershell
python scripts/validate_phase1.py
```

Browser extension, Android, sync, AI, discovery, and metadata clients have no implementation directories yet. Read [AGENTS.md](AGENTS.md) before changing the project.
