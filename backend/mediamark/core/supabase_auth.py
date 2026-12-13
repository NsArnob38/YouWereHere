"""Explicit cloud account actions. Playback and the local database stay offline."""

import hashlib
import json
import os
import re
import secrets
from base64 import urlsafe_b64encode
from collections.abc import Callable
from pathlib import Path
from threading import Lock
from time import monotonic
from urllib.parse import urlencode

import httpx

from mediamark.connectors.vlc.credentials import SecretStore, WindowsSecrets
from mediamark.core.google_callback import CALLBACK_PORT, GoogleCallback
from mediamark.domain.playback import PlaybackError

ORIGIN = "https://xvnmljaiyyxhspbohtwj.supabase.co"


def _open_browser(url: str) -> bool:
    os.startfile(url)
    return True


def _session(body: object) -> tuple[str, str]:
    if not isinstance(body, dict) or not isinstance(body.get("user"), dict):
        raise PlaybackError("account_unavailable", 502)
    email = body["user"].get("email")
    refresh = body.get("refresh_token")
    if (
        not isinstance(email, str)
        or not 0 < len(email) <= 254
        or any(ord(c) < 32 for c in email)
        or not isinstance(refresh, str)
        or not re.fullmatch(r"[A-Za-z0-9_-]{8,256}", refresh)
    ):
        raise PlaybackError("account_unavailable", 502)
    return email, refresh


