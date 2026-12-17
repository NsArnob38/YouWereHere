"""Size-bounded local cover images uploaded by the approved episode writer."""

import re
from contextlib import suppress
from pathlib import Path
from tempfile import NamedTemporaryFile
from threading import Lock

from mediamark.ingestion.events import UUID_PATTERN

MAX_COVER_BYTES = 16 * 1024
MAX_COVERS = 256
MARKER = b"MediaMark episode covers v1\n"


class EpisodeCovers:
    def __init__(self, data_root: Path):
        self.root = data_root / "episode-covers-v1"
        self.marker = self.root / ".mediamark-cache"
        self.lock = Lock()

    def _owned(self):
        if self.root.is_symlink() or self.root.is_junction() or self.marker.is_symlink():
            return False
        with self.marker.open("rb") as marker:
            return marker.read(len(MARKER) + 1) == MARKER

    @staticmethod
    def valid(data: bytes):
        return (
            4 < len(data) <= MAX_COVER_BYTES
            and data.startswith(b"\xff\xd8\xff")
            and data.endswith(b"\xff\xd9")
        )

    def mark_available(self, page: dict):
        try:
            owned = self._owned()
        except OSError:
            owned = False
        for item in page["items"]:
            identity = item.get("episode_cover_id")
            if identity is not None:
                path = self.root / f"{identity}.jpg"
                if not owned or not path.is_file() or path.is_symlink():
                    del item["episode_cover_id"]
        return page

    def get(self, identity: str) -> bytes | None:
        if not re.fullmatch(UUID_PATTERN, identity):
            return None
        path = self.root / f"{identity}.jpg"
        try:
            if self._owned() and not path.is_symlink():
                with path.open("rb") as file:
                    data = file.read(MAX_COVER_BYTES + 1)
                    return data if self.valid(data) else None
        except OSError:
            pass
        return None

    def put(self, identity: str, data: bytes) -> bool:
        if not re.fullmatch(UUID_PATTERN, identity) or not self.valid(data):
            return False
        with self.lock:
            return self._save(identity, data)

    def _save(self, identity: str, data: bytes) -> bool:
        temporary = None
        path = self.root / f"{identity}.jpg"
        try:
            self.root.mkdir(exist_ok=True)
            if self.root.is_symlink() or self.root.is_junction():
                return False
            if not any(self.root.iterdir()):
                with self.marker.open("xb") as marker:
                    marker.write(MARKER)
            if not self._owned() or path.is_symlink():
                return False
            entries = sorted(
                (entry.stat().st_mtime_ns, entry.name, entry)
                for entry in self.root.glob("*.jpg")
                if entry != path and re.fullmatch(UUID_PATTERN, entry.stem)
                and not entry.is_symlink() and entry.is_file()
            )
            for _, _, expired in entries[:max(0, len(entries) - MAX_COVERS + 1)]:
                expired.unlink(missing_ok=True)
            with NamedTemporaryFile(dir=self.root, suffix=".tmp", delete=False) as file:
                temporary = Path(file.name)
                file.write(data)
            temporary.replace(path)
            return True
        except OSError:
            return False
        finally:
            if temporary:
                with suppress(OSError):
                    temporary.unlink(missing_ok=True)
