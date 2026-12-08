"""Bounded local cache for images from YouTube's public thumbnail CDN."""

import re
from collections.abc import Callable
from concurrent.futures import Future
from contextlib import suppress
from http.client import HTTPException, HTTPSConnection
from pathlib import Path
from tempfile import NamedTemporaryFile
from threading import BoundedSemaphore, Lock
from time import monotonic

VIDEO_ID = re.compile(r"[A-Za-z0-9_-]{11}")
MAX_IMAGE_BYTES = 128 * 1024
CACHE_IMAGES = 256
CACHE_MARKER = b"MediaMark YouTube thumbnails v1\n"


def _jpeg(data: bytes) -> bool:
    return (
        4 < len(data) <= MAX_IMAGE_BYTES
        and data.startswith(b"\xff\xd8")
        and data.endswith(b"\xff\xd9")
    )


def _download(video_id: str) -> bytes | None:
    deadline = monotonic() + 5
    connection = HTTPSConnection("i.ytimg.com", timeout=2)
    try:
        connection.request(
            "GET",
            f"/vi/{video_id}/mqdefault.jpg",
            headers={"Accept": "image/jpeg", "Accept-Encoding": "identity"},
        )
        with connection.getresponse() as response:
            if (
                response.status != 200
                or response.headers.get_content_type() != "image/jpeg"
                or response.getheader("Content-Encoding", "identity") != "identity"
            ):
                return None
            data = bytearray()
            while chunk := response.read1(16384):
                if len(data) + len(chunk) > MAX_IMAGE_BYTES or monotonic() > deadline:
                    return None
                data.extend(chunk)
            return bytes(data)
    except (OSError, HTTPException):
        return None
    finally:
        connection.close()


class YouTubeThumbnails:
    def __init__(self, data_root: Path, *, download: Callable[[str], bytes | None] = _download):
        self._root = data_root / "youtube-thumbnails-v1"
        self._marker = self._root / ".mediamark-cache"
        self._download = download
        self._lock = Lock()
        self._slots = BoundedSemaphore(3)
        self._missing: dict[str, float] = {}
        self._pending: dict[str, Future[bytes | None]] = {}

    def _owns_cache(self) -> bool:
        if self._root.is_symlink() or self._root.is_junction() or self._marker.is_symlink():
            return False
        try:
            with self._marker.open("rb") as marker:
                return marker.read(len(CACHE_MARKER) + 1) == CACHE_MARKER
        except OSError:
            return False

    def _read(self, path: Path) -> bytes | None:
        if not self._owns_cache() or path.is_symlink():
            return None
        try:
            with path.open("rb") as file:
                data = file.read(MAX_IMAGE_BYTES + 1)
            return data if _jpeg(data) else None
        except OSError:
            return None

    def _save(self, path: Path, data: bytes) -> None:
        temporary = None
        try:
            self._root.mkdir(exist_ok=True)
            if self._root.is_symlink() or self._root.is_junction():
                return
            if not any(self._root.iterdir()):
                with self._marker.open("xb") as marker:
                    marker.write(CACHE_MARKER)
            if not self._owns_cache():
                return
            entries = sorted(
                (
                    (item.stat().st_mtime, item)
                    for item in self._root.glob("*.jpg")
                    if VIDEO_ID.fullmatch(item.stem)
                    and not item.is_symlink()
                    and item.is_file()
                    and item != path
                ),
                key=lambda entry: entry[0],
            )
            for _, expired in entries[: max(0, len(entries) - CACHE_IMAGES + 1)]:
                expired.unlink(missing_ok=True)
            with NamedTemporaryFile(dir=self._root, suffix=".tmp", delete=False) as file:
                temporary = Path(file.name)
                file.write(data)
            temporary.replace(path)
        except OSError:
            pass
        finally:
            if temporary:
                with suppress(OSError):
                    temporary.unlink(missing_ok=True)

    def get(self, video_id: str) -> bytes | None:
        if not VIDEO_ID.fullmatch(video_id):
            return None
        path = self._root / f"{video_id}.jpg"
        if (cached := self._read(path)) is not None:
            return cached
        with self._slots:
            with self._lock:
                if (cached := self._read(path)) is not None:
                    return cached
                pending = self._pending.get(video_id)
                owner = pending is None
                if pending is None:
                    if self._missing.get(video_id, 0) > monotonic():
                        return None
                    pending = self._pending[video_id] = Future()
            if not owner:
                return pending.result()
            image = None
            try:
                data = self._download(video_id)
                if data is not None and _jpeg(data):
                    image = data
                return image
            finally:
                with self._lock:
                    if image is not None:
                        self._save(path, image)
                        self._missing.pop(video_id, None)
                    else:
                        if len(self._missing) >= CACHE_IMAGES:
                            self._missing.pop(next(iter(self._missing)))
                        self._missing[video_id] = monotonic() + 60
                    del self._pending[video_id]
                    pending.set_result(image)
