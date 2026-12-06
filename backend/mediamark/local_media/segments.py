"""Bounded, on-demand local compatibility fragments. No user player/config access."""

import hashlib
import math
import re
import shutil
import subprocess
import threading
import time
from pathlib import Path
from typing import Protocol
from uuid import uuid4

from mediamark.connectors.local_files import file_key, validated_file
from mediamark.domain.playback import PlaybackError
from mediamark.local_media.formats import mkv_metadata

SEGMENT_SECONDS = 2
MAX_FRAGMENT = 16 * 1024**2
MAX_CACHE = 8 * 1024**3
MARKER = b"MediaMark on-demand playback fragments v1\n"
GENERATED = re.compile(r"[0-9a-f]{32}-[0-9]{5}\.(ts|partial)")


def source_identity(source):
    stat = source.stat()
    return hashlib.sha256(
        f"{file_key(str(source))}:{stat.st_size}:{stat.st_mtime_ns}".encode()
    ).hexdigest()


def valid_transport(path):
    """Bounded PAT/PMT validation of our owned VLC output, not arbitrary media."""
    size = path.stat().st_size
    if size < 188 * 3 or size > MAX_FRAGMENT or size % 188:
        return False
    pmt, codecs = None, set()
    with path.open("rb") as stream:
        for _ in range(min(size // 188, 12000)):
            packet = stream.read(188)
            if len(packet) != 188 or packet[0] != 0x47:
                return False
            pid = ((packet[1] & 31) << 8) | packet[2]
            if not packet[1] & 0x40 or (packet[3] >> 4) & 3 not in (1, 3):
                continue
            offset = 4 + (1 + packet[4] if packet[3] & 0x20 else 0)
            if offset >= 188:
                continue
            offset += 1 + packet[offset]
            table = packet[offset:]
            if pid == 0 and len(table) >= 12 and table[0] == 0:
                pmt = ((table[10] & 31) << 8) | table[11]
            if pid == pmt and len(table) >= 16 and table[0] == 2:
                end = min(len(table), 3 + ((table[1] & 15) << 8 | table[2]) - 4)
                at = 12 + ((table[10] & 15) << 8 | table[11])
                while at + 5 <= end:
                    codecs.add(table[at])
                    at += 5 + ((table[at + 3] & 15) << 8 | table[at + 4])
    return {0x1B, 0x0F} <= codecs  # AVC and ADTS AAC.


class SegmentConverter(Protocol):
    def __call__(
        self, source: Path, output: Path, start: float, length: float, stopped: "StopSignal"
    ) -> None: ...


class StopSignal(Protocol):
    def is_set(self) -> bool: ...
    def wait(self, timeout: float) -> bool: ...


class RequestStop:
    """Cancel abandoned work without closing the playback stream itself."""

    def __init__(self, stream, request):
        self.stream, self.request = stream, request

    def is_set(self):
        return self.stream.is_set() or self.request.is_set()

    def wait(self, timeout):
        deadline = time.monotonic() + timeout
        while not self.is_set():
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                return False
            self.request.wait(min(remaining, 0.05))
        return True


class VlcSegmentConverter:
    def __call__(self, source, output, start, length, stopped):
        from mediamark.local_media.compatibility import vlc_executable

        destination = output.as_posix().replace("'", "\\'")
        args = [
            str(vlc_executable()),
            "--ignore-config",
            "--intf=dummy",
            "--extraintf=",
            "--no-one-instance",
            "--no-media-library",
            "--no-metadata-network-access",
            "--no-sub-autodetect-file",
            "--no-sout-spu",
            "--vout=dummy",
            "--aout=dummy",
            "--play-and-exit",
            f"--start-time={max(0, start - 0.5):.3f}",
            # Flush the mux/encoder tail, then trim owned PES to the section.
            f"--stop-time={start + length + 0.4:.3f}",
            "--sout=#transcode{vcodec=h264,vb=8000,venc=x264{preset=ultrafast,tune=zerolatency,keyint=1},"
            "acodec=mp4a,ab=192,channels=2,samplerate=48000}:std{access=file,mux=ts,dst='"
            + destination
            + "'}",
            source.as_uri(),
        ]
        process = subprocess.Popen(
            args,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            creationflags=subprocess.CREATE_NO_WINDOW,
        )
        deadline = time.monotonic() + 25
        try:
            while process.poll() is None:
                if stopped.wait(0.05) or time.monotonic() > deadline:
                    raise PlaybackError("stream_cancelled", 409)
                if output.exists() and output.stat().st_size > MAX_FRAGMENT:
                    raise PlaybackError("stream_fragment_limit", 409)
            if process.returncode:
                raise PlaybackError("stream_conversion_failed", 409)
            from mediamark.local_media.transport import align_transport

            if stopped.is_set() or not valid_transport(output):
                raise PlaybackError("invalid_stream_fragment", 409)
            output.write_bytes(align_transport(output.read_bytes(), start, length, min(start, 0.5)))
        finally:
            if process.poll() is None:
                process.kill()
            process.wait(timeout=5)


class PlaybackSegments:
    def __init__(
        self,
        data_dir: Path,
        converter: SegmentConverter | None = None,
        worker=None,
        cache_extra=lambda: 0,
    ):
        self.root = data_dir / "playback-fragments-v1"
        self.converter = converter or VlcSegmentConverter()
        self.lock, self.worker = threading.RLock(), worker or threading.Lock()
        self.cache_extra = cache_extra
        self.profiles, self.closed = {}, False
        self.root.mkdir(exist_ok=True)
        if any(p.is_symlink() or p.is_junction() for p in [self.root, *self.root.parents]):
            raise PlaybackError("stream_cache_unavailable", 409)
        marker = self.root / ".mediamark-cache"
        if marker.exists():
            if (
                marker.is_symlink()
                or marker.stat().st_size != len(MARKER)
                or marker.read_bytes() != MARKER
            ):
                raise PlaybackError("stream_cache_unavailable", 409)
        elif next(self.root.iterdir(), None) is None:
            marker.write_bytes(MARKER)
        else:
            raise PlaybackError("stream_cache_unavailable", 409)
        self._files(clean=True)

    def _files(self, clean=False):
        values = []
        for i, path in enumerate(self.root.iterdir()):
            if i >= 512:
                raise PlaybackError("stream_cache_limit", 409)
            if GENERATED.fullmatch(path.name) and path.is_file() and not path.is_symlink():
                if clean:
                    path.unlink(missing_ok=True)
                else:
                    values.append(path)
        return values

    def begin(self, source):
        source = validated_file(str(source))
        try:
            codecs, duration = (
                mkv_metadata(source) if source.suffix.lower() == ".mkv" else (set(), None)
            )
        except (ValueError, OSError, UnicodeError, IndexError):
            return {"streaming": False}
        if not (
            codecs & {"A_EAC3", "A_AC3", "A_DTS"}
            and "V_MPEG4/ISO/AVC" in codecs
            and duration
            and 0 < duration <= 86400
        ):
            return {"streaming": False}
        from mediamark.local_media.compatibility import vlc_executable

        if isinstance(self.converter, VlcSegmentConverter):
            vlc_executable()
        with self.lock:
            for old in [key for key, value in self.profiles.items() if value[2].is_set()]:
                del self.profiles[old]
            if self.closed or len(self.profiles) >= 128 or source.stat().st_size > MAX_CACHE:
                raise PlaybackError("stream_cache_limit", 409)
            identity = str(uuid4())
            self.profiles[identity] = (
                source_identity(source),
                duration,
                threading.Event(),
                file_key(str(source)),
            )
            return {"streaming": True, "stream_id": identity, "duration_ms": round(duration * 1000)}

    def profile(self, source, identity):
        value = self.profiles.get(identity)
        if self.closed or value is None or value[2].is_set() or value[0] != source_identity(source):
            raise PlaybackError("stream_closed", 409)
        return value

    def manifest(self, source: Path, identity: str) -> str:
        with self.lock:
            _, duration, _, _ = self.profile(source, identity)
            rows = [
                "#EXTM3U",
                "#EXT-X-VERSION:3",
                f"#EXT-X-TARGETDURATION:{SEGMENT_SECONDS}",
                "#EXT-X-MEDIA-SEQUENCE:0",
                "#EXT-X-PLAYLIST-TYPE:VOD",
            ]
            for index in range(math.ceil(duration / SEGMENT_SECONDS)):
                rows.extend(
                    [
                        f"#EXTINF:{min(SEGMENT_SECONDS, duration - index * SEGMENT_SECONDS):.6f},",
                        f"segment/{index}.ts",
                    ]
                )
            return "\n".join([*rows, "#EXT-X-ENDLIST", ""])

    def segment(self, source: Path, identity: str, index: int, cancelled=None) -> bytes:
        if type(index) is not int or not 0 <= index < 86400 // SEGMENT_SECONDS:
            raise PlaybackError("invalid_stream_segment", 422)
        cancelled = cancelled if cancelled is not None else threading.Event()
        deadline = time.monotonic() + 5
        while True:
            if cancelled.is_set():
                raise PlaybackError("stream_cancelled", 409)
            if self.worker.acquire(timeout=0.05):
                break
            if time.monotonic() >= deadline:
                raise PlaybackError("stream_busy", 503)
        partial, started = None, False
        try:
            with self.lock:
                _, duration, stopped, _ = self.profile(source, identity)
                stopped = RequestStop(stopped, cancelled)
                if stopped.is_set():
                    raise PlaybackError("stream_cancelled", 409)
                start = index * SEGMENT_SECONDS
                if start >= duration:
                    raise PlaybackError("invalid_stream_segment", 422)
                stem = f"{identity.replace('-', '')}-{index:05d}"
                output, partial = self.root / f"{stem}.ts", self.root / f"{stem}.partial"
                if output.exists():
                    if output.is_symlink() or not valid_transport(output):
                        raise PlaybackError("stream_cache_unavailable", 409)
                    return output.read_bytes()
                if partial.exists() or partial.is_symlink():
                    raise PlaybackError("stream_cache_unavailable", 409)
                files = sorted(self._files(), key=lambda p: p.stat().st_mtime_ns)
                while files and (
                    len(files) >= 128
                    or sum(p.stat().st_size for p in files) + self.cache_extra()
                    > MAX_CACHE - MAX_FRAGMENT
                ):
                    files.pop(0).unlink()
                if (
                    sum(p.stat().st_size for p in files) + self.cache_extra()
                    > MAX_CACHE - MAX_FRAGMENT
                ):
                    raise PlaybackError("stream_cache_limit", 409)
                if shutil.disk_usage(self.root).free < MAX_FRAGMENT * 2:
                    raise PlaybackError("stream_cache_limit", 409)
            started = True
            self.converter(source, partial, start, min(SEGMENT_SECONDS, duration - start), stopped)
            if not valid_transport(partial):
                raise PlaybackError("invalid_stream_fragment", 409)
            with self.lock:
                self.profile(source, identity)
                if stopped.is_set():
                    raise PlaybackError("stream_cancelled", 409)
                partial.replace(output)
                return output.read_bytes()
        finally:
            try:
                if partial and started:
                    partial.unlink(missing_ok=True)
            finally:
                self.worker.release()

    def cancel(self, source, identity):
        with self.lock:
            value = self.profiles.get(identity)
            if value:
                if value[3] != file_key(str(source)):
                    raise PlaybackError("stream_closed", 409)
                value[2].set()
        if not self.worker.acquire(timeout=8):
            raise PlaybackError("stream_shutdown_timeout", 503)
        self.worker.release()

    def close(self):
        with self.lock:
            self.closed = True
            for value in self.profiles.values():
                value[2].set()
        if not self.worker.acquire(timeout=8):
            raise PlaybackError("stream_shutdown_timeout", 503)
        try:
            self._files(clean=True)
        finally:
            self.worker.release()

    def clear_cached(self):
        # Caller owns the shared processing lock: no fragment is being written.
        with self.lock:
            self._files(clean=True)
