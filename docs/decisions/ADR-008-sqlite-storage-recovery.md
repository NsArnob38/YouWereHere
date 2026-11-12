# ADR-008: Guarded SQLite ownership, migration and recovery

Date: 2026-10-27. Status: implemented locally for B-013; distribution/UI gates remain open.

Context: sqlite3 legacy transaction behavior can commit DDL outside the intended transaction; copying only a WAL-mode main file can lose committed data. Concurrent collectors, unsupported schemas and stale repositories must not bypass data safety. Native tests must not modify the user's database.

Decision: Use an OS-backed lifetime database lease plus a bounded in-process writer lock, NullPool/thread-owned SQLAlchemy sessions, explicit BEGIN/BEGIN IMMEDIATE and FK/busy-timeout/FULL settings. Apply immutable Alembic `0001` with a supplied connection and frozen SQL statements, verify schema/integrity before readiness, and take a verified online backup before upgrading an existing file. Allow SQLite to recover abandoned journals under the lease; never guess/stamp foreign schemas. Restore only into a new destination and disable destructive downgrade. Only a minimal device repository is implemented now.

The native shell sends the application-local data root via incompatible private protocol v3; an explicit non-secret local-directory override isolates tests. Sidecar startup failures return only nonce/PID-bound storage codes, never paths. HTTP readiness and the frontend require real storage readiness; no database details are exposed publicly. The explicit `NOT NULL` ordinal spelling and bound-column descending index align initial mappings/introspection without changing playback semantics.

Consequences: File-backed failure/crash/reopen tests can prove transactional behavior before event implementation. Full startup checks cost work, while live probes stay bounded to structural/readability checks. Future revisions require per-revision validation and seeded upgrades; `0002` is not invented for this milestone. Backup/restore remains an internal primitive; UI, clean-VM and hardware failure evidence are separate. Details: [storage contract](../architecture/STORAGE.md), [B-013 report](../planning/B013_STORAGE_REPORT.md).
