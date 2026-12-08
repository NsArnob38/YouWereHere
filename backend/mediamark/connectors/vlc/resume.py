"""User-initiated local-file control, separate from observation/domain rules."""

import ctypes
import os
import re
import stat
import subprocess
import time
from pathlib import Path, PureWindowsPath
from threading import Event
from typing import Protocol

from mediamark.connectors.vlc.listener import VlcError
from mediamark.connectors.vlc.transport import Observation, asset_key
from mediamark.domain.playback import PlaybackError
from mediamark.ingestion.ports import ResumeTarget


class ControlPort(Protocol):
    def read(self) -> Observation: ...
    def command(self, command: str, pid: int, **parameters) -> None: ...


def local_uri(target: ResumeTarget) -> str:
    path = target.file_path
    if (
        target.source not in {"vlc", "mediamark"}
        or path is None
        or not re.match(r"^[A-Za-z]:\\", path)
        or len(path) > 32768
        or ":" in path[2:]
        or any(ord(char) < 32 for char in path)
    ):
        raise PlaybackError("resume_path_unavailable", 409)
    pure = PureWindowsPath(path)
    api = ctypes.WinDLL("kernel32", use_last_error=True)
    api.GetDriveTypeW.argtypes = [ctypes.c_wchar_p]
    api.GetDriveTypeW.restype = ctypes.c_uint
    if api.GetDriveTypeW(pure.anchor) == 4:  # Mapped network drives are not local files.
        raise PlaybackError("resume_path_unavailable", 409)
    for part in pure.parts[1:]:
        if (
            part in {".", ".."}
            or part.endswith((".", " "))
            or re.fullmatch(r"(?i)(CON|PRN|AUX|NUL|COM[1-9]|LPT[1-9])(\..*)?", part)
        ):
            raise PlaybackError("resume_path_unavailable", 409)
    uri = Path(path).as_uri()
    if asset_key(uri) != target.source_key:
        raise PlaybackError("resume_path_unavailable", 409)
    try:
        actual = Path(path)
        if any(item.is_symlink() or item.is_junction() for item in [actual, *actual.parents]):
            raise PlaybackError("resume_path_unavailable", 409)
        if not stat.S_ISREG(actual.stat().st_mode):
            raise PlaybackError("resume_file_missing", 409)
        with actual.open("rb"):
            pass
    except FileNotFoundError:
        raise PlaybackError("resume_file_missing", 409) from None
    except OSError:
        raise PlaybackError("resume_file_unavailable", 409) from None
    if target.position_ms is None:
        raise PlaybackError("resume_position_unavailable", 409)
    return uri


def launch_vlc():
    # Launch the configured standard profile with NO secret or media arguments.
    for variable in ("ProgramFiles", "ProgramFiles(x86)"):
        root = os.environ.get(variable)
        if not root:
            continue
        executable = Path(root) / "VideoLAN" / "VLC" / "vlc.exe"
        if executable.is_file() and not any(
            item.is_symlink() or item.is_junction() for item in [executable, *executable.parents]
        ):
            try:
                subprocess.Popen(
                    [str(executable)],
                    stdin=subprocess.DEVNULL,
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                    creationflags=subprocess.CREATE_NO_WINDOW
                    | subprocess.CREATE_BREAKAWAY_FROM_JOB,
                )
                return
            except OSError:
                break
    raise PlaybackError("vlc_launch_unavailable", 409)


class VlcResume:
    def __init__(self, *, clock=time.monotonic, interval=0.1, timeout=12.0):
        self.clock, self.interval, self.timeout = clock, interval, timeout

    def run(self, player: ControlPort, target: ResumeTarget, uri: str, stopped: Event, launch=None):
        deadline = self.clock() + self.timeout

        def check():
            if stopped.is_set():
                raise VlcError("resume_cancelled")
            if self.clock() >= deadline:
                raise VlcError("resume_unverified")

        def observe():
            check()
            return player.read()

        def wait_for(predicate):
            while True:
                check()
                try:
                    value = observe()
                    if predicate(value):
                        return value
                except VlcError as error:
                    if error.code not in {
                        "vlc_unavailable",
                        "observation_changed",
                        "current_item_unavailable",
                    }:
                        raise
                stopped.wait(self.interval)

        try:
            initial = observe()  # Version/owner/loopback verified before any control.
        except VlcError as error:
            if error.code != "vlc_unavailable" or launch is None:
                raise
            check()
            launch()
            initial = wait_for(lambda _: True)
        pid = initial.process_id

        def command(name, **parameters):
            check()
            player.command(name, pid, **parameters)

        def same(value):
            if value.process_id != pid:
                raise VlcError("player_changed")
            return value.key == target.source_key

        if initial.key != target.source_key:
            command("in_play", input=uri)
            wait_for(same)
        command("pl_forcepause")
        paused = wait_for(lambda value: same(value) and value.state == "paused")
        if paused.duration_ms is not None and target.position_ms >= paused.duration_ms:
            raise VlcError("resume_position_out_of_range")
        # VLC's documented seek unit is integer seconds, not milliseconds.
        command("seek", val=str(target.position_ms // 1000))
        verified = wait_for(
            lambda value: (
                same(value)
                and value.state == "paused"
                and value.position_ms is not None
                and abs(value.position_ms - target.position_ms) <= 2000
            )
        )
        command("pl_forceresume")
        resumed_at = self.clock()
        wait_for(
            lambda value: (
                same(value)
                and value.state == "playing"
                and value.position_ms is not None
                and target.position_ms - 2000
                <= value.position_ms
                <= target.position_ms
                + 2000
                + (self.clock() - resumed_at) * 1000 * max(1.0, value.rate)
            )
        )
        return {"status": "resumed", "verified_position_ms": verified.position_ms}
