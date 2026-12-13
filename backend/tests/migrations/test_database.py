import hashlib
import sqlite3
import subprocess
import sys
import threading
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from pathlib import Path
from uuid import uuid4

import pytest
from alembic.autogenerate import compare_metadata
from alembic.migration import MigrationContext
from sqlalchemy.exc import IntegrityError

from mediamark.db.backup import restore_copy
from mediamark.db.database import Database, run_migrations
from mediamark.db.errors import StorageError
from mediamark.db.models import Base
from mediamark.db.schema import HEAD, REVISIONS, expected_objects, schema_objects, verify
from mediamark.domain.storage import Device


def device():
    return Device(uuid4(), "Synthetic device", "windows")


def test_upgrade_matches_models_reference_constraints_and_connection_settings(tmp_path):
    with Database(tmp_path) as database:
        with database.engine.connect() as connection:
            assert (
                connection.exec_driver_sql("SELECT version_num FROM alembic_version").scalar()
                == HEAD
            )
            assert len(Base.metadata.tables) == 12
            assert compare_metadata(MigrationContext.configure(connection), Base.metadata) == []
            assert schema_objects(connection.connection.driver_connection) == expected_objects()
            index_rows = connection.exec_driver_sql(
                "PRAGMA index_xinfo(sessions_device_latest)"
            ).all()
            assert next(row for row in index_rows if row[2] == "first_ingest_ordinal")[3] == 1
            assert connection.exec_driver_sql("PRAGMA foreign_keys").scalar() == 1
            assert connection.exec_driver_sql("PRAGMA busy_timeout").scalar() == 5000
            assert connection.exec_driver_sql("PRAGMA synchronous").scalar() == 2
            assert connection.exec_driver_sql("PRAGMA journal_mode").scalar() == "wal"
        with database.engine.connect() as second:
            assert second.exec_driver_sql("PRAGMA foreign_keys").scalar() == 1
            assert second.exec_driver_sql("PRAGMA foreign_key_check").all() == []
        assert database.check_ready()
        with closing(sqlite3.connect(":memory:")) as reference:
            reference.executescript(
                (Path(__file__).resolve().parents[3] / "docs/architecture/schema.sql").read_text(
                    encoding="utf-8"
                )
            )
            assert schema_objects(reference) == expected_objects()


@pytest.mark.parametrize("previous", ["0001", "0002"])
def test_taste_upgrade_saves_a_verified_previous_revision_copy(tmp_path, previous):
    path = tmp_path / "mediamark.sqlite3"
    with closing(sqlite3.connect(path)) as connection, connection:
        for script in REVISIONS[previous]:
            connection.executescript(script.read_text(encoding="utf-8"))
        connection.execute("CREATE TABLE alembic_version (version_num VARCHAR(32) NOT NULL PRIMARY KEY)")
        connection.execute("INSERT INTO alembic_version VALUES (?)", (previous,))
        connection.execute("INSERT INTO devices VALUES ('fixture','Fixture','windows',NULL)")
        assert verify(connection) == previous
    with Database(tmp_path) as upgraded, upgraded.engine.connect() as connection:
        assert connection.exec_driver_sql("SELECT friendly_name FROM devices").scalar() == "Fixture"
        assert verify(connection.connection.driver_connection) == HEAD
        assert {"youtube_channel", "youtube_category", "youtube_description"} <= {
            row[1] for row in connection.exec_driver_sql("PRAGMA table_info(source_assets)")
        }
    (backup,) = (tmp_path / "backups").glob(f"pre-{HEAD}-*.sqlite3")
    with closing(sqlite3.connect(backup)) as connection:
        assert verify(connection) == previous
        assert connection.execute("SELECT id FROM devices").fetchone() == ("fixture",)


def test_explicit_commit_survives_restart_and_uncommitted_exit_rolls_back(tmp_path):
    committed, uncommitted = device(), device()
    with Database(tmp_path) as database:
        with database.uow() as work:
            work.devices.add(committed)
            assert work.devices.get(committed.id) == committed
            work.commit()
        with database.uow() as work:
            work.devices.add(uncommitted)
    with Database(tmp_path) as reopened:
        with reopened.uow() as work:
            assert work.devices.get(committed.id) == committed
            assert work.devices.get(uncommitted.id) is None
        assert not (tmp_path / "backups").exists()  # Current schema does not migrate on reopen.


def test_storage_root_supports_spaces_unicode_and_uri_metacharacters(tmp_path):
    root = tmp_path / "MediaMark Ω 100%"
    value = device()
    with Database(root) as database:
        with database.uow() as work:
            work.devices.add(value)
            work.commit()
        assert database.backup().exists()
    with Database(root) as reopened:
        with reopened.uow() as work:
            assert work.devices.get(value.id) == value


def test_exception_and_constraint_failure_roll_back_all_prior_writes(tmp_path):
    value = device()
    with Database(tmp_path) as database:
        with pytest.raises(StorageError):
            with database.uow() as work:
                work.devices.add(value)
                work.devices.add(value)
                work.commit()
        with database.uow() as work:
            assert work.devices.get(value.id) is None
        with pytest.raises(RuntimeError):
            with database.uow() as work:
                work.devices.add(value)
                raise RuntimeError("injected_application_failure")
        with database.uow() as work:
            assert work.devices.get(value.id) is None


