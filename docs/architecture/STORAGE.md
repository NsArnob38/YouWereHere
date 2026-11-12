# Local storage, migrations and recovery — B-013

The backend now owns a local SQLite database with SQLAlchemy 2 mappings, guarded Alembic revision `0001`, a device repository/Unit of Work, and verified backup-to-new-copy recovery. No event ingestion, catalog API, playback reducer, provider or backup UI is implemented.

## Location and ownership

Tauri obtains its OS application-local data directory and sends it privately to the service in protocol v3. The database is `mediamark.sqlite3`; backups live under `backups/`. Installation/source directories do not hold normal runtime data. A deliberate `MEDIAMARK_DATA_DIR` absolute local-directory override supports isolated development/tests; it carries no credential and is not set globally. Native smoke tests always set it to a temporary directory, preserving the user's database. Relative, UNC/device and mapped-network locations are rejected before opening the database; resolved junction targets are checked again.

`mediamark.lock` is a one-byte ownership file held through an OS lock for the entire database lifetime. Closing/crashing releases the lock; the file itself remains and is not a stale-PID marker. A second process fails with `storage_in_use`, before schema access or migration. This protects the database even though full desktop single-instance activation is still B-018.

The file is not encrypted. Normal Windows profile permissions apply. Credentials never enter the schema. Tests and examples use synthetic device records only; empty real databases contain no fabricated activity.

## Startup and migration

1. Validate the local root, create it if needed, acquire the lease, and reject a symbolic-link database file. If the main database is missing but WAL/SHM/journal files remain, preserve them and refuse startup instead of creating an empty replacement.
2. For an existing file, open with SQLite `mode=rw` without creating another file. SQLite may recover an abandoned transaction journal; then run full integrity/FK checks and verify the recorded revision and schema objects. No application DML/DDL runs during this preflight. Corrupt, foreign unversioned, unknown/newer or altered schemas fail closed.
3. An empty/new database is eligible for `0001`. If a file already exists, create and verify a consistent pre-upgrade backup first. If backup fails, migration never starts. There is no backup of a nonexistent original file.
4. Use a SQLAlchemy connection inside explicit `BEGIN IMMEDIATE` and invoke Alembic with that same transaction. The migration executes complete statements from its frozen SQL resource individually; it never calls sqlite3 `executescript` on user data. Verify schema/integrity and the Alembic version inside the transaction before commit. Failure rolls back DDL/data/version and retains the prior backup. A process death is recovered by SQLite's journal logic on the next guarded startup.
5. Enable WAL outside the migration transaction, validate it, then allow service/API startup. A known current schema is verified, not migrated/stamped again.

`create_all` is not a startup/migration substitute. A separate in-memory database executes the frozen DDL only to derive an expected schema-object fingerprint. SQLAlchemy's 12 static mappings are compared against the actual migration, and the descending latest-session index is checked through SQLite metadata. The prototype's event ordinal now spells out `NOT NULL` for ORM/reflection consistency while retaining automatic INTEGER primary-key assignment; this was clarified before revision `0001` was published/applied to normal user storage.

There is only one production revision. Seeded `0001 -> 0002` upgrade testing is not applicable yet; add recognized prior-revision schemas, backfill tests and backup/recovery evidence when introducing `0002`. Unknown revisions are not guessed. Destructive downgrade is explicitly disabled. Alembic's environment requires a guarded external connection; there is no unguarded standalone connection URL/CLI.

## Transactions and module boundaries

Every SQLAlchemy connection enables foreign keys, a 5000 ms busy timeout and synchronous FULL. `NullPool` prevents a connection from moving between requests/threads; each Unit of Work owns its session on its entering thread. Explicit BEGIN hooks avoid legacy sqlite3 autocommit of DDL. Writers take the database's bounded process-local lock and use `BEGIN IMMEDIATE`; SQLite remains the final lock/constraint authority. Callers must retry the entire operation after a busy failure, not replay half a transaction.

The framework-free domain exposes a `Device` record, `DeviceRepository` and `UnitOfWork` protocols. The SQLAlchemy adapter implements add/get and explicit commit with default rollback. Adds flush inside the transaction for read-your-writes/constraint checking; they do not commit. Commit is allowed once, writes after commit are rejected, retained repositories cannot reopen closed sessions, and cross-thread use is rejected. No ORM type escapes the repository. Event/catalog repositories will be added when their use cases exist.

Storage readiness runs in a worker thread, not the ASGI event loop. Startup does full integrity/FK checks. The ongoing readiness probe checks database readability, FK configuration, current revision and exact schema objects; it does not rescan every media/event row each second. A missing file is not silently recreated because connections use `mode=rw`. Closed/damaged/missing storage gives authenticated HTTP 503, while liveness remains separate.

## Backups and restore

`Database.backup()` serializes with application writes and uses SQLite's online backup API, including committed WAL pages. It writes an exclusively created temporary file, checks integrity/FKs/schema/revision, converts the copy to single-file DELETE journal mode, closes/fsyncs it, then publishes a new name without overwriting another backup. There is a bounded backup-copy deadline. Failed verification removes only the owned staging file; live data is untouched.

`restore_copy(backup, new_destination)` validates the backup and creates a separate verified database. It refuses an existing destination, including the live database. No automatic file swap, destructive rollback or history deletion is provided. This is a developer-level recovery primitive, not a desktop restore workflow.

For explicit recovery, first close MediaMark. Keep the original database and all associated WAL/SHM/journal files together. Use the locked backend interpreter and absolute paths, for example:

```python
from pathlib import Path
from mediamark.db.backup import restore_copy
from mediamark.db.database import Database

restore_copy(Path(r"<verified backup path>"), Path(r"<new recovery directory>") / "mediamark.sqlite3")
with Database(Path(r"<new recovery directory>")) as recovered:
    assert recovered.check_ready()
```

The placeholders must be replaced intentionally. Validate the copy before selecting that root with the explicit development override; never overwrite/delete the original as a recovery shortcut. If another instance holds the lease, close it rather than deleting `mediamark.lock`.

## Evidence and limits

Tests cover actual disk databases, ORM/schema agreement, commit/reopen/default rollback, serialized/thread-confined writes, real process death during data writes and migration, corrupt/future/unversioned schema preservation, backup failure before upgrade, WAL-aware snapshots, failed-snapshot cleanup and restored-copy verification. Source/frozen boot tests preserve a committed synthetic row across restarts. Native tests use isolated roots and recover after abrupt owner exit. See [B-013 evidence](../planning/B013_STORAGE_REPORT.md).

No previous production revision, real disk-full/power-loss scenario, large-history performance run, clean-VM distribution, native visual/window-close review, backup UI or event replay is claimed. Primary references: [SQLAlchemy SQLite transaction control](https://docs.sqlalchemy.org/en/21/dialects/sqlite.html), [Alembic shared connection recipes](https://alembic.sqlalchemy.org/en/latest/cookbook.html), [Python SQLite backup API](https://docs.python.org/3.14/library/sqlite3.html#sqlite3.Connection.backup).
