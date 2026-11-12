"""OS-backed ownership lock. A leftover file is harmless after process death."""

from pathlib import Path

from mediamark.db.errors import StorageError


class DatabaseLease:
    def __init__(self, directory: Path):
        self._file = (directory / "mediamark.lock").open("a+b")
        try:
            if self._file.seek(0, 2) == 0:
                self._file.write(b"0")
                self._file.flush()
            self._file.seek(0)
            import os

            if os.name == "nt":
                import msvcrt

                msvcrt.locking(self._file.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl

                fcntl.flock(self._file.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            self._file.close()
            raise StorageError("storage_in_use") from None

    def close(self):
        # Closing the owned descriptor releases the OS lock, including after a crash.
        self._file.close()
