# Phase 2 implementation plan

Goal: a runnable local desktop foundation that proves synthetic playback -> durable SQLite -> dashboard -> restart. This is the simulation-first subset of the blueprint's first coding slice, not the real VLC milestone. The actual first working milestone ends at Phase 5.

## Entry and prerequisites

Use Phase 1 requirements, ADRs and contracts as the baseline. Resolve prerequisite/version choices with local checks; install nothing globally merely to satisfy a scaffold. Initial inspection: default Python 3.11.9, launcher also lists 3.14, Node 22.22.2, npm 10.9.7, Git 2.53; rustc/cargo absent from PATH. MSVC, WebView2 and VLC versions not yet verified. Python 3.11 must not become the backend target. Prefer a supported tested Python minor >=3.12 with pinned package compatibility; record selection before adding dependencies.

Current findings are in [PHASE_2_PROGRESS](PHASE_2_PROGRESS.md) and [foundation readiness](FOUNDATION_READINESS.md). Local API/storage/intake/simulation/dashboard/catalog/replay work is implemented. Native clean-VM/visual/window-close evidence and remote CI execution remain open. Python 3.14.2 and Rust 1.99.1/MSVC remain the baseline. The next live dependency is the user-configured VLC probe; no real tracking/resume is claimed yet.

## Ordered bounded changes

1. **B-010 prerequisites and manifests.** Inspect Rust/MSVC/WebView2 and interpreter availability; select versions. Create `backend/pyproject.toml`, a reproducible Python lock, `apps/desktop/package.json` and npm lock, TypeScript/Vite/Tailwind configs. Add backend package and test tree only as used. Gate: dependency resolution and interpreter/tool versions recorded. No real connectors yet.
2. **B-011 packaging feasibility.** Build a minimal Python readiness process as a frozen per-target sidecar; scaffold minimal `src-tauri` manifest, capability and config. Launch from Rust through a private pipe with a nonce and owned process handle. Gate: clean Windows VM without Python starts/stops; no unrelated process killed; path with spaces works. If clean-VM access is unavailable, record as unverified and keep release gate open; do not claim packaging solved. Compare alternatives only if the first candidate fails.
3. **B-012 API/security.** Add `api` and composition root, health/ready, explicit origins/hosts, scoped runtime token, typed sanitized errors and limits. Gate: auth and origin negative tests including malicious/null origin, bad Host, missing token, oversized body and denied data read. No wildcard CORS or token in logs/argv.
4. **B-013 storage.** Translate design DDL into SQLAlchemy 2/Alembic 0001, UoW and repository ports; configure FK/WAL/ownership. Store DB under application data. Add consistent backup and upgrade checks. Gate: empty upgrade, constraints, rollback, WAL backup/restore, failed startup migration behavior. Production startup must not call `create_all` as a migration substitute.
5. **B-014/015 event path.** Implement Pydantic v1 envelope, canonical hash and session semantic checks, API ingestion, provisional source/playable creation and pure minimal reducer. Add paginated session/progress queries. Gate: shared fixtures pass both schema and DTO; duplicates=one row; conflicts=409; failed reducer=no event; no provider-specific imports in domain.
6. **B-016 simulation/recovery.** Add explicit development/test-only simulation command (off by default; not a production unauthenticated route). Drive reference fixture, disconnect/restart variants, persist recovery markers. Gate: active time 4000 ms, position 754000 ms after restart, no paused/downtime credit; fixture repeat is idempotent. Full reordering robustness remains B-030.
7. **B-017/018 dashboard and lifecycle.** Show persisted session/title-or-provisional label/position/status, backend readiness and truthful empty/loading/error states. Add typed client, Vitest/RTL coverage. Integrate Tauri single-instance supervision and graceful shutdown, ready timeout/retry UI. Gate: keyboard flow and Windows smoke; shutdown and forced crash leave recoverable data and no orphan child. Browser Playwright covers UI HTTP behavior; it does not prove Tauri lifecycle.
8. **B-019 CI and evidence.** Add GitHub Actions Python checks/tests, frontend checks/tests and Windows build. Add UI browser E2E for the simulation flow; keep native desktop/clean-VM steps separately recorded. Update requirement matrix, environment, test results and backlog before ending Phase 2.

## Phase 2 exit checks

- Clean checkout instructions reproduce backend/UI startup with pinned tools.
- No internet beyond optional dependency installation is needed for runtime simulation and dashboard.
- `/health`, authenticated `/api/v1/ready` and event/query routes work with typed errors.
- Alembic upgrade and verified consistent backup/restore pass; no silent destructive migration.
- Reference simulation produces exactly eight unique events, 754000 ms saved progress and 4000 ms active time; retries and restart do not double count.
- React dashboard reads SQLite-backed API data; no hardcoded/demo sessions appear by default.
- Tauri owns service lifetime, handles startup failure, restricts capabilities and does not leak bootstrap secrets.
- Relevant automated checks pass; any missing native/packaging evidence is disclosed and leaves that gate open.

## Next phases

Phase 3: offline manual catalog and match confirmation. Optional external metadata must not block the demo. Phase 4: deterministic replay/reordering/seek/recovery hardening. Phase 5: pinned VLC probe, independent adapter, explicit resume and real offline desktop demonstration. Do not expand Phase 2 into YouTube, metadata APIs, automatic matching, sync, Android, AI, or discovery.
