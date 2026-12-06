"""Developer-only Windows embedding and bookmark probe. Uses an isolated data root."""

import argparse
import ctypes as c
import json
import os
import tempfile
import time
from contextlib import ExitStack, contextmanager
from ctypes import wintypes
from datetime import UTC, datetime
from pathlib import Path
from uuid import uuid4

from mediamark.connectors.local_files import validated_file
from mediamark.db.database import Database
from mediamark.ingestion.service import IntakeService
from mediamark.local_media.contracts import ImportFiles, ObservationBody
from mediamark.local_media.service import LocalMediaService

PLAYING = 3
PAUSED = 4


class MediaStats(c.Structure):
    # libvlc_media_stats_t, VideoLAN 3.0 ABI. Field order and types are significant.
    _fields_ = [
        ("read_bytes", c.c_int),
        ("input_bitrate", c.c_float),
        ("demux_bytes", c.c_int),
        ("demux_bitrate", c.c_float),
        ("corrupted", c.c_int),
        ("discontinuity", c.c_int),
        ("decoded_video", c.c_int),
        ("decoded_audio", c.c_int),
        ("displayed", c.c_int),
        ("lost_video", c.c_int),
        ("played_audio", c.c_int),
        ("lost_audio", c.c_int),
        ("sent_packets", c.c_int),
        ("sent_bytes", c.c_int),
        ("send_bitrate", c.c_float),
    ]


def require(condition, message):
    if not condition:
        raise RuntimeError(message)


class LibVlc:
    def __init__(self, directory):
        self.dll = c.CDLL(str(directory / "libvlc.dll"))
        ptr = c.c_void_p
        self.bind("get_version", c.c_char_p)
        self.bind("new", ptr, c.c_int, c.POINTER(c.c_char_p))
        self.bind("release", None, ptr)
        self.bind("media_new_path", ptr, ptr, c.c_char_p)
        self.bind("media_release", None, ptr)
        self.bind("media_get_stats", c.c_bool, ptr, c.POINTER(MediaStats))
        self.bind("media_player_new_from_media", ptr, ptr)
        self.bind("media_player_release", None, ptr)
        self.bind("media_player_set_hwnd", None, ptr, ptr)
        self.bind("media_player_get_hwnd", ptr, ptr)
        self.bind("media_player_play", c.c_int, ptr)
        self.bind("media_player_stop", None, ptr)
        self.bind("media_player_get_state", c.c_int, ptr)
        self.bind("media_player_get_time", c.c_int64, ptr)
        self.bind("media_player_get_length", c.c_int64, ptr)
        self.bind("media_player_set_time", None, ptr, c.c_int64)
        self.bind("media_player_set_pause", None, ptr, c.c_int)
        self.bind("media_player_set_rate", c.c_int, ptr, c.c_float)
        self.bind("media_player_get_rate", c.c_float, ptr)
        self.bind(
            "video_get_size",
            c.c_int,
            ptr,
            c.c_uint,
            c.POINTER(c.c_uint),
            c.POINTER(c.c_uint),
        )
        self.bind("audio_set_volume", c.c_int, ptr, c.c_int)
        self.version = self.dll.libvlc_get_version().decode().split()[0]
        require(self.version.startswith("3.0."), "This probe uses the libVLC 3.0 ABI.")
        self.options = [
            b"--ignore-config",
            b"--no-metadata-network-access",
            b"--no-video-title-show",
            b"--no-sub-autodetect-file",
            b"--no-spu",
            b"--no-osd",
            b"--quiet",
        ]

    def bind(self, name, result, *args):
        function = getattr(self.dll, "libvlc_" + name)
        function.argtypes = args
        function.restype = result

    def call(self, name, *args):
        return getattr(self.dll, "libvlc_" + name)(*args)

    @contextmanager
    def player(self, source, hwnd):
        with ExitStack() as stack:
            argv = (c.c_char_p * len(self.options))(*self.options)
            instance = self.call("new", len(argv), argv)
            require(instance, "libVLC could not initialize.")
            stack.callback(self.call, "release", instance)
            media = self.call("media_new_path", instance, str(source).encode("utf-8"))
            require(media, "The local source could not be opened.")
            stack.callback(self.call, "media_release", media)
            player = self.call("media_player_new_from_media", media)
            require(player, "libVLC could not create a player.")
            stack.callback(self.call, "media_player_release", player)
            stack.callback(self.call, "media_player_stop", player)
            self.call("media_player_set_hwnd", player, hwnd)
            require(
                self.call("media_player_get_hwnd", player) == hwnd,
                "Video host was not attached.",
            )
            yield player, media

    def stats(self, media):
        stats = MediaStats()
        self.call("media_get_stats", media, c.byref(stats))
        return stats


