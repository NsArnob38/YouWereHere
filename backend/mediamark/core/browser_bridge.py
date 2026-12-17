"""Current-user Chrome registration and a bounded, local discovery response."""

import ctypes
import json
import os
import re
import sys
from ctypes import wintypes
from hashlib import sha256
from pathlib import Path
from typing import BinaryIO

from mediamark.connectors.vlc.credentials import SecretStore, WindowsSecrets
from mediamark.domain.playback import PlaybackError

HOST = "io.mediamark.youtube"
KEY = rf"Software\Google\Chrome\NativeMessagingHosts\{HOST}"
VAULT = "MediaMark/Chrome/YouTube/runtime-v1"
EXTENSION = re.compile(r"[a-p]{32}")
MAX_FRAME = 4096
BROWSER_VAULT_BYTES = 2048


def browser_secrets() -> WindowsSecrets:
    return WindowsSecrets(read_limit=BROWSER_VAULT_BYTES)


def windows_unpacked_extension_id(path: Path) -> str:
    # Chromium hashes the UTF-16 Windows path, normalizing only the drive letter.
    value = str(path)
    if len(value) >= 2 and value[1] == ":":
        value = value[0].upper() + value[1:]
    digest = sha256(value.encode("utf-16-le")).hexdigest()[:32]
    return digest.translate(str.maketrans("0123456789abcdef", "abcdefghijklmnop"))


def process_birth(pid: int) -> int | None:
    if sys.platform != "win32":
        return None
    kernel = ctypes.WinDLL("kernel32")
    kernel.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
    kernel.OpenProcess.restype = wintypes.HANDLE
    kernel.GetProcessTimes.argtypes = [wintypes.HANDLE] + [ctypes.POINTER(wintypes.FILETIME)] * 4
    kernel.GetProcessTimes.restype = wintypes.BOOL
    kernel.CloseHandle.argtypes = [wintypes.HANDLE]
    handle = kernel.OpenProcess(0x1000, False, pid)
    if not handle:
        return None
    times = [wintypes.FILETIME() for _ in range(4)]
    try:
        if not kernel.GetProcessTimes(handle, *[ctypes.byref(value) for value in times]):
            return None
        return (times[0].dwHighDateTime << 32) | times[0].dwLowDateTime
    finally:
        kernel.CloseHandle(handle)


