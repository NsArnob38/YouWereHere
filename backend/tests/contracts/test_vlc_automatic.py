"""Automatic setup always uses isolated preferences, settings and vault targets."""

import asyncio
import json
import sys
from uuid import uuid4

import httpx
import pytest

from mediamark.api.app import create_app
from mediamark.api.security import Credential, SecurityPolicy
from mediamark.connectors.vlc.automatic import AutomaticVlc
from mediamark.connectors.vlc.credentials import WindowsSecrets
from mediamark.connectors.vlc.preferences import VlcPreferences
from mediamark.domain.playback import PlaybackError


class Worker:
    def __init__(self):
        self.calls = []
        self.enabled = False

    def enable(self, port, password):
        self.calls.append((port, password))
        self.enabled = True

    def disable(self):
        self.enabled = False

    def status(self):
        return {"enabled": self.enabled, "state": "connecting" if self.enabled else "disabled"}


class Vault:
    def __init__(self):
        self.values = {}
        self.reads = []

    def read(self, target):
        self.reads.append(target)
        return self.values.get(target)

    def write(self, target, password):
        self.values[target] = password

    def delete(self, target):
        self.values.pop(target, None)


@pytest.fixture
def setup(tmp_path):
    path = tmp_path / "vlcrc"
    path.write_bytes(
        b"\xef\xbb\xbf[lua]\r\nhttp-password=synthetic-only\r\n"
        b"[core]\r\nextraintf=gestures\r\nvolume=75\r\n"
    )
    vault, worker = Vault(), Worker()
    prefs = VlcPreferences(path, running=lambda: False)
    return tmp_path, vault, worker, prefs


def manager(setup):
    root, vault, worker, prefs = setup
    return AutomaticVlc(worker, root, secrets=vault, preferences=prefs)


def test_new_root_never_reads_vault_or_collects(setup):
    app = manager(setup)
    assert not app.status()["automatic_enabled"]
    assert not setup[1].reads and not setup[2].enabled


def test_session_only_connection_does_not_replace_remembered_endpoint(setup):
    app = manager(setup)
    app.setup(8091, "synthetic-only")
    app.disable()
    app.enable(8092, "synthetic-transient")
    app.disable()
    assert app.status()["port"] == 8091
    app.start_automatic()
    assert setup[2].calls[-1] == (8091, "synthetic-only")


def test_setup_preserves_preferences_remembers_restart_pause_and_forget(setup):
    root, vault, worker, prefs = setup
    app = manager(setup)
    app.setup(8091, "synthetic-only")
    content = prefs.path.read_bytes()
    assert content.startswith(b"\xef\xbb\xbf")
    assert b"http-password=synthetic-only\r\n" in content
    assert b"volume=75\r\n" in content and b"extraintf=gestures:http\r\n" in content
    assert b"http-host=127.0.0.1\r\n" in content and b"http-port=8091\r\n" in content
    assert "synthetic-only" not in (root / "vlc-automatic.json").read_text()
    assert "synthetic-only" not in json.dumps(app.status())
    app.shutdown()
    assert not worker.enabled and app.status()["automatic_enabled"]
    restored = manager(setup)
    assert worker.calls == [(8091, "synthetic-only")] * 2
    restored.disable()
    assert not manager(setup).status()["automatic_enabled"] and not worker.enabled
    restored.start_automatic()
    assert worker.enabled
    restored.forget()
    assert not vault.values and not worker.enabled
    assert not manager(setup).status()["credential_saved"]


def test_running_vlc_and_wrong_password_leave_config_unchanged(setup):
    _, _, worker, prefs = setup
    original = prefs.path.read_bytes()
    prefs.running = lambda: True
    app = manager(setup)
    with pytest.raises(PlaybackError, match="close_vlc_for_setup"):
        app.setup(8080, "synthetic-only")
    prefs.running = lambda: False
    with pytest.raises(PlaybackError, match="vlc_password_setup_required"):
        app.setup(8080, "wrong-synthetic")
    assert prefs.path.read_bytes() == original and not worker.enabled
    assert not app.status()["automatic_enabled"]


