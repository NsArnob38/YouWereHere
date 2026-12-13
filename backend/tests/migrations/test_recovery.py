import sqlite3
import subprocess
import sys
from contextlib import closing
from uuid import uuid4

import pytest

from mediamark.db import backup as backup_module
from mediamark.db import database as database_module
from mediamark.db.database import Database
from mediamark.db.errors import StorageError
from mediamark.db.schema import HEAD
from mediamark.domain.storage import Device


def test_orphaned_wal_is_preserved_and_missing_database_is_not_recreated(tmp_path):
    orphan = tmp_path / "mediamark.sqlite3-wal"
    orphan.write_bytes(b"synthetic orphaned committed pages")
    with pytest.raises(StorageError, match="database_files_incomplete"):
        Database(tmp_path)
    assert orphan.read_bytes() == b"synthetic orphaned committed pages"
    assert not (tmp_path / "mediamark.sqlite3").exists()


def test_backup_failure_prevents_any_upgrade_and_releases_ownership(tmp_path, monkeypatch):
    path = tmp_path / "mediamark.sqlite3"
    path.touch()
    before = path.read_bytes()
    called = []

    def fail(*_args):
        raise StorageError("backup_failed")

    monkeypatch.setattr(database_module, "snapshot", fail)
    with pytest.raises(StorageError, match="backup_failed"):
        Database(tmp_path, migration_runner=lambda _connection: called.append(True))
    assert called == []
    assert path.read_bytes() == before
    monkeypatch.undo()
    with Database(tmp_path) as recovered:
        assert recovered.check_ready()


def test_failed_snapshot_verification_cleans_only_its_stage_and_preserves_data(
    tmp_path, monkeypatch
):
    value = Device(uuid4(), "Synthetic backup", "windows")
    with Database(tmp_path) as database:
        with database.uow() as work:
            work.devices.add(value)
            work.commit()
        verify = backup_module.verify
        calls = []

        def fail_target(connection):
            calls.append(True)
            if len(calls) == 2:
                raise StorageError("injected_snapshot_failure")
            return verify(connection)

        monkeypatch.setattr(backup_module, "verify", fail_target)
        with pytest.raises(StorageError, match="backup_failed"):
            database.backup()
        assert list((tmp_path / "backups").iterdir()) == []
        with database.uow() as work:
            assert work.devices.get(value.id) == value


def test_cross_process_lease_excludes_other_collectors(tmp_path):
    code = """
import sys
from pathlib import Path
from mediamark.db.database import Database
from mediamark.db.errors import StorageError
try:
    database=Database(Path(sys.argv[1]))
except StorageError as error:
    print(str(error))
else:
    database.close()
    raise SystemExit(1)
"""
    with Database(tmp_path):
        result = subprocess.run(
            [sys.executable, "-c", code, str(tmp_path)],
            capture_output=True,
            text=True,
            timeout=15,
            check=True,
        )
        assert result.stdout.strip() == "storage_in_use"
        assert result.stderr == ""


def test_process_crash_during_upgrade_recovers_last_committed_schema(tmp_path):
    (tmp_path / "mediamark.sqlite3").touch()
    code = """
import os, sys
from pathlib import Path
from mediamark.db.database import Database, run_migrations
def interrupted(connection):
    run_migrations(connection)
    connection.exec_driver_sql("INSERT INTO devices VALUES ('uncommitted','Synthetic','windows',NULL)")
    os._exit(0)
Database(Path(sys.argv[1]), migration_runner=interrupted)
"""
    subprocess.run([sys.executable, "-c", code, str(tmp_path)], timeout=15, check=True)
    # The next guarded startup lets SQLite recover its hot transaction journal, then upgrades.
    with Database(tmp_path) as recovered:
        assert recovered.check_ready()
        with closing(sqlite3.connect(recovered.path)) as connection:
            assert connection.execute("SELECT COUNT(*) FROM devices").fetchone() == (0,)
        assert list((tmp_path / "backups").glob(f"pre-{HEAD}-*.sqlite3"))