def wait_for(window, check, label, seconds=8):
    deadline = time.monotonic() + seconds
    while time.monotonic() < deadline:
        window.update()
        require(not window.probe_cancelled, "The diagnostic window was closed.")
        value = check()
        if value:
            return value
        time.sleep(0.01)
    raise RuntimeError(f"Timed out waiting for {label}.")


def seek(engine, player, media, window, target, tolerance=1200):
    old_frames = engine.stats(media).displayed
    start = time.monotonic()
    engine.call("media_player_set_time", player, target)

    def observed():
        position = engine.call("media_player_get_time", player)
        return (
            abs(position - target) <= tolerance
            and engine.stats(media).displayed > old_frames
        )

    wait_for(window, observed, "a frame at the seek target")
    return round((time.monotonic() - start) * 1000)


def observe(service, engine, player, session, kind, sequence, started):
    position = engine.call("media_player_get_time", player)
    duration = engine.call("media_player_get_length", player)
    state = engine.call("media_player_get_state", player)
    require(
        state in (PLAYING, PAUSED) and 0 <= position <= duration,
        "Invalid native observation.",
    )
    body = ObservationBody(
        event_id=str(uuid4()),
        sequence=sequence,
        elapsed_ms=int((time.monotonic() - started) * 1000) if sequence else 0,
        kind=kind,
        state="playing" if state == PLAYING else "paused",
        position_ms=position,
        duration_ms=duration,
        rate=float(engine.call("media_player_get_rate", player)),
    )
    require(
        service.observe(session, body)["status"] == "accepted",
        "Observation was not saved.",
    )
    return position


def run(source, directory):
    import tkinter as tk

    user32 = c.WinDLL("user32", use_last_error=True)
    user32.GetWindowLongW.argtypes = [wintypes.HWND, c.c_int]
    user32.GetWindowLongW.restype = c.c_long
    user32.SetWindowLongW.argtypes = [wintypes.HWND, c.c_int, c.c_long]
    user32.SetWindowLongW.restype = c.c_long
    user32.GetWindow.argtypes = [wintypes.HWND, c.c_uint]
    user32.GetWindow.restype = wintypes.HWND
    window = tk.Tk()
    window.probe_cancelled = False
    window.protocol(
        "WM_DELETE_WINDOW", lambda: setattr(window, "probe_cancelled", True)
    )
    window.title("MediaMark · native playback prototype")
    window.geometry("840x520")
    label = tk.Label(
        window, text="MediaMark  /  Native playback test", anchor="w", padx=14, pady=10
    )
    label.pack(fill="x")
    host = tk.Frame(window, background="black")
    host.pack(expand=True, fill="both")
    window.update()
    hwnd = host.winfo_id()
    user32.SetWindowLongW(hwnd, -16, user32.GetWindowLongW(hwnd, -16) | 0x02000000)
    require(
        user32.GetWindowLongW(hwnd, -16) & 0x02000000,
        "Video host does not clip child windows.",
    )
    try:
        with (
            os.add_dll_directory(str(directory)),
            tempfile.TemporaryDirectory(prefix="mediamark-libvlc-probe-") as temporary,
        ):
            engine = LibVlc(directory)
            result = exercise(
                source, engine, window, label, hwnd, user32, Path(temporary) / "data"
            )
            return {"libvlc_version": engine.version, **result}
    finally:
        window.destroy()


