# Phase 2 progress

Date: 2026-10-27. B-010 and local B-012 API/security are complete; B-011 clean-VM/visual evidence remains open. Phase 2's storage/media/release exit gates remain open.

## B-010 delivered

- Python package metadata, minimal `mediamark` package, explicit development interpreter, pinned runtime/dev/packaging dependencies and uv lock.
- React/TypeScript/Vite/Tailwind scaffold, strict type checking, Tauri JavaScript dependencies, npm lock and future Vitest/RTL configuration.
- Truthful foundation page: no player connection, collection or fabricated activity.
- Project-local Rust 1.99.1/MSVC toolchain, pinned config and per-session environment helper; no global PATH change.
- Updated setup instructions, ADR-005 and backlog status. See [development setup](../development/SETUP.md) for exact commands.

## Prerequisite result

Python 3.14.2, Node 22.22.2/npm 10.9.7, MSVC 14.50.35717, Windows SDK 10.0.26100.0 and WebView2 155.0.4283.62 are present. Default Python remains 3.11.9. Rust was initially missing; Rust/Cargo 1.99.1 and rustup 1.29.2 are now installed under ignored project-local runtime storage. Tauri CLI reports all environment prerequisites present. A Rust MSVC compile/link/execute probe passes.

Status: B-010 is complete. Phase 2 itself and all application runtime gates remain open.

## Validation evidence

| Command / check | Result |
|---|---|
| uv `sync --locked --all-groups` | PASS: locked environment created, 51 installed packages including the project; uv lock resolves 52 packages across supported markers. |
| uv `pip check` | PASS: installed packages compatible on Python 3.14.2 x64. |
| uv `lock --check` | PASS: manifest and lock agree. |
| uv `build` | PASS: source distribution and wheel built. These contain the minimal package only, not a service executable. |
| Disposable ASGI/Pydantic + SQLAlchemy probe | PASS: typed JSON round trip, invalid integer rejected, SQLite JSON function available. No production API behavior tested. Initial synchronous TestClient probe emitted a deprecation warning; asynchronous transport is the selected replacement. |
| Ruff on `backend/mediamark` | PASS: minimal package passes configured checks. |
| `npm ci` | PASS: 122 packages installed from lock; audit reported zero vulnerabilities at execution time. |
| `npm run build` | PASS: strict TypeScript check and production Vite build. |
| `npm exec vitest -- --version` | PASS: Vitest 5.0.5 runs under Node 22.22.2. No application tests exist/run yet. |
| Phase 1 artifact validator | PASS: 87 artifact checks, including schema fixtures, 12-table DDL and 42 document links, revalidated under Python 3.14.2 / SQLite 3.50.4. Increased count is document links, not new application tests. |
| `npm run tauri -- info` | PASS after enabling local Rust: WebView2/MSVC/Rust/Cargo/rustup detected. Initial missing-Rust diagnostics are resolved. |
| Rust MSVC compile/link/execute probe | PASS: pinned Rust 1.99.1 compiles a disposable program for x86_64-pc-windows-msvc; generated executable runs. No Tauri application code tested. |
| Source whitespace and Git exclusions | PASS: 53 source files checked; local environments, Rust binaries and build output are ignored. |

At B-010 completion, no application tests or native packaging had run; that historical state is superseded below. By the end of B-011 there was no HTTP service. B-012 adds that service and its tests. Migration, simulated playback, clean-VM, CI and live VLC gates remain open; no collection was introduced.

## B-011 local spike

Added the frozen Python lifecycle process, strict private stdio bootstrap/shutdown protocol, Rust supervisor and kill-on-close Job Object, explicit native command ACL, Tauri configuration/Cargo lock, Windows icon, sidecar build/portable staging scripts and sanitized UI status. See [protocol](../architecture/SIDECAR_PROTOCOL.md), [ADR-006](../decisions/ADR-006-sidecar-lifecycle-spike.md) and [full evidence](B011_SIDECAR_REPORT.md).

Local results: release Tauri build passes; 16 Python tests, six Rust lifecycle tests and five frontend tests pass. Ruff, rustfmt and Clippy pass. Artifact validation passes 100 checks/55 local links; 77 text source files pass whitespace validation, with generated binaries/environments excluded from Git. A staged native executable in a path containing spaces starts its packaged child with system Python absent from PATH; abrupt parent termination removes that child. The Python bundle separately runs from a Unicode path. Rust tests verify graceful child shutdown, bounded timeout/forced cleanup and preservation of unrelated processes.

Unverified: clean Windows VM without Python; rendered native UI/real IPC display and normal window-close interaction. The computer-use helper failed to connect to its native pipe, so no screenshot or visual assertion is claimed. No NSIS installer or signed distribution was tested. These remain explicit B-011 packaging evidence gates, while API development can proceed per the Phase 2 plan.

## B-012 API/security

Implemented authenticated FastAPI liveness/readiness on an exclusive ephemeral loopback socket, scoped runtime credential, exact process Origin/Host/client checks, narrow preflight and bounded body/header/time/rate policies. Errors omit private request/exception contents. Protocol v2 acknowledges the real serving port; v1 is rejected. Rust derives the main-page Origin after navigation and exposes connection credentials only through restricted memory-only IPC. The frontend shows Ready only after authenticated HTTP, with storage explicitly not configured.

Evidence: [B-012 report](B012_API_REPORT.md), [API security](../architecture/API_SECURITY.md), [ADR-007](../decisions/ADR-007-authenticated-local-api.md). Current suites: 58 Python tests, eight Rust tests and 11 frontend tests, all passing. Current release build/portable stage pass. Source/frozen live HTTP and native loopback/origin/cleanup smoke pass. Ruff check/format, rustfmt, Clippy with warnings denied, 122 artifact checks/77 local links, backend lock consistency and whitespace across 88 text sources pass. Generated runtimes remain ignored and no test app/sidecar/fixture processes remain.

No database, migration or event-write API exists yet. Native visual IPC/CORS, normal window-close and clean-VM distribution remain open; HTTP tests do not substitute for those gates.

## Next bounded work

B-013: SQLite connection ownership/FKs/WAL, SQLAlchemy repositories/UnitOfWork, Alembic 0001, consistent online backup and verified restore/upgrade recovery. Add real storage readiness only after those checks succeed. Preserve protocol-v2 Host/Origin/auth guards and carry unresolved distribution evidence forward. No real VLC adapter yet.