def test_uow_cannot_escape_its_lifetime_thread_or_commit_twice(tmp_path):
    with Database(tmp_path) as database:
        work = database.uow()
        with work:
            repository = work.devices
            with ThreadPoolExecutor(max_workers=1) as pool:
                with pytest.raises(StorageError, match="uow_thread_violation"):
                    pool.submit(repository.get, uuid4()).result()
            work.commit()
            with pytest.raises(StorageError, match="uow_already_committed"):
                repository.add(device())
            with pytest.raises(StorageError, match="uow_already_committed"):
                work.commit()
        with pytest.raises(StorageError):
            repository.get(uuid4())
        with pytest.raises(StorageError):
            with work:
                pass


def test_writers_are_serialized_and_both_commits_are_durable(tmp_path):
    entered = threading.Event()
    release = threading.Event()
    other_attempted = threading.Event()
    first, second = device(), device()
    with Database(tmp_path) as database:

        def writer_one():
            with database.uow() as work:
                work.devices.add(first)
                entered.set()
                assert release.wait(5)
                work.commit()

        def writer_two():
            other_attempted.set()
            with database.uow() as work:
                work.devices.add(second)
                work.commit()

        with ThreadPoolExecutor(max_workers=2) as pool:
            future_one = pool.submit(writer_one)
            assert entered.wait(5)
            future_two = pool.submit(writer_two)
            assert other_attempted.wait(5)
            assert not future_two.done()
            release.set()
            future_one.result(timeout=5)
            future_two.result(timeout=5)
        with database.uow() as work:
            assert work.devices.get(first.id) == first
            assert work.devices.get(second.id) == second


def test_lease_excludes_other_database_instances_and_releases_on_close(tmp_path):
    with Database(tmp_path):
        with pytest.raises(StorageError, match="storage_in_use"):
            Database(tmp_path)
    with Database(tmp_path) as database:
        assert database.check_ready()


def test_new_directory_and_network_locations_are_checked_before_creation(tmp_path):
    with pytest.raises(StorageError):
        Database(Path("relative-data"))
    with pytest.raises(StorageError):
        Database(Path(r"\\example.invalid\share\mediamark"))


@pytest.mark.parametrize("kind", ["corrupt", "unversioned", "future", "missing-trigger"])
def test_invalid_existing_databases_are_preserved_without_migration(tmp_path, kind):
    path = tmp_path / "mediamark.sqlite3"
    if kind == "corrupt":
        path.write_bytes(b"This is not SQLite")
    elif kind == "unversioned":
        with closing(sqlite3.connect(path)) as connection:
            connection.execute("CREATE TABLE private_data (value TEXT)")
            connection.execute("INSERT INTO private_data VALUES ('synthetic')")
            connection.commit()
    else:
        with Database(tmp_path):
            pass
        with closing(sqlite3.connect(path)) as connection:
            if kind == "future":
                connection.execute("UPDATE alembic_version SET version_num='9999'")
            else:
                connection.execute("DROP TRIGGER events_no_update")
            connection.commit()
    before = hashlib.sha256(path.read_bytes()).digest()
    with pytest.raises(StorageError):
        Database(tmp_path)
    assert hashlib.sha256(path.read_bytes()).digest() == before
    assert not (tmp_path / "backups").exists()


def test_failed_initial_migration_rolls_back_ddl_and_keeps_verified_pre_upgrade_backup(tmp_path):
    path = tmp_path / "mediamark.sqlite3"
    path.touch()

    def fail_after_migration(connection):
        run_migrations(connection)
        connection.exec_driver_sql(
            "INSERT INTO devices VALUES ('synthetic','Synthetic','windows',NULL)"
        )
        raise RuntimeError("injected_upgrade_failure")

    with pytest.raises(StorageError, match="migration_failed"):
        Database(tmp_path, migration_runner=fail_after_migration)
    with closing(sqlite3.connect(path)) as connection:
        assert (
            connection.execute(
                "SELECT name FROM sqlite_master WHERE name NOT LIKE 'sqlite_%'"
            ).fetchall()
            == []
        )
    backups = list((tmp_path / "backups").glob(f"pre-{HEAD}-*.sqlite3"))
    assert len(backups) == 1
    with closing(sqlite3.connect(backups[0])) as connection:
        assert connection.execute("PRAGMA integrity_check").fetchone() == ("ok",)
        assert connection.execute("SELECT name FROM sqlite_master").fetchall() == []
    with Database(tmp_path) as retry:
        assert retry.check_ready()


def test_failed_commit_has_no_partial_rows_and_errors_omit_private_input(tmp_path, monkeypatch):
    value = Device(uuid4(), "private-synthetic-title", "windows")
    with Database(tmp_path) as database:
        with pytest.raises(StorageError) as error:
            with database.uow() as work:
                work.devices.add(value)

                def fail_commit():
                    from sqlalchemy.exc import OperationalError

                    raise OperationalError(
                        "private-path", {"title": value.friendly_name}, RuntimeError()
                    )

                monkeypatch.setattr(work._session, "commit", fail_commit)
                work.commit()
        assert value.friendly_name not in str(error.value)
        with database.uow() as work:
            assert work.devices.get(value.id) is None


