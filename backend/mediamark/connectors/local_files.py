"""Shared Windows local-file identity/validation for the two actual local players."""

import ctypes
import hashlib
import ntpath
import re
import stat
from pathlib import Path, PureWindowsPath

from mediamark.domain.playback import PlaybackError

MEDIA_EXTENSIONS = {
    ".mp4",
    ".m4v",
    ".webm",
    ".mkv",
    ".mov",
    ".avi",
    ".mp3",
    ".m4a",
    ".wav",
    ".ogg",
    ".flac",
}


def file_key(path: str) -> str:
    return hashlib.sha256(ntpath.normcase(ntpath.normpath(path)).encode("utf-8")).hexdigest()


def validated_file(path: str, expected_key: str | None = None) -> Path:
    if (
        not isinstance(path, str)
        or not re.match(r"^[A-Za-z]:\\", path)
        or len(path) > 32768
        or ":" in path[2:]
        or any(ord(char) < 32 for char in path)
    ):
        raise PlaybackError("local_path_unavailable", 409)
    pure = PureWindowsPath(path)
    for part in pure.parts[1:]:
        if (
            part in {".", ".."}
            or part.endswith((".", " "))
            or re.fullmatch(r"(?i)(CON|PRN|AUX|NUL|COM[1-9]|LPT[1-9])(\..*)?", part)
        ):
            raise PlaybackError("local_path_unavailable", 409)
    if expected_key is not None and file_key(path) != expected_key:
        raise PlaybackError("local_path_unavailable", 409)
    api = ctypes.WinDLL("kernel32", use_last_error=True)
    api.GetDriveTypeW.argtypes, api.GetDriveTypeW.restype = [ctypes.c_wchar_p], ctypes.c_uint
    if api.GetDriveTypeW(pure.anchor) == 4:
        raise PlaybackError("local_path_unavailable", 409)
    try:
        actual = Path(path)
        if any(item.is_symlink() or item.is_junction() for item in [actual, *actual.parents]):
            raise PlaybackError("local_path_unavailable", 409)
        if not stat.S_ISREG(actual.stat().st_mode):
            raise PlaybackError("local_file_missing", 409)
        with actual.open("rb"):
            pass
        return actual
    except FileNotFoundError:
        raise PlaybackError("local_file_missing", 409) from None
    except OSError:
        raise PlaybackError("local_file_unavailable", 409) from None
