# Backend boundary

`pyproject.toml`, `uv.lock` and the minimal `mediamark` package are present. Python 3.14.2 is the verified development interpreter; the package declares a Python 3.12+ floor. Other minors have not been executed. Follow [development setup](../docs/development/SETUP.md) for a locked install and package build.

`mediamark/sidecar.py` accepts private protocol-v3 bootstrap, validates/migrates SQLite under an OS lease, recovers open playback sessions, then starts authenticated HTTP and reports the actual port. `db` owns schema/settings/migration/backup; `repositories` implements thread-owned device, playback and catalog adapters. Domain records and the reducer remain framework-free. See [storage](../docs/architecture/STORAGE.md), [API security](../docs/architecture/API_SECURITY.md) and historical [B-013 evidence](../docs/planning/B013_STORAGE_REPORT.md).

`ingestion/events.py` provides `PlaybackEventV1` and bounded `parse_event_json`; `ingestion/canonical.py` provides canonical bytes/hash. These feed a transactional intake service, framework-free domain records and pure projection reducer. Validate in-process dictionaries with `PlaybackEventV1.model_validate`; serialize using `wire_dict()` to retain required nulls and omit absent end evidence. The shared schema/vectors and ADR-009 govern wire compatibility. [Current pipeline](../docs/architecture/PLAYBACK_PIPELINE.md) documents intake/query/catalog routes, scopes, replay and recovery. Simulation and the read-only VLC probe are explicit source developer commands; no real player connector is enabled.

B-041 adds the `connectors/vlc` adapter and explicitly enabled worker; normal startup keeps it disabled. The Connections API takes a password only in the authenticated body, keeps it in memory and clears stored enable flags after restart. Stable connector/device identity comes from stored bindings; each pending event retries unchanged. HTTP transport is now a pinned runtime dependency. No schema migration, credential-vault persistence, player control or stop-to-completion inference is added. See [B-041 evidence](../docs/planning/B041_VLC_ADAPTER_REPORT.md).

The service starts through native private bootstrap, not an unauthenticated `uvicorn` command or token in environment/argv. `GET /health` is minimal; protected readiness requires actual healthy storage. Source-only checks are `python -m pytest backend/tests/api backend/tests/unit backend/tests/migrations backend/tests/contracts`; the full suite also needs the current staged native release. Alembic has no standalone URL: initialization uses the guarded Database runner and never `create_all`. The full planned layout below includes still-deferred modules:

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
  contracts/
  api/
  migrations/
  integration/
```

Create modules when implementing their first use case, not empty files for every roadmap entry. Tests inject transport, clock, service factory and future repository/unit-of-work boundaries. Domain rules must import no FastAPI/ORM/connector types; `core` is the composition boundary and may construct framework adapters.

In-process API tests use locked httpx `AsyncClient`/`ASGITransport` and explicit lifespan contexts. The selected Starlette release deprecates its old httpx-backed synchronous `TestClient`. Live source/frozen tests separately exercise actual HTTP, including EOF listener cleanup.