def test_online_backup_contains_committed_wal_and_restore_never_overwrites(tmp_path):
    value = device()
    with Database(tmp_path / "live") as database:
        with closing(sqlite3.connect(database.path)) as external:
            external.execute("PRAGMA wal_autocheckpoint=0")
            external.execute(
                "INSERT INTO devices VALUES (?,?,?,NULL)",
                (str(value.id), value.friendly_name, value.platform),
            )
            external.commit()
            assert database.path.with_name(database.path.name + "-wal").stat().st_size > 0
            backup = database.backup()
            with closing(sqlite3.connect(backup)) as verified:
                assert verified.execute("SELECT id FROM devices").fetchone() == (str(value.id),)
                assert verified.execute("PRAGMA integrity_check").fetchone() == ("ok",)
        destination = tmp_path / "restored/mediamark.sqlite3"
        restore_copy(backup, destination)
        before = destination.read_bytes()
        with pytest.raises(StorageError):
            restore_copy(backup, destination)
        assert destination.read_bytes() == before
        with Database(destination.parent) as restored:
            with restored.uow() as work:
                assert work.devices.get(value.id) == value


def test_invalid_backup_is_not_published_and_original_is_untouched(tmp_path):
    invalid = tmp_path / "bad.sqlite3"
    invalid.write_bytes(b"invalid backup")
    destination = tmp_path / "new/mediamark.sqlite3"
    with pytest.raises(StorageError):
        restore_copy(invalid, destination)
    assert not destination.exists()
    assert list(destination.parent.glob("*.partial")) == []
    assert invalid.read_bytes() == b"invalid backup"


def test_live_probe_fails_if_schema_is_damaged_or_database_disappears(tmp_path):
    with Database(tmp_path) as database:
        with closing(sqlite3.connect(database.path)) as connection:
            connection.execute("DROP TRIGGER events_no_update")
            connection.commit()
        assert not database.check_ready()
    with Database(tmp_path / "other") as database:
        database.path.unlink()
        assert not database.check_ready()
        assert not database.path.exists()  # Probe uses mode=rw and cannot silently recreate it.


def test_runtime_constraints_and_append_only_log_are_enforced(tmp_path):
    with Database(tmp_path) as database:
        with database.engine.connect() as connection:
            connection.exec_driver_sql(
                "INSERT INTO devices VALUES ('d','Synthetic','windows',NULL)"
            )
            connection.exec_driver_sql("INSERT INTO connector_instances VALUES ('c','d','vlc',1)")
            connection.exec_driver_sql(
                "INSERT INTO media_items VALUES ('series','series','Synthetic',NULL,NULL,NULL,'t','t')"
            )
            connection.exec_driver_sql(
                "INSERT INTO playable_items (id,kind,parent_media_id,display_title,season_number,episode_number,identity_status,created_at) VALUES ('p','episode','series','Synthetic',1,1,'confirmed','t')"
            )
            connection.exec_driver_sql(
                "INSERT INTO source_assets (id,device_id,connector_instance_id,provider,source_key,playable_id) "
                "VALUES ('a','d','c','vlc','key','p')"
            )
            connection.exec_driver_sql(
                "INSERT INTO playback_sessions (id,device_id,connector_instance_id,source_asset_id,state) VALUES ('s','d','c','a','playing')"
            )
            connection.exec_driver_sql(
                "INSERT INTO playback_events (event_id,schema_version,session_id,sequence,event_type,occurred_at,received_at,observed_monotonic_ms,payload_json,canonical_hash) VALUES ('e',1,'s',0,'snapshot','t','t',0,'{}',?)",
                ("a" * 64,),
            )
            for invalid in [
                "UPDATE playback_events SET sequence=1",
                "DELETE FROM playback_events",
                "INSERT INTO connector_instances VALUES ('bad','missing','vlc',1)",
                "UPDATE playable_items SET parent_media_id=NULL",
                "UPDATE media_items SET kind='movie' WHERE id='series'",
                "UPDATE playback_sessions SET active_time_ms=-1",
            ]:
                with pytest.raises(IntegrityError):
                    connection.exec_driver_sql(invalid)


def test_process_crash_rolls_back_uncommitted_rows_and_releases_lease(tmp_path):
    value = device()
    # The worker writes inside an actual SQL transaction then exits without cleanup.
    code = """
import os, sys
from pathlib import Path
from uuid import UUID
from mediamark.db.database import Database
from mediamark.domain.storage import Device
database=Database(Path(sys.argv[1]))
work=database.uow().__enter__()
work.devices.add(Device(UUID(sys.argv[2]),'Synthetic crash','windows'))
os._exit(0)
"""
    subprocess.run(
        [sys.executable, "-c", code, str(tmp_path), str(value.id)], timeout=15, check=True
    )
    with Database(tmp_path) as recovered:
        with recovered.uow() as work:
            assert work.devices.get(value.id) is None
        assert recovered.check_ready()