class SupabaseAuth:
    def __init__(
        self,
        data_dir: Path,
        vault: SecretStore,
        send: Callable[[str, dict[str, str]], tuple[int, object]],
        *,
        google_enabled: Callable[[], bool] = lambda: False,
        launch: Callable[[str], bool] = _open_browser,
        callback_port: int = CALLBACK_PORT,
    ):
        root_key = hashlib.sha256(str(data_dir.resolve()).casefold().encode()).hexdigest()
        self._target = f"MediaMark/Supabase/xvnmljaiyyxhspbohtwj/{root_key}"
        self._vault = vault
        self._send = send
        self._lock = Lock()
        self._google_enabled = google_enabled
        self._launch = launch
        self._callback_port = callback_port
        self._callback: GoogleCallback | None = None
        self._google_result: dict = {"state": "signed_out"}

    @classmethod
    def installed(cls, data_dir: Path) -> "SupabaseAuth":
        def request(method: str, path: str, body: dict[str, str] | None = None) -> tuple[int, object]:
            try:
                config = json.loads(
                    Path(__file__).with_name("supabase_public.json").read_text("ascii")
                )
                origin, key = config["url"], config["publishable_key"]
                if origin != ORIGIN or not re.fullmatch(
                    r"sb_publishable_[A-Za-z0-9_-]+", key
                ):
                    raise ValueError("invalid_auth_config")
                with httpx.Client(timeout=8, follow_redirects=False, trust_env=False) as client:
                    with client.stream(
                        method, origin + path, headers={"apikey": key}, json=body
                    ) as response:
                        chunks = bytearray()
                        for chunk in response.iter_bytes():
                            chunks.extend(chunk)
                            if len(chunks) > 65536:
                                raise ValueError("auth_response_too_large")
                        return response.status_code, json.loads(chunks)
            except (httpx.HTTPError, OSError, ValueError, TypeError, KeyError):
                raise PlaybackError("account_unavailable", 503) from None

        def google_enabled() -> bool:
            status, body = request("GET", "/auth/v1/settings")
            external = body.get("external") if isinstance(body, dict) else None
            if status != 200 or not isinstance(external, dict):
                raise PlaybackError("account_unavailable", 503)
            return external.get("google") is True

        return cls(data_dir, WindowsSecrets(), lambda path, body: request("POST", path, body),
                   google_enabled=google_enabled)

    def start_google(self) -> dict:
        with self._lock:
            if self._saved() is not None:
                raise PlaybackError("account_already_signed_in", 409)
            if self._callback is not None and monotonic() < self._callback.deadline:
                return {"state": "google_pending"}
            if not self._google_enabled():
                raise PlaybackError("account_google_disabled", 503)
            verifier = secrets.token_urlsafe(32)
            challenge = urlsafe_b64encode(hashlib.sha256(verifier.encode("ascii")).digest())
            try:
                listener = GoogleCallback(
                    secrets.token_urlsafe(24),
                    lambda code: self._finish_google(listener, verifier, code),
                    port=self._callback_port,
                )
            except OSError:
                raise PlaybackError("account_google_callback_unavailable", 503) from None
            self._callback = listener
            listener.start(lambda: self._expire_google(listener))
            query = urlencode({
                "provider": "google",
                "redirect_to": listener.url,
                "code_challenge": challenge.decode("ascii").rstrip("="),
                "code_challenge_method": "s256",
            })
            try:
                launched = self._launch(f"{ORIGIN}/auth/v1/authorize?{query}")
            except OSError:
                launched = False
            if not launched:
                self._cancel_google()
                raise PlaybackError("account_browser_unavailable", 503)
            return {"state": "google_pending"}

    def _expire_google(self, listener: GoogleCallback) -> None:
        with self._lock:
            if self._callback is listener:
                self._callback = None
                self._google_result = {"state": "google_failed"}

    def _finish_google(self, listener: GoogleCallback, verifier: str, code: str | None) -> bool:
        with self._lock:
            if self._callback is not listener:
                return False
            self._callback = None
            self._google_result = {"state": "google_failed"}
            if code is None:
                return False
            try:
                status, body = self._send("/auth/v1/token?grant_type=pkce", {
                    "auth_code": code, "code_verifier": verifier,
                })
                if 200 <= status < 300:
                    self._google_result = self._save(body)
                    return True
            except PlaybackError:
                pass
            return False

    def google_status(self) -> dict:
        with self._lock:
            if self._callback is not None:
                if monotonic() < self._callback.deadline:
                    return {"state": "google_pending"}
                self._cancel_google()
                self._google_result = {"state": "google_failed"}
            return self._google_result

    def _cancel_google(self) -> None:
        if self._callback is not None:
            self._callback.cancel()
            self._callback = None
        self._google_result = {"state": "signed_out"}

    def cancel_google(self) -> dict:
        with self._lock:
            self._cancel_google()
            return {"state": "signed_out"}

    def _saved(self) -> tuple[str, str] | None:
        value = self._vault.read(self._target)
        if value is None:
            return None
        try:
            return _session(json.loads(value))
        except (ValueError, PlaybackError):
            raise PlaybackError("credential_store_unavailable", 503) from None

    def _save(self, body: object) -> dict:
        email, refresh = _session(body)
        encoded = json.dumps(
            {"user": {"email": email}, "refresh_token": refresh},
            ensure_ascii=False,
            separators=(",", ":"),
        )
        if len(encoded.encode("utf-16-le")) > 1024:
            raise PlaybackError("credential_store_unavailable", 503)
        self._vault.write(self._target, encoded)
        return {"state": "signed_in", "email": email}

    def status(self) -> dict:
        with self._lock:
            saved = self._saved()
            return (
                {"state": "signed_out"}
                if saved is None
                else {
                    "state": "saved",
                    "email": saved[0],
                }
            )

    def authenticate(self, email: str, password: str, *, signup: bool = False) -> dict:
        with self._lock:
            self._cancel_google()
            if self._saved() is not None:
                raise PlaybackError("account_already_signed_in", 409)
            path = "/auth/v1/signup" if signup else "/auth/v1/token?grant_type=password"
            code, body = self._send(path, {"email": email, "password": password})
            if 200 <= code < 300:
                if signup and isinstance(body, dict) and not body.get("refresh_token"):
                    return {"state": "confirmation_required"}
                return self._save(body)
            name = body.get("error_code") if isinstance(body, dict) else None
            if name == "email_not_confirmed":
                return {"state": "confirmation_required"}
            if code == 429:
                raise PlaybackError("account_rate_limited", 429)
            if name == "weak_password":
                raise PlaybackError("account_weak_password", 422)
            if name == "email_address_not_authorized":
                raise PlaybackError("account_email_not_authorized", 403)
            if code in (400, 401, 403, 422):
                raise PlaybackError(
                    "account_signup_failed" if signup else "account_invalid_login", 401
                )
            raise PlaybackError("account_unavailable", 503)

    def refresh(self) -> dict:
        with self._lock:
            saved = self._saved()
            if saved is None:
                return {"state": "signed_out"}
            status, body = self._send(
                "/auth/v1/token?grant_type=refresh_token", {"refresh_token": saved[1]}
            )
            if 200 <= status < 300:
                return self._save(body)
            code = body.get("error_code") if isinstance(body, dict) else None
            if code in (
                "refresh_token_not_found",
                "refresh_token_already_used",
                "session_not_found",
                "session_expired",
            ):
                self._vault.delete(self._target)
                return {"state": "signed_out"}
            raise PlaybackError("account_unavailable", 503)

    def sign_out(self) -> dict:
        with self._lock:
            self._cancel_google()
            self._vault.delete(self._target)
            return {"state": "signed_out"}
