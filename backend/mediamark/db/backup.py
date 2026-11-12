"""Consistent verified snapshots; restore publishes only a new destination."""

from __future__ import annotations

import os
import sqlite3
import time
from contextlib import closing
from pathlib import Path
from uuid import uuid4

from mediamark.db.errors import StorageError
from mediamark.db.schema import verify


def readonly(path: Path) -> sqlite3.Connection:
    return sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True, timeout=5)


def snapshot(source: Path, destination: Path) -> Path:
    source = source.resolve()
    destination = destination.absolute()
    if destination.exists() or destination == source:
        raise StorageError("backup_destination_exists")
    stage = destination.with_name(destination.name + f".{uuid4().hex}.partial")
    created = False
    try:
        destination.parent.mkdir(parents=True, exist_ok=True)
        with closing(readonly(source)) as original:
            source_revision = verify(original)
            with stage.open("xb"):
                created = True
            with closing(sqlite3.connect(stage, isolation_level=None)) as target:
                deadline = time.monotonic() + 10

                def progress(_status, _remaining, _total):
                    if time.monotonic() > deadline:
                        raise StorageError("backup_timeout")

                original.backup(target, pages=128, progress=progress, sleep=0.01)
                target.execute("PRAGMA journal_mode=DELETE")
                if verify(target) != source_revision:
                    raise StorageError("backup_verification_failed")
        with stage.open("r+b") as file:
            os.fsync(file.fileno())
        if os.name == "nt":
            os.rename(stage, destination)  # Windows rename never overwrites an existing name.
        else:
            os.link(stage, destination)  # Atomic no-overwrite publication on POSIX.
            stage.unlink()
        return destination
    except (sqlite3.Error, OSError, StorageError):
        raise StorageError("backup_failed") from None
    finally:
        # Only the exclusively created staging file can be removed; never the source/target.
        if created and stage.exists():
            stage.unlink()


def restore_copy(backup: Path, destination: Path) -> Path:
    """Explicit recovery into a new file. Never swaps/deletes an active database."""
    return snapshot(backup, destination)
