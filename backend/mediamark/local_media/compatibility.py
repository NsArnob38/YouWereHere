"""One owned offline VLC audio conversion; original assets/events stay unchanged."""

import hashlib
import os
import re
import shutil
import subprocess
import threading
import time
from pathlib import Path

from mediamark.connectors.local_files import file_key, validated_file
from mediamark.domain.playback import PlaybackError
from mediamark.local_media.formats import mkv_metadata, mp4_metadata

LIMIT = 8 * 1024**3
MARKER = "MediaMark generated audio compatibility cache v1\n"


def vlc_executable():
    for variable in ("ProgramFiles", "ProgramFiles(x86)"):
        root = os.environ.get(variable)
        if root:
            path = Path(root) / "VideoLAN/VLC/vlc.exe"
            if path.is_file() and not any(
                p.is_symlink() or p.is_junction() for p in [path, *path.parents]
            ):
                return path
    raise PlaybackError("audio_converter_missing", 409)


class VlcAudioConverter:
    def __call__(self, source: Path, output: Path, stopped: threading.Event):
        # No shell, user preferences, HTTP listener, password or separate player window.
        # Only the generated destination enters sout syntax; encode its quotes safely.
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
            f"--sout=#transcode{{acodec=mp4a,ab=192,channels=2,samplerate=48000}}:std{{access=file,mux=mp4,dst='{destination}'}}",
            source.as_uri(),
        ]
        process = subprocess.Popen(
            args,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            creationflags=subprocess.CREATE_NO_WINDOW,
        )
        deadline = time.monotonic() + 600
        try:
            while process.poll() is None:
                if stopped.wait(0.1) or time.monotonic() > deadline:
                    raise PlaybackError("audio_preparation_cancelled", 409)
                if (
                    sum(path.stat().st_size for path in output.parent.iterdir() if path.is_file())
                    > LIMIT
                    or shutil.disk_usage(output.parent).free < 128 * 1024**2
                ):
                    raise PlaybackError("audio_cache_full", 409)
            if process.returncode != 0:
                raise PlaybackError("audio_conversion_failed", 409)
        finally:
            if process.poll() is None:
                process.kill()
            process.wait(timeout=5)


