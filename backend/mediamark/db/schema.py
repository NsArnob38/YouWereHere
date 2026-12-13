"""Read-only schema verification against immutable applied migrations."""

import re
import sqlite3
from contextlib import closing
from functools import lru_cache
from pathlib import Path

from mediamark.db.errors import StorageError

HEAD = "0003"
MIGRATIONS = Path(__file__).resolve().parent / "migrations"
INITIAL_SQL = MIGRATIONS / "versions/0001_initial.sql"
TASTE_SQL = MIGRATIONS / "versions/0002_youtube_taste.sql"
DESCRIPTION_SQL = MIGRATIONS / "versions/0003_youtube_description.sql"
REVISIONS = {"0001": (INITIAL_SQL,), "0002": (INITIAL_SQL, TASTE_SQL),
             "0003": (INITIAL_SQL, TASTE_SQL, DESCRIPTION_SQL)}


def schema_objects(connection: sqlite3.Connection) -> dict[tuple[str, str], str]:
    rows = connection.execute(
        "SELECT type,name,sql FROM sqlite_master WHERE name NOT LIKE 'sqlite_%' "
        "AND name != 'alembic_version' ORDER BY type,name"
    ).fetchall()
    return {(kind, name): re.sub(r"\s+", " ", sql.strip()) for kind, name, sql in rows}


@lru_cache(maxsize=len(REVISIONS))
def expected_objects(version: str = HEAD) -> dict[tuple[str, str], str]:
    with closing(sqlite3.connect(":memory:")) as connection:
        for script in REVISIONS[version]:
            connection.executescript(script.read_text(encoding="utf-8"))
        return schema_objects(connection)


def revision(connection: sqlite3.Connection) -> str | None:
    exists = connection.execute(
        "SELECT 1 FROM sqlite_master WHERE type='table' AND name='alembic_version'"
    ).fetchone()
    if not exists:
        if schema_objects(connection):
            raise StorageError("unversioned_database")
        return None
    rows = connection.execute("SELECT version_num FROM alembic_version").fetchall()
    if len(rows) != 1 or rows[0][0] not in REVISIONS:
        raise StorageError("unsupported_schema")
    return rows[0][0]


def verify(connection: sqlite3.Connection, *, full: bool = True) -> str | None:
    if full:
        if connection.execute("PRAGMA integrity_check").fetchall() != [("ok",)]:
            raise StorageError("database_corrupt")
        if connection.execute("PRAGMA foreign_key_check").fetchall():
            raise StorageError("foreign_key_violation")
    current = revision(connection)
    if current is not None and schema_objects(connection) != expected_objects(current):
        raise StorageError("schema_mismatch")
    return current
