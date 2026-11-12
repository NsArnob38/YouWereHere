"""Remember explicit consent independently from the runtime connector lease."""

import hashlib
import json
import threading
from pathlib import Path

from mediamark.connectors.vlc.credentials import SecretStore, WindowsSecrets
from mediamark.connectors.vlc.preferences import VlcPreferences, atomic_write
from mediamark.connectors.vlc.resume import launch_vlc
from mediamark.connectors.vlc.worker import VlcConnection
from mediamark.domain.playback import PlaybackError
from mediamark.ingestion.ports import ResumeTarget


def _settings_object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError()
        result[key] = value
    return result


class AutomaticVlc:
    def __init__(
        self,
        worker: VlcConnection,
        root: Path,
        *,
        secrets: SecretStore | None = None,
        preferences: VlcPreferences | None = None,
    ):
        self.worker = worker
        self.path = root / "vlc-automatic.json"
        self.target = (
            "MediaMark/VLC/"
            + hashlib.sha256(str(root.resolve()).casefold().encode("utf-8")).hexdigest()
        )
        self.secrets = secrets if secrets is not None else WindowsSecrets()
        self.preferences = preferences if preferences is not None else VlcPreferences()
        self._operation = threading.Lock()
        self._settings = {"version": 1, "enabled": False, "configured": False, "port": 8080}
        self._saved = False
        self._error = None
        try:
            if self.path.exists() or self.path.is_symlink():
                if (
                    self.path.is_symlink()
                    or self.path.is_junction()
                    or self.path.stat().st_size > 1024
                ):
                    raise ValueError()
                settings = json.loads(
                    self.path.read_text("utf-8"), object_pairs_hook=_settings_object
                )
                if type(settings) is not dict:
                    raise ValueError()
                if (
                    set(settings) != set(self._settings)
                    or type(settings["version"]) is not int
                    or settings["version"] != 1
                    or type(settings["enabled"]) is not bool
                    or type(settings["configured"]) is not bool
                    or type(settings["port"]) is not int
                    or not 1 <= settings["port"] <= 65535
                    or (settings["enabled"] and not settings["configured"])
                ):
                    raise ValueError()
                self._settings = settings
                if settings["configured"]:
                    password = self.secrets.read(self.target)
                    self._saved = bool(password)
                    if not password:
                        raise PlaybackError("saved_credential_missing", 409)
                    if settings["enabled"]:
                        self.worker.enable(settings["port"], password)
        except (OSError, ValueError, TypeError, PlaybackError) as error:
            self._error = (
                error.code if isinstance(error, PlaybackError) else "automatic_settings_invalid"
            )

    def status(self) -> dict:
        with self._operation:
            runtime = self.worker.status()
            return {
                **runtime,
                "port": runtime.get("port", self._settings["port"])
                if runtime["enabled"]
                else self._settings["port"],
                "automatic_enabled": self._settings["enabled"],
                "credential_saved": self._saved,
                "setup_error": self._error,
            }

    def _save(self, *, enabled: bool, configured: bool, port: int):
        settings = {"version": 1, "enabled": enabled, "configured": configured, "port": port}
        try:
            if self.path.is_symlink() or self.path.is_junction():
                raise OSError()
            atomic_write(self.path, json.dumps(settings).encode("utf-8"))
        except OSError:
            raise PlaybackError("automatic_settings_unavailable", 503) from None
        self._settings = settings

    def setup(self, port: int, password: str):
        with self._operation:
            # Persist disabled intent FIRST. Partial setup never enables collection.
            self._save(enabled=False, configured=self._settings["configured"], port=port)
            self.worker.disable()
            self.preferences.configure(port, password)
            self.secrets.write(self.target, password)
            self._saved = True
            self._save(enabled=True, configured=True, port=port)
            self._error = None
            self.worker.enable(port, password)

    def start_automatic(self):
        with self._operation:
            if not self._settings["configured"]:
                raise PlaybackError("saved_credential_missing", 409)
            password = self.secrets.read(self.target)
            if not password:
                raise PlaybackError("saved_credential_missing", 409)
            self.worker.disable()
            self._save(enabled=True, configured=True, port=self._settings["port"])
            self._error = None
            self.worker.enable(self._settings["port"], password)

    def disable(self):
        with self._operation:
            self._save(
                enabled=False, configured=self._settings["configured"], port=self._settings["port"]
            )
            self.worker.disable()

    def forget(self):
        with self._operation:
            self._save(enabled=False, configured=False, port=self._settings["port"])
            self.worker.disable()
            self.secrets.delete(self.target)
            self._saved, self._error = False, None

    def enable(self, port: int, password: str):
        with self._operation:
            self._save(
                enabled=False, configured=self._settings["configured"], port=self._settings["port"]
            )
            self.worker.enable(port, password)

    def shutdown(self):
        # Closing MediaMark is not revocation of the user's remembered opt-in.
        self.worker.disable()

    def resume(self, target: ResumeTarget):
        with self._operation:
            launch = launch_vlc if self._settings["enabled"] and self._saved else None
        return self.worker.resume(target, launch=launch)
