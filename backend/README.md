# Backend boundary

Phase 2 creates `pyproject.toml`, the package, migrations, and test tree. Planned runtime layout:

```text
mediamark/
  api/                 # HTTP DTOs, auth, errors, versioned routers
  core/                # composition root, configuration, lifecycle
  domain/              # pure identities, event invariants, state rules, ports
  ingestion/           # validation, idempotency, transaction orchestration
  projection/          # deterministic session/progress reducers
  catalog/             # playable identities and manual confirmation
  db/                  # ORM mappings, connection setup, Alembic
  repositories/        # SQLAlchemy implementations of domain ports
  connectors/
    simulation/        # synthetic observations; Phase 2 only
    vlc/               # Phase 5 after API probe
tests/
  unit/
  contract/
  api/
  migrations/
  integration/
```

Create modules when implementing their first use case, not empty files for every roadmap entry. Tests inject transport, clock, ID generator, and repository/unit-of-work boundaries. The core does not import FastAPI, SQLAlchemy, or a connector.
