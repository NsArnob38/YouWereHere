"""Current-user Windows vault; no file, environment or command-line secret fallback."""

import ctypes
import sys
from ctypes import wintypes as w
from typing import Protocol

from mediamark.domain.playback import PlaybackError


class SecretStore(Protocol):
    def read(self, target: str) -> str | None: ...
    def write(self, target: str, password: str) -> None: ...
    def delete(self, target: str) -> None: ...


class Credential(ctypes.Structure):
    _fields_ = [
        ("Flags", w.DWORD),
        ("Type", w.DWORD),
        ("TargetName", w.LPWSTR),
        ("Comment", w.LPWSTR),
        ("LastWritten", w.FILETIME),
        ("CredentialBlobSize", w.DWORD),
        ("CredentialBlob", ctypes.POINTER(w.BYTE)),
        ("Persist", w.DWORD),
        ("AttributeCount", w.DWORD),
        ("Attributes", ctypes.c_void_p),
        ("TargetAlias", w.LPWSTR),
        ("UserName", w.LPWSTR),
    ]


class WindowsSecrets:
    def __init__(self, *, read_limit: int = 1024):
        self._read_limit = read_limit

    def _api(self):
        if sys.platform != "win32":
            raise PlaybackError("credential_store_unavailable", 503)
        api = ctypes.WinDLL("advapi32", use_last_error=True)
        api.CredWriteW.argtypes = [ctypes.POINTER(Credential), w.DWORD]
        api.CredWriteW.restype = w.BOOL
        api.CredReadW.argtypes = [
            w.LPCWSTR,
            w.DWORD,
            w.DWORD,
            ctypes.POINTER(ctypes.POINTER(Credential)),
        ]
        api.CredReadW.restype = w.BOOL
        api.CredDeleteW.argtypes = [w.LPCWSTR, w.DWORD, w.DWORD]
        api.CredDeleteW.restype = w.BOOL
        api.CredFree.argtypes = [ctypes.c_void_p]
        api.CredFree.restype = None
        return api

    def read(self, target: str) -> str | None:
        api = self._api()
        pointer = ctypes.POINTER(Credential)()
        if not api.CredReadW(target, 1, 0, ctypes.byref(pointer)):
            if ctypes.get_last_error() == 1168:
                return None
            raise PlaybackError("credential_store_unavailable", 503)
        try:
            row = pointer.contents
            if not 0 < row.CredentialBlobSize <= self._read_limit or row.CredentialBlobSize % 2:
                raise PlaybackError("credential_store_unavailable", 503)
            return ctypes.string_at(row.CredentialBlob, row.CredentialBlobSize).decode("utf-16-le")
        except UnicodeError:
            raise PlaybackError("credential_store_unavailable", 503) from None
        finally:
            api.CredFree(pointer)

    def write(self, target: str, password: str) -> None:
        api = self._api()
        blob = password.encode("utf-16-le")
        buffer = (w.BYTE * len(blob)).from_buffer_copy(blob)
        row = Credential(
            Type=1,
            TargetName=target,
            CredentialBlobSize=len(blob),
            CredentialBlob=buffer,
            Persist=2,
            UserName="MediaMark",
        )
        try:
            if not api.CredWriteW(ctypes.byref(row), 0):
                raise PlaybackError("credential_store_unavailable", 503)
        finally:
            ctypes.memset(buffer, 0, len(blob))

    def delete(self, target: str) -> None:
        api = self._api()
        if not api.CredDeleteW(target, 1, 0) and ctypes.get_last_error() != 1168:
            raise PlaybackError("credential_store_unavailable", 503)
