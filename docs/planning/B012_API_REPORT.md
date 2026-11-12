# B-012 authenticated local API evidence

Date: 2026-10-27. Status: **implemented and verified locally**. This completes the bounded API/security foundation item; Phase 2, storage, event tracking and release distribution are not complete.

Historical B-012/protocol-v2 record. [B-013](B013_STORAGE_REPORT.md) adds guarded storage and protocol v3; counts and `not_configured` examples below describe the B-012 snapshot.

## Result and principal files

- `backend/mediamark/api/app.py`: minimal public liveness, protected versioned API readiness, disabled docs/redirects and sanitized HTTP/validation errors.
- `backend/mediamark/api/security.py`: scoped runtime bearer authentication; exact Host/Origin/peer policy; narrow preflight; duplicate-header/framing, body/header/time/rate limits; no-store/correlation headers; error redaction.
- `backend/mediamark/core/service.py`: exclusive ephemeral IPv4 loopback socket, one Uvicorn thread, lifespan/listener readiness and bounded shutdown.
- `backend/mediamark/sidecar.py`: private protocol-v2 bootstrap, required Origin, real serving port, injected service boundary for source-only unit tests.
- Native supervisor/state/ACL/config: retain the credential in memory, validate protocol/port, expose `api_bootstrap` only to the trusted main window, and derive Origin after completed navigation with duplicate-start protection.
- `apps/desktop/src/api.ts`, updated status component and tests: validate loopback destination, send authenticated HTTP without cookies/redirects/storage, and show Ready only after API readiness JSON succeeds.
- Tests: `backend/tests/api/test_security.py`; extended protocol/frozen/native tests; extended Rust lifecycle tests; frontend API/status tests.
- Packaging: explicit Uvicorn hidden imports in the freeze script; current release and portable stage rebuilt. No dependency versions changed.
- Documents: [API boundary](../architecture/API_SECURITY.md), [protocol v2](../architecture/SIDECAR_PROTOCOL.md), [ADR-007](../decisions/ADR-007-authenticated-local-api.md), setup and backlog/progress updates.

## Current observable contract

`GET /health` returns only `{"status":"ok"}`. All other data paths require runtime authentication before routing. `GET /api/v1/ready` additionally requires `status:read` and returns API ready with storage explicitly `not_configured`. There are no catalog, session, progress or event-write routes. Health remains subject to local peer/Host/Origin and request limits.

The native shell generates the credential and nonce; private protocol v2 conveys one approved Origin to Python and returns an actual port after HTTP starts. V1 is rejected as incompatible; REST and playback events remain v1 independently. No port probing, fake readiness port, token in argv/environment/URL, persistent token store or public listener was introduced.

## Validation performed

Environment: existing Windows x64 / Python 3.14.2 / Rust 1.99.1 / Node 22.22.2, with unchanged locked dependencies. Tests below exercise synthetic data only.

| Check | Result / scope |
|---|---|
| Locked release `npm.cmd --prefix apps/desktop run desktop:build -- -- --locked` and portable staging | PASS: current FastAPI/Uvicorn dependency closure freezes; TypeScript/Vite/native release builds; relocated layout staged. No installer/signing claim. |
| Locked backend interpreter `python -m pytest backend/tests -q` | PASS after rebuilding the current release: **58 tests** (38 API/security, 15 isolated protocol, five live source/frozen/native integration). |
| Rust `cargo test ... --locked --features test-fixtures` | PASS: **eight integration tests**; includes real frozen API 401/200 through the advertised connection, legacy/invalid port rejection and owned-process cleanup. Empty harnesses not counted. |
| Frontend `npm test` | PASS: **11 tests** for IPC/readiness states, HTTP failure, destination rejection, request options and readiness schema. IPC/fetch are mocked. |
| Ruff check/format; rustfmt; Clippy with `-D warnings` | PASS on current source; initial formatting/lint findings were corrected. |
| Design artifact validator / uv lock check | PASS: **122 artifact checks**, including 77 local links; backend lock matches manifest. |
| Source inventory / whitespace / cleanup | PASS: 88 text sources checked; binary icon excluded; generated runtimes ignored; no test app/sidecar/fixture processes remained. |

The security tests cover missing/bad credentials, insufficient scope, null/foreign/other-build origins, Host rebinding/wrong ports/forwarded-host tricks, duplicate security headers, forbidden preflight, invalid lengths, declared and streamed over-limit bodies, slow body timeout, nonlocal peer, CL/TE ambiguity, bounded rate exhaustion/refill, startup-not-ready, docs/unknown routes/methods and sanitized errors. Denied requests never reach a test mutation handler. No database exists, so no database-write behavior is claimed.

Live source/frozen tests use real HTTP after the readiness frame, verify positive and negative authentication/origin/Host/size behavior, and prove EOF closes the listener. Frozen relocation runs outside the source directory, including a Unicode/spaces path. Native portable smoke removes Python from PATH, observes exactly one `127.0.0.1` listener owned by the sidecar, checks production-origin acceptance/development-origin denial and private-route 401, then kills the owner and verifies child cleanup. Rust independently verifies an authenticated 200 with the native-generated credential.

## Issues found and resolved

The first origin-aware native smoke failed because URL inspection during setup preceded completed webview navigation. Startup now derives the origin from the main page's finished-load event; the subsequent native test passes. A guard prevents duplicate launches on repeated events. Strict private protocol numeric validation remains in place, with version-2 float/legacy cases tested. A compiler mutability error and Clippy/format findings were fixed before final checks; no failing tests were removed.

## Remaining gates and next work

Clean Windows VM without Python, rendered native IPC/fetch/CORS behavior, normal window-close interaction, installer/signing and single-instance/retry UX remain open from B-011/018. Source/frozen/live network tests and observed native Origin policy are narrower evidence. No visual automation was attempted again in this item after the prior helper failure. Uvicorn parser/concurrency rejection may precede ASGI and use a minimal plain-text response; application-level errors use the documented JSON envelope.

Next bounded item is **B-013: SQLite, SQLAlchemy UnitOfWork, Alembic migration 0001 and verified backup/restore/recovery**. Add storage readiness only after the actual database/migration checks succeed. Event DTO/ingestion and simulated progress follow in B-014–016; VLC stays Phase 5. No unrelated future feature was added.
