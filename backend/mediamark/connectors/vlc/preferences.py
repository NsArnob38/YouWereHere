"""Explicit one-time normal-launch configuration. Never change VLC's password."""

import ctypes
import os
import re
import sys
from ctypes import wintypes as w
from pathlib import Path
from uuid import uuid4

from mediamark.domain.playback import PlaybackError


def vlc_running() -> bool:
    if sys.platform != "win32":
        raise PlaybackError("automatic_setup_unavailable", 503)

    class Entry(ctypes.Structure):
        _fields_ = [
            ("size", w.DWORD),
            ("usage", w.DWORD),
            ("pid", w.DWORD),
            ("heap", ctypes.c_size_t),
            ("module", w.DWORD),
            ("threads", w.DWORD),
            ("parent", w.DWORD),
            ("priority", w.LONG),
            ("flags", w.DWORD),
            ("exe", w.WCHAR * 260),
        ]

    api = ctypes.WinDLL("kernel32", use_last_error=True)
    api.CreateToolhelp32Snapshot.argtypes = [w.DWORD, w.DWORD]
    api.CreateToolhelp32Snapshot.restype = w.HANDLE
    api.Process32FirstW.argtypes = [w.HANDLE, ctypes.POINTER(Entry)]
    api.Process32FirstW.restype = w.BOOL
    api.Process32NextW.argtypes = [w.HANDLE, ctypes.POINTER(Entry)]
    api.Process32NextW.restype = w.BOOL
    api.CloseHandle.argtypes = [w.HANDLE]
    api.CloseHandle.restype = w.BOOL
    handle = api.CreateToolhelp32Snapshot(2, 0)
    if handle == ctypes.c_void_p(-1).value:
        raise PlaybackError("automatic_setup_unavailable", 503)
    try:
        entry = Entry(size=ctypes.sizeof(Entry))
        valid = api.Process32FirstW(handle, ctypes.byref(entry))
        if not valid:
            raise PlaybackError("automatic_setup_unavailable", 503)
        while valid:
            if entry.exe.lower() == "vlc.exe":
                return True
            valid = api.Process32NextW(handle, ctypes.byref(entry))
        if ctypes.get_last_error() != 18:  # ERROR_NO_MORE_FILES
            raise PlaybackError("automatic_setup_unavailable", 503)
        return False
    finally:
        api.CloseHandle(handle)


def atomic_write(path: Path, content: bytes):
    temporary = path.with_name(f".{path.name}.{uuid4().hex}.tmp")
    try:
        with temporary.open("xb") as stream:
            stream.write(content)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, path)
    finally:
        temporary.unlink(missing_ok=True)


class VlcPreferences:
    def __init__(self, path: Path | None = None, running=vlc_running):
        self.path = path
        self.running = running

    def configure(self, port: int, password: str):
        """Called only by explicit setup action while VLC is fully closed."""
        try:
            path = self.path
            if path is None:
                appdata = os.environ.get("APPDATA")
                if not appdata:
                    raise PlaybackError("vlc_preferences_unavailable", 409)
                path = Path(appdata) / "vlc" / "vlcrc"
            if (
                not path.is_absolute()
                or str(path).startswith("\\\\")
                or any(p.is_symlink() or p.is_junction() for p in [path, *path.parents])
            ):
                raise PlaybackError("vlc_preferences_unavailable", 409)
            if self.running():
                raise PlaybackError("close_vlc_for_setup", 409)
            if not path.is_file() or path.stat().st_size > 2 * 1024 * 1024:
                raise PlaybackError("vlc_preferences_unavailable", 409)
            original = path.read_bytes()
            text = original.decode("utf-8-sig")
            values = {}
            for line in text.splitlines():
                match = re.fullmatch(r"(extraintf|http-host|http-port|http-password)=(.*)", line)
                if match:
                    if match[1] in values:
                        raise PlaybackError("vlc_preferences_ambiguous", 409)
                    values[match[1]] = match[2]
            if not values.get("http-password") or values["http-password"] != password:
                raise PlaybackError("vlc_password_setup_required", 409)
            interfaces = values.get("extraintf", "").split(":")
            interfaces = [part for part in interfaces if part]
            if "http" not in interfaces:
                interfaces.append("http")
            changed = {
                "extraintf": ":".join(interfaces),
                "http-host": "127.0.0.1",
                "http-port": str(port),
            }
            newline = "\r\n" if "\r\n" in text else "\n"
            lines = [
                line
                for line in text.splitlines()
                if not any(line.startswith(key + "=") for key in changed)
            ]
            lines.extend(f"{key}={value}" for key, value in changed.items())
            updated = (newline.join(lines) + newline).encode("utf-8")
            if original.startswith(b"\xef\xbb\xbf"):
                updated = b"\xef\xbb\xbf" + updated
            # Recheck before replacement; VLC can rewrite preferences when exiting.
            if self.running() or path.read_bytes() != original:
                raise PlaybackError("close_vlc_for_setup", 409)
            atomic_write(path, updated)
        except (OSError, UnicodeError):
            raise PlaybackError("vlc_preferences_unavailable", 409) from None