def test_missing_vault_secret_and_corrupt_settings_fail_closed(setup):
    root, vault, worker, _ = setup
    app = manager(setup)
    app.setup(8080, "synthetic-only")
    app.shutdown()
    vault.values.clear()
    assert manager(setup).status()["setup_error"] == "saved_credential_missing"
    assert not worker.enabled
    (root / "vlc-automatic.json").write_text('{"enabled":true,"enabled":false}')
    assert manager(setup).status()["setup_error"] == "automatic_settings_invalid"
    assert not worker.enabled


def test_vault_failure_leaves_collection_disabled(setup):
    app = manager(setup)

    def fail(*_):
        raise PlaybackError("credential_store_unavailable", 503)

    app.secrets.write = fail
    with pytest.raises(PlaybackError, match="credential_store_unavailable"):
        app.setup(8080, "synthetic-only")
    assert not app.status()["automatic_enabled"] and not setup[2].enabled
    assert not manager(setup).status()["automatic_enabled"]


def test_preferences_duplicate_and_concurrent_rewrite_rejected(setup):
    _, _, _, prefs = setup
    original = prefs.path.read_bytes()
    prefs.path.write_bytes(original + b"http-port=8080\r\nhttp-port=8090\r\n")
    with pytest.raises(PlaybackError, match="vlc_preferences_ambiguous"):
        prefs.configure(8080, "synthetic-only")
    prefs.path.write_bytes(original)
    calls = []

    def running():
        calls.append(1)
        if len(calls) == 2:
            prefs.path.write_bytes(original + b"volume=10\r\n")
        return False

    prefs.running = running
    with pytest.raises(PlaybackError, match="close_vlc_for_setup"):
        prefs.configure(8080, "synthetic-only")
    assert b"http-host=" not in prefs.path.read_bytes()


@pytest.mark.skipif(sys.platform != "win32", reason="Windows vault API")
def test_real_windows_vault_round_trip_uses_unique_synthetic_target():
    target = "MediaMark/tests/" + uuid4().hex
    vault = WindowsSecrets()
    try:
        assert vault.read(target) is None
        vault.write(target, "synthetic-\u00e9-only")
        assert vault.read(target) == "synthetic-\u00e9-only"
        vault.write(target, "synthetic-replacement")
        assert vault.read(target) == "synthetic-replacement"
    finally:
        vault.delete(target)
    assert vault.read(target) is None


def test_automatic_api_scope_cors_sanitization_and_disable(setup):
    app_connection = manager(setup)

    async def run():
        for scopes in [frozenset({"media:read"}), frozenset({"media:read", "connectors:write"})]:
            app = create_app(
                SecurityPolicy(43123, "http://tauri.localhost", Credential("a" * 64, scopes)),
                connection=app_connection,
            )
            async with httpx.AsyncClient(
                transport=httpx.ASGITransport(app=app, client=("127.0.0.1", 1)),
                base_url="http://127.0.0.1:43123",
                headers={"Authorization": "Bearer " + "a" * 64},
            ) as client:
                for action in ["setup", "start", "forget"]:
                    path = "/api/v1/connectors/vlc/automatic/" + action
                    preflight = await client.options(
                        path,
                        headers={
                            "Origin": "http://tauri.localhost",
                            "Access-Control-Request-Method": "POST",
                            "Access-Control-Request-Headers": "authorization,content-type",
                        },
                    )
                    assert preflight.status_code == 204
                    if "connectors:write" not in scopes:
                        assert (
                            await client.post(
                                path,
                                json={"password": "synthetic-only"} if action == "setup" else None,
                            )
                        ).status_code == 403
                if "connectors:write" in scopes:
                    response = await client.post(
                        "/api/v1/connectors/vlc/automatic/setup",
                        json={"port": True, "password": "synthetic-only"},
                    )
                    assert response.status_code == 422 and "synthetic-only" not in response.text
                    assert (
                        await client.post(
                            "/api/v1/connectors/vlc/automatic/setup",
                            json={"port": 8080, "password": "synthetic-only"},
                        )
                    ).status_code == 202
                    status = await client.get("/api/v1/connectors")
                    assert (
                        status.json()["vlc"]["automatic_enabled"]
                        and "synthetic-only" not in status.text
                    )
                    assert (await client.post("/api/v1/connectors/vlc/disable")).status_code == 200
                    assert not app_connection.status()["automatic_enabled"]
                    assert (
                        await client.post("/api/v1/connectors/vlc/automatic/forget")
                    ).status_code == 200

    asyncio.run(run())