class ChromeBridge:
    def __init__(self, root: Path, executable: Path, secrets: SecretStore):
        self.manifest = root / "youtube-native-host.json"
        self.disabled = root / "youtube-connection-disabled"
        self.executable = executable
        self.secrets = secrets
        self.published = False

    def bundled_extension(self) -> str | None:
        folder = self.executable.parent / "youtube-extension"
        manifest = folder / "manifest.json"
        try:
            if manifest.stat().st_size <= MAX_FRAME:
                data = json.loads(manifest.read_text("utf-8"))
                if data.get("manifest_version") == 3 and "key" not in data:
                    return windows_unpacked_extension_id(folder)
        except (OSError, TypeError, ValueError, AttributeError):
            pass
        return None

    def blocked(self) -> bool:
        try:
            self.disabled.stat()
        except FileNotFoundError:
            return False
        return True

    def allow(self):
        self.disabled.unlink(missing_ok=True)

    @classmethod
    def installed(cls, data_dir: Path):
        local = os.environ.get("LOCALAPPDATA")
        if (
            sys.platform != "win32"
            or not local
            or not getattr(sys, "frozen", False)
            or data_dir.resolve() != (Path(local) / "io.mediamark.desktop").resolve()
        ):
            return None
        return cls(data_dir, Path(sys.executable), browser_secrets())

    def registered_extension(self) -> str | None:
        import winreg

        try:
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, KEY, access=winreg.KEY_READ) as key:
                path, _ = winreg.QueryValueEx(key, "")
            if path != str(self.manifest) or self.manifest.stat().st_size > MAX_FRAME:
                return None
            data = json.loads(self.manifest.read_text("utf-8"))
            valid = data["allowed_origins"]
            if (
                data["name"] != HOST
                or data["path"] != str(self.executable)
                or data["type"] != "stdio"
                or not isinstance(valid, list)
                or len(valid) != 1
            ):
                return None
            return extension_origin(valid[0])
        except (OSError, KeyError, TypeError, ValueError):
            return None

    def register(self, extension_id: str):
        import winreg

        if not EXTENSION.fullmatch(extension_id):
            raise PlaybackError("invalid_extension_id", 422)
        temporary = self.manifest.with_suffix(".tmp")
        try:
            existing = self.registered_extension()
            if existing and existing != extension_id:
                raise PlaybackError("youtube_already_approved", 409)
            try:
                with winreg.OpenKey(winreg.HKEY_CURRENT_USER, KEY) as key:
                    previous, _ = winreg.QueryValueEx(key, "")
                if previous != str(self.manifest):
                    raise PlaybackError("youtube_host_already_registered", 409)
            except FileNotFoundError:
                pass
            temporary.write_text(
                json.dumps(
                    {
                        "name": HOST,
                        "description": "MediaMark YouTube pairing",
                        "path": str(self.executable),
                        "type": "stdio",
                        "allowed_origins": [f"chrome-extension://{extension_id}/"],
                    }
                ),
                encoding="utf-8",
            )
            temporary.replace(self.manifest)
            with winreg.CreateKey(winreg.HKEY_CURRENT_USER, KEY) as key:
                winreg.SetValueEx(key, "", 0, winreg.REG_SZ, str(self.manifest))
        except OSError:
            raise PlaybackError("youtube_registration_failed", 503) from None
        finally:
            temporary.unlink(missing_ok=True)

    def publish(self, grant: dict):
        pid = os.getpid()
        birth = process_birth(pid)
        if birth is None:
            raise PlaybackError("youtube_registration_failed", 503)
        record = json.dumps({"pid": pid, "birth": birth, "grant": grant}, separators=(",", ":"))
        if len(record.encode("utf-16-le")) > BROWSER_VAULT_BYTES:
            raise PlaybackError("youtube_registration_failed", 503)
        self.secrets.write(VAULT, record)
        self.published = True

    def close(self):
        if self.published:
            self.secrets.delete(VAULT)
            self.published = False

    def forget(self):
        import winreg

        try:
            self.disabled.touch()
            try:
                with winreg.OpenKey(winreg.HKEY_CURRENT_USER, KEY) as key:
                    path, _ = winreg.QueryValueEx(key, "")
                if path == str(self.manifest):
                    winreg.DeleteKey(winreg.HKEY_CURRENT_USER, KEY)
            except FileNotFoundError:
                pass
            self.manifest.unlink(missing_ok=True)
        except OSError:
            raise PlaybackError("youtube_registration_failed", 503) from None
        self.close()


def extension_origin(origin: str) -> str | None:
    match = re.fullmatch(r"chrome-extension://([a-p]{32})/?", origin)
    return match[1] if match else None


def native_message(
    extension_id: str, stdin: BinaryIO, stdout: BinaryIO, secrets: SecretStore
) -> int:
    response: dict = {"ready": False}
    try:
        header = stdin.read(4)
        length = int.from_bytes(header, "little")
        if len(header) != 4 or not 0 < length <= MAX_FRAME:
            return 2
        payload = stdin.read(length)
        if len(payload) != length or json.loads(payload) != {"kind": "youtube_grant"}:
            return 2
        saved = secrets.read(VAULT)
        if saved:
            entry = json.loads(saved)
            grant = entry["grant"]
            pid, birth = entry["pid"], entry["birth"]
            if (
                grant["extension_id"] == extension_id
                and type(pid) is int
                and 0 < pid <= 0xFFFFFFFF
                and type(birth) is int
                and process_birth(pid) == birth
            ):
                response = {"ready": True, "grant": grant}
    except (KeyError, ValueError, TypeError, OSError, PlaybackError):
        pass
    frame = json.dumps(response, separators=(",", ":")).encode("utf-8")
    stdout.write(len(frame).to_bytes(4, "little") + frame)
    stdout.flush()
    return 0
