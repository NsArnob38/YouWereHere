# Backend boundary

`pyproject.toml`, `uv.lock` and the minimal `mediamark` package are present. Python 3.14.2 is the verified development interpreter; the package declares a Python 3.12+ floor. Other minors have not been executed. Follow [development setup](../docs/development/SETUP.md) for a locked install and package build.

`mediamark/sidecar.py` accepts private protocol-v2 bootstrap over stdin, starts the authenticated loopback API, emits the real serving port, and closes it on shutdown/owner EOF. `api/app.py` owns health/readiness routes and sanitized errors; `api/security.py` guards Host/Origin/auth/scope/limits before routing; `core/service.py` owns the socket and Uvicorn thread. No database, migration or media behavior exists yet. See [API security](../docs/architecture/API_SECURITY.md) and [B-012 evidence](../docs/planning/B012_API_REPORT.md).

The service is started through native private bootstrap, not an unauthenticated `uvicorn` command or token in environment/argv. `GET /health` is minimal liveness; `GET /api/v1/ready` requires a runtime credential and reports storage as not configured. Test source-only guards with `python -m pytest backend/tests/api backend/tests/unit`; the full suite also requires the staged frozen/native release. The planned full runtime layout is:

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

Create modules when implementing their first use case, not empty files for every roadmap entry. Tests inject transport, clock, service factory and future repository/unit-of-work boundaries. Domain rules must import no FastAPI/ORM/connector types; `core` is the composition boundary and may construct framework adapters.

In-process API tests use locked httpx `AsyncClient`/`ASGITransport` and explicit lifespan contexts. The selected Starlette release deprecates its old httpx-backed synchronous `TestClient`. Live source/frozen tests separately exercise actual HTTP, including EOF listener cleanup.
