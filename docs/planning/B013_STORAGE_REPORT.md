# B-013 storage and recovery evidence

Date: 2026-10-27. Status: implemented locally; final verification results below. This is the storage foundation, not playback ingestion or a release-complete app.

## Delivered

| Area | Artifacts / behavior |
|---|---|
| Schema | `backend/mediamark/db/models.py`; 12 SQLAlchemy mappings aligned with the approved reference, including checks, composite FKs, indexes and append-only event triggers in the migration. |
| Migration | `db/migrations/env.py`, `versions/0001_initial.py`, `0001_initial.sql`; guarded shared-connection Alembic, explicit transactional DDL, verified version/schema, disabled downgrade. No `create_all` on runtime startup. |
| Ownership/settings | `db/database.py`, `lease.py`, `schema.py`, `errors.py`; lifetime OS lease, local-only root, serialized writes, per-connection FK/busy/FULL settings, WAL, current-schema/integrity checks. |
| Domain/storage adapter | `domain/storage.py`, `repositories/unit_of_work.py`; pure device/port types, minimal add/get repository, explicit single commit/default rollback, thread/lifetime confinement. |
| Backup/recovery | `db/backup.py`; online WAL-aware snapshots, verification, no-overwrite publication and explicit restore to a new copy. |
| Native/API | Private protocol v3 carries a data root and fixed storage-failure codes; native tests use an isolated root. API/frontend readiness now requires storage ready. |
| Packaging/tests/docs | Alembic runtime sources/SQL and SQLite driver are frozen with the service; migration/recovery/HTTP/native/client tests added/extended; [storage contract](../architecture/STORAGE.md), [ADR-008](../decisions/ADR-008-sqlite-storage-recovery.md) and setup/backlog updated. |

Normal launches use Tauri's application-local data directory. Tests set a temporary `MEDIAMARK_DATA_DIR`; no real user media/history is seeded or inspected. No database/backup/runtime binary is committed to source. Storage fields are private and never returned in HTTP/IPC readiness.

## Important behavior

- Startup owns the database before touching its schema. SQLite can recover an abandoned transaction journal; app code then verifies integrity/FKs/revision/schema before migration or API readiness. Unknown/newer/unversioned/corrupt layouts are preserved and rejected.
- Existing files receive a verified online backup before an upgrade. Failed backup prevents migration. Failed migration rolls back DDL/data/version, with the backup retained; a killed migration recovers on restart.
- A missing main database with orphan WAL/SHM/journal is preserved as an incomplete dataset, never silently replaced with a fresh empty database. Runtime probes also cannot recreate a missing file.
- Unit-of-Work add flushes inside the transaction, commit is explicit/once, and ordinary exit or exception rolls back uncommitted data. Retained repositories and wrong-thread operations cannot open new work after exit.
- Snapshots include committed WAL pages and restore only into a nonexistent destination. No in-place live database replacement or automatic destructive downgrade exists.
- Authenticated `/api/v1/ready` reports `api=ready, storage=ready` only after actual checks; damaged/closed/missing storage is 503. Probes run off the ASGI loop. Public liveness remains minimal.

## Validation evidence

Environment remains Windows x64, Python 3.14.2/SQLite 3.50.4, SQLAlchemy 2.1.6, Alembic 1.20.1, Rust 1.99.1 and Node 22.22.2. No dependency versions changed.

| Check | Result |
|---|---|
| Migration/recovery source suite | PASS: **25 tests** on real temporary file databases; settings, model/reference equivalence, constraints/triggers, commits/rollback, concurrency, ownership, failure injection, WAL backup/new-copy restore, URI paths and actual process interruption. |
| Full Python suite | PASS: **87 tests** across security, protocol, storage and source/frozen/native integration on the current release. |
| Rust lifecycle suite | PASS: **nine tests**, including real frozen storage readiness, duplicate data-root refusal and abrupt owner cleanup. |
| Frontend | PASS: **14 tests** plus TypeScript/Vite build; storage readiness and fixed actionable failure states added. Native IPC/fetch are mocked in UI tests. |
| Locked native release/frozen package | PASS: release build and portable staging with migration Python/SQL resources and SQLite driver; rebuilt frozen/native smoke tests pass. |
| Lint / artifact / source inventory | PASS: Ruff check/format, rustfmt, Clippy with warnings denied, backend lock consistency, 141 artifact checks including 96 local link targets, and whitespace/exclusion checks across 108 text sources. No test app/sidecar/fixture processes remain. |

File-backed tests prove commit -> close -> reopen, default/exception/failed-commit rollback and zero mutation from denied HTTP requests. Real subprocesses exit without cleanup during both a data transaction and migration; subsequent startup recovers, with no uncommitted row retained. Two concurrent writers commit serially; independent processes cannot claim the same root. Backup tests hold committed changes in an active WAL and recover them into a new verified database, and inject snapshot failure before publication.

Source and frozen boot tests seed a synthetic committed device through the repository, restart the service on the same isolated directory and verify preservation. Corrupt frozen startup returns a nonce/PID-bound storage failure with no path/token. The native release smoke waits for the actual HTTP listener before asserting its lease, then kills the owner and verifies storage can reopen. Windows test-directory cleanup tolerates bounded sharing-violation delay after process termination; it removes only its verified owned temporary root.

## Issues resolved and limits

Initial mapping comparison caught SQLite ordinal nullability spelling and an unbound descending-index expression; both were corrected before publishing revision `0001`, and actual index direction is verified. A native assertion initially checked ownership before frozen startup finished; it now waits for the listener, which follows database readiness. Retained-session lifetime and hot-journal recovery were explicitly tested and corrected. No tests were removed to bypass failure.

There is no previous production revision, so a seeded cross-version upgrade is not claimed; add that with `0002`. Actual full-disk/power-loss and large-history workloads were not run. Backup/restore is currently a developer primitive, not a desktop workflow. Clean-VM distribution, rendered native IPC/CORS, normal window close and installer/signing remain open from earlier work. Live readiness is structural/readability validation; full integrity/FK scans occur at startup/backup rather than every second.

Next bounded item: **B-014 event DTO and canonicalization** against the shared playback schema/fixtures. Event ingestion, sessions/progress projection and simulation follow in B-015/016. VLC remains Phase 5.