class AudioCompatibility:
    def __init__(self, data_dir: Path, converter=None, check_converter=vlc_executable):
        self.root = data_dir / "audio-cache-v1"
        self.converter = converter or VlcAudioConverter()
        self.check_converter = check_converter
        self.lock, self.stop = threading.RLock(), threading.Event()
        self.processing = threading.Lock()
        self.job, self.thread = None, None
        self.jobs, self.owned = {}, set()
        self.segments = None
        try:
            self._initialize_cache()
            self.available = True
        except (OSError, PlaybackError, UnicodeError):
            self.available = False

    def _initialize_cache(self):
        self.root.mkdir(exist_ok=True)
        if any(p.is_symlink() or p.is_junction() for p in [self.root, *self.root.parents]):
            raise PlaybackError("audio_cache_unavailable", 409)
        marker = self.root / ".mediamark-cache"
        if marker.exists():
            # Older Windows builds used write_text's CRLF translation. Accept
            # only those exact legacy bytes or the canonical LF marker.
            known_markers = (MARKER.encode("utf-8"), MARKER.replace("\n", "\r\n").encode("utf-8"))
            if (
                marker.is_symlink()
                or not marker.is_file()
                or marker.stat().st_size not in {len(value) for value in known_markers}
                or marker.read_bytes() not in known_markers
            ):
                raise PlaybackError("audio_cache_unavailable", 409)
        elif next(self.root.iterdir(), None) is not None:
            raise PlaybackError("audio_cache_unavailable", 409)
        else:
            marker.write_bytes(MARKER.encode("utf-8"))
        # The database lease guarantees no other app owns these disposable files.
        for index, path in enumerate(self.root.iterdir()):
            if index > 512:
                raise PlaybackError("audio_cache_unavailable", 409)
            if (
                re.fullmatch(r"[0-9a-f]{64}\.(mp4|partial)", path.name)
                and path.is_file()
                and not path.is_symlink()
            ):
                path.unlink()

    def _identity(self, source):
        stat = source.stat()
        value = f"{file_key(str(source))}:{stat.st_size}:{stat.st_mtime_ns}"
        return hashlib.sha256(value.encode()).hexdigest()

    def prepare(self, source: Path):
        source = validated_file(str(source))
        key = self._identity(source)
        with self.lock:
            if self.stop.is_set():
                raise PlaybackError("audio_preparation_cancelled", 409)
            if key in self.jobs and self.jobs[key]["state"] in {"ready", "preparing"}:
                return self.status(source)
            if self.thread and self.thread.is_alive():
                raise PlaybackError("audio_preparation_busy", 409)
            try:
                codecs, duration = (
                    mkv_metadata(source) if source.suffix.lower() == ".mkv" else (set(), None)
                )
            except (ValueError, OSError, UnicodeError, IndexError):
                codecs, duration = set(), None
            unsupported = codecs & {"A_EAC3", "A_AC3", "A_DTS"}
            if not unsupported or "V_MPEG4/ISO/AVC" not in codecs:
                return {"state": "ready", "converted": False}
            if not self.available:
                raise PlaybackError("audio_cache_unavailable", 409)
            if len(self.jobs) >= 128:
                raise PlaybackError("audio_cache_full", 409)
            if (
                source.stat().st_size > LIMIT
                or shutil.disk_usage(self.root).free < source.stat().st_size + 256 * 1024**2
            ):
                raise PlaybackError("audio_cache_full", 409)
            if (
                sum(p.stat().st_size for p in self.root.iterdir() if p.is_file())
                + source.stat().st_size
                > LIMIT
            ):
                raise PlaybackError("audio_cache_full", 409)
            self.check_converter()  # Fail before publishing a job if VLC is missing.
            output = self.root / f"{key}.mp4"
            partial = self.root / f"{key}.partial"
            self.owned.update({output, partial})
            self.job = {"key": key, "state": "preparing", "converted": True, "path": output}
            job = self.job
            self.jobs[key] = job

            def run():
                try:
                    with self.processing:
                        if self.segments:
                            self.segments.clear_cached()
                        self.converter(source, partial, self.stop)
                    tracks, lengths = mp4_metadata(partial)
                    if not {b"avc1", b"mp4a"} <= tracks or not lengths or min(lengths) <= 0:
                        raise ValueError("invalid_conversion")
                    if duration and any(abs(length - duration) > 2 for length in lengths):
                        raise ValueError("invalid_conversion_duration")
                    if key != self._identity(validated_file(str(source))) or self.stop.is_set():
                        raise ValueError("source_changed")
                    partial.replace(output)
                    with self.lock:
                        job["state"] = "ready"
                except Exception:
                    with self.lock:
                        job["state"] = "failed"
                finally:
                    partial.unlink(missing_ok=True)

            self.thread = threading.Thread(target=run, name="mediamark-audio", daemon=True)
            self.thread.start()
            return self.status(source)

    def status(self, source):
        with self.lock:
            job = self.jobs.get(self._identity(source))
            if job:
                return {key: job[key] for key in ("state", "converted")}
            return {"state": "idle", "converted": False}

    def playback_file(self, source):
        with self.lock:
            status = self.status(source)
            if status["converted"]:
                if status["state"] != "ready":
                    raise PlaybackError("audio_not_ready", 409)
                return validated_file(str(self.jobs[self._identity(source)]["path"]))
            return source

    def begin_stream(self, source):
        if source.suffix.lower() != ".mkv":
            return {"streaming": False}
        try:
            codecs, duration = mkv_metadata(source)
        except (ValueError, OSError, UnicodeError, IndexError):
            return {"streaming": False}
        if not (codecs & {"A_EAC3", "A_AC3", "A_DTS"} and "V_MPEG4/ISO/AVC" in codecs and duration):
            return {"streaming": False}
        from mediamark.local_media.segments import PlaybackSegments

        with self.lock:
            if self.stop.is_set():
                raise PlaybackError("audio_preparation_cancelled", 409)
            if self.segments is None:
                self.segments = PlaybackSegments(
                    self.root.parent,
                    worker=self.processing,
                    cache_extra=lambda: sum(
                        p.stat().st_size for p in self.root.iterdir() if p.is_file()
                    ),
                )
            return self.segments.begin(source)

    def close(self):
        self.stop.set()
        if self.segments:
            self.segments.close()
        if self.thread:
            self.thread.join(timeout=8)
            if self.thread.is_alive():
                raise PlaybackError("audio_shutdown_timeout", 503)
        for path in self.owned:
            try:
                path.unlink(missing_ok=True)
            except OSError:
                pass  # A WebView may still hold the file; retry cleanup at startup.