def exercise(source, engine, window, label, hwnd, user32, root):
    def service(database):
        clock = lambda: (
            datetime.now(UTC).isoformat(timespec="milliseconds").replace("+00:00", "Z")
        )
        intake = IntakeService(database.uow, clock, lambda: str(uuid4()))
        return LocalMediaService(intake, database.uow)

    with Database(root) as database:
        local = service(database)
        imported = local.import_files(
            ImportFiles(
                kind="movie",
                files=[{"path": str(source), "title": "Native playback probe"}],
            )
        )
        asset = imported["items"][0]["id"]
        session = local.start(asset)["session_id"]
        started = time.monotonic()
        with engine.player(source, hwnd) as (player, media):
            require(
                engine.call("media_player_play", player) == 0,
                "Native playback failed to start.",
            )

            def playing():
                stats = engine.stats(media)
                return stats.displayed > 0 and stats.played_audio > 0

            wait_for(window, playing, "rendered video and audio output")
            first_ms = round((time.monotonic() - started) * 1000)
            require(
                user32.GetWindow(hwnd, 5),
                "libVLC did not create an embedded child window.",
            )
            engine.call("audio_set_volume", player, 18)
            width, height = c.c_uint(), c.c_uint()
            require(
                engine.call(
                    "video_get_size", player, 0, c.byref(width), c.byref(height)
                )
                == 0,
                "Native video dimensions are unavailable.",
            )
            duration = engine.call("media_player_get_length", player)
            require(duration >= 60_000, "Use a test clip at least 60 seconds long.")
            observe(local, engine, player, session, "play", 0, started)
            first_target = 420_000 if duration >= 900_000 else duration // 4
            jumps = [
                first_target,
                first_target + 10_000,
                duration // 2,
                duration * 3 // 4,
            ]
            seek_times = []
            for sequence, target in enumerate(jumps, 1):
                label.config(
                    text=f"MediaMark  /  Testing seek {sequence} of {len(jumps)}"
                )
                seek_times.append(seek(engine, player, media, window, target))
                observe(local, engine, player, session, "seek", sequence, started)

            label.config(text="MediaMark  /  Testing 2× playback")
            require(
                engine.call("media_player_set_rate", player, 2) == 0,
                "2× rate was rejected.",
            )
            before = engine.stats(media)
            start = time.monotonic()
            position = engine.call("media_player_get_time", player)
            wait_for(window, lambda: time.monotonic() - start >= 4, "2× sample")
            wall = round((time.monotonic() - start) * 1000)
            advanced = engine.call("media_player_get_time", player) - position
            after = engine.stats(media)
            require(advanced >= wall * 1.7, "Playback clock fell behind at 2×.")
            require(
                after.displayed > before.displayed
                and after.played_audio > before.played_audio,
                "Video and audio output did not both advance at 2×.",
            )
            engine.call("media_player_set_pause", player, 1)
            wait_for(
                window,
                lambda: engine.call("media_player_get_state", player) == PAUSED,
                "pause",
            )
            bookmark = observe(
                local, engine, player, session, "pause", len(jumps) + 1, started
            )
            local.close(session)

    with Database(root) as database:
        local = service(database)
        restored = local.start(asset)
        require(
            restored["position_ms"] == bookmark,
            "The persisted bookmark did not survive reopen.",
        )
        label.config(text="MediaMark  /  Reopening the saved position")
        with engine.player(source, hwnd) as (player, media):
            require(
                engine.call("media_player_play", player) == 0, "Reopen failed to start."
            )
            wait_for(
                window,
                lambda: engine.stats(media).displayed > 0,
                "first frame after reopen",
            )
            restore_ms = seek(engine, player, media, window, bookmark)
            engine.call("media_player_set_pause", player, 1)
            wait_for(
                window,
                lambda: engine.call("media_player_get_state", player) == PAUSED,
                "restored pause",
            )
            error = abs(engine.call("media_player_get_time", player) - bookmark)
            require(
                error <= 1200, "Restored paused position differs from the bookmark."
            )
            local.close(restored["session_id"])
    return {
        "first_video_and_audio_ms": first_ms,
        "video_size": [width.value, height.value],
        "seek_targets_ms": jumps,
        "seek_to_frame_ms": seek_times,
        "rate_test_wall_ms": wall,
        "rate_test_advanced_ms": advanced,
        "rate_test_frames": after.displayed - before.displayed,
        "rate_test_audio_buffers": after.played_audio - before.played_audio,
        "saved_bookmark_ms": bookmark,
        "restore_to_frame_ms": restore_ms,
        "restore_error_ms": error,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--vlc-dir",
        type=Path,
        required=True,
        help="Trusted unpacked x64 VideoLAN runtime.",
    )
    parser.add_argument(
        "--media",
        type=Path,
        required=True,
        help="Explicitly selected local diagnostic file.",
    )
    args = parser.parse_args()
    try:
        require(
            os.name == "nt" and c.sizeof(c.c_void_p) == 8, "Use 64-bit Windows Python."
        )
        source = validated_file(str(args.media.absolute()))
        directory = args.vlc_dir.resolve(strict=True)
        print(json.dumps(run(source, directory), indent=2))
    except RuntimeError as error:
        parser.exit(1, f"Native probe failed. {error}\n")
    except (OSError, ValueError):
        parser.exit(1, "Native probe failed to load the selected runtime or media.\n")


if __name__ == "__main__":
    main()
