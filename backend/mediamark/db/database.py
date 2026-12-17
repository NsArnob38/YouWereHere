"""Guarded database startup, ownership and serialized transactional access."""

from __future__ import annotations

import ctypes
import os
import sqlite3
import threading
from collections.abc import Callable
from contextlib import closing
from pathlib import Path
from uuid import uuid4

from alembic import command
from alembic.config import Config
from sqlalchemy import Connection, create_engine, event
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.pool import NullPool

from mediamark.db.backup import snapshot
from mediamark.db.errors import StorageError
from mediamark.db.lease import DatabaseLease
from mediamark.db.reduction_cache import ReductionCache
from mediamark.db.schema import HEAD, MIGRATIONS, verify
from mediamark.repositories.unit_of_work import SqlAlchemyUnitOfWork


def _sqlite_connection(connection: Connection) -> sqlite3.Connection:
    driver = connection.connection.driver_connection
    if not isinstance(driver, sqlite3.Connection):
        raise StorageError("storage_unavailable")
    return driver


def run_migrations(connection: Connection):
    config = Config()
    config.set_main_option("script_location", str(MIGRATIONS).replace("%", "%%"))
    config.attributes["connection"] = connection
    command.upgrade(config, HEAD)


def local_directory(path: Path) -> Path:
    if not path.is_absolute():
        raise StorageError("invalid_data_directory")
    if str(path).startswith(("\\\\", "//")):
        raise StorageError("network_database_unsupported")
    if os.name == "nt" and ctypes.windll.kernel32.GetDriveTypeW(path.drive + "\\") not in (2, 3, 6):
        raise StorageError("network_database_unsupported")
    resolved = path.resolve()
    if str(resolved).startswith(("\\\\", "//")):
        raise StorageError("network_database_unsupported")
    if os.name == "nt":
        # Reject mapped network drives as well as UNC locations, before touching files.
        drive = resolved.drive + "\\"
        if ctypes.windll.kernel32.GetDriveTypeW(drive) not in (2, 3, 6):
            raise StorageError("network_database_unsupported")
    return resolved


class Database:
    def __init__(
        self,
        directory: Path,
        *,
        migration_runner: Callable[[Connection], None] = run_migrations,
        cache_capacity: int = 128,
    ):
        self.write_lock = threading.Lock()
        self.is_open = False
        self._lease = None
        self.engine = None
        self.reductions = ReductionCache(cache_capacity)
        try:
            self.directory = local_directory(directory)
            self.directory.mkdir(parents=True, exist_ok=True)
            self.path = self.directory / "mediamark.sqlite3"
            if self.path.resolve().parent != self.directory or self.path.is_symlink():
                raise StorageError("invalid_database_path")
            self._lease = DatabaseLease(self.directory)
            existed = self.path.exists()
            current = None
            if existed:
                # SQLite may need to roll back a hot journal after an interrupted upgrade.
                # mode=rw permits that recovery without creating a missing database.
                with closing(
                    sqlite3.connect(self.path.as_uri() + "?mode=rw", uri=True, timeout=5)
                ) as connection:
                    current = verify(connection)
            if not existed:
                if any(
                    self.path.with_name(self.path.name + suffix).exists()
                    for suffix in ("-wal", "-shm", "-journal")
                ):
                    raise StorageError("database_files_incomplete")
                # Create only after acquiring ownership; subsequent connections use mode=rw.
                with self.path.open("xb"):
                    pass

            def connect():
                return sqlite3.connect(
                    self.path.as_uri() + "?mode=rw",
                    uri=True,
                    timeout=5,
                    isolation_level=None,
                    check_same_thread=True,
                )

            self.engine = create_engine(
                "sqlite+pysqlite://",
                creator=connect,
                poolclass=NullPool,
                echo=False,
                hide_parameters=True,
            )

            @event.listens_for(self.engine, "connect")
            def configure(dbapi_connection, _record):
                dbapi_connection.execute("PRAGMA foreign_keys=ON")
                dbapi_connection.execute("PRAGMA busy_timeout=5000")
                dbapi_connection.execute("PRAGMA synchronous=FULL")

            @event.listens_for(self.engine, "begin")
            def begin(connection):
                mode = connection.get_execution_options().get("sqlite_begin_mode", "DEFERRED")
                if mode not in {"IMMEDIATE", "DEFERRED"}:
                    raise StorageError("invalid_transaction_mode")
                connection.exec_driver_sql("BEGIN " + mode)

            @event.listens_for(self.engine, "before_cursor_execute")
            def detect_mutation(connection, _cursor, statement, _parameters, _context, _many):
                sql = statement.lstrip().upper()
                if sql.startswith(("SELECT", "BEGIN ")) or sql.rstrip(";") in {
                    "PRAGMA FOREIGN_KEYS",
                    "PRAGMA INTEGRITY_CHECK",
                    "PRAGMA FOREIGN_KEY_CHECK",
                }:
                    return
                view = connection.info.get("reduction_view")
                if view is None:
                    self.reductions.clear()
                else:
                    view.mutation()

            if current != HEAD:
                if existed:
                    snapshot(
                        self.path, self.directory / "backups" / f"pre-{HEAD}-{uuid4().hex}.sqlite3"
                    )
                try:
                    with self.engine.connect().execution_options(
                        sqlite_begin_mode="IMMEDIATE"
                    ) as connection:
                        with connection.begin():
                            migration_runner(connection)
                            if verify(_sqlite_connection(connection)) != HEAD:
                                raise StorageError("migration_verification_failed")
                except Exception:
                    raise StorageError("migration_failed") from None
            # WAL mode is a durable file setting and must be changed outside a transaction.
            with closing(connect()) as connection:
                if connection.execute("PRAGMA journal_mode=WAL").fetchone()[0] != "wal":
                    raise StorageError("wal_unavailable")
                connection.execute("PRAGMA synchronous=FULL")
                if verify(connection) != HEAD:
                    raise StorageError("unsupported_schema")
            self.is_open = True
        except (sqlite3.Error, SQLAlchemyError, OSError, StorageError) as error:
            if self.engine is not None:
                self.engine.dispose()
            if self._lease is not None:
                self._lease.close()
            if isinstance(error, StorageError):
                raise error from None
            raise StorageError("storage_initialization_failed") from None

    def uow(self) -> SqlAlchemyUnitOfWork:
        return SqlAlchemyUnitOfWork(self)

    def check_ready(self) -> bool:
        if not self.is_open or self.engine is None:
            return False
        try:
            with self.engine.connect() as connection:
                if connection.exec_driver_sql("PRAGMA foreign_keys").scalar() != 1:
                    return False
                return verify(_sqlite_connection(connection), full=False) == HEAD
        except (sqlite3.Error, SQLAlchemyError, OSError, StorageError):
            return False

    def backup(self) -> Path:
        if not self.write_lock.acquire(timeout=5):
            raise StorageError("storage_busy")
        try:
            if not self.is_open:
                raise StorageError("storage_closed")
            return snapshot(
                self.path, self.directory / "backups" / f"snapshot-{uuid4().hex}.sqlite3"
            )
        finally:
            self.write_lock.release()

    def close(self):
        if not self.is_open:
            return
        if not self.write_lock.acquire(timeout=5):
            raise StorageError("storage_busy")
        try:
            self.is_open = False
            self.reductions.clear()
            if self.engine is not None:
                self.engine.dispose()
            if self._lease is not None:
                self._lease.close()
        finally:
            self.write_lock.release()

    def __enter__(self) -> Database:
        return self

    def __exit__(self, *_args):
        self.close()
