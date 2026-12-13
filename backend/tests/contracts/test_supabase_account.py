import asyncio
from base64 import urlsafe_b64encode
from hashlib import sha256
from urllib.parse import parse_qs, urlsplit
from uuid import uuid4

import httpx

from mediamark.api.app import create_app
from mediamark.api.security import Credential, SecurityPolicy
from mediamark.core.supabase_auth import SupabaseAuth
from mediamark.domain.playback import PlaybackError


class MemoryVault:
    def __init__(self):
        self.values = {}

    def read(self, target):
        return self.values.get(target)

    def write(self, target, value):
        self.values[target] = value

    def delete(self, target):
        self.values.pop(target, None)


def test_account_http_keeps_tokens_out_of_response_and_scopes_account(tmp_path):
    calls = []
    vault = MemoryVault()

    def send(path, body):
        calls.append((path, body))
        return 200, {
            "user": {"email": "fixture@example.test"},
            "refresh_token": "test_refresh_token",
            "access_token": "test_access_token",
        }

    async def scenario(scope):
        account = SupabaseAuth(tmp_path, vault, send)
        token = "a" * 64
        app = create_app(
            SecurityPolicy(43123, "http://tauri.localhost", Credential(token, frozenset({scope}))),
            account=account,
        )
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app, client=("127.0.0.1", 1)),
            base_url="http://127.0.0.1:43123",
            headers={"Authorization": f"Bearer {token}"},
        ) as client:
            base = "/api/v1/account"
            if scope != "account:manage":
                assert (await client.get(base)).status_code == 403
                assert (await client.post(base + "/sign-out")).status_code == 403
                assert (await client.post(base + "/google-start")).status_code == 403
                assert (await client.get(base + "/google-status")).status_code == 403
                return
            assert (await client.get(base)).json() == {"state": "signed_out"}
            assert (await client.post(base + "/google-start")).json()["error"][
                "code"
            ] == "account_google_disabled"
            result = await client.post(
                base + "/sign-in",
                json={"email": "fixture@example.test", "password": "fixture-password"},
            )
            assert result.json() == {"state": "signed_in", "email": "fixture@example.test"}
            assert "password" not in next(iter(vault.values.values()))
            assert "access_token" not in next(iter(vault.values.values()))
            assert (await client.get(base)).json()["state"] == "saved"
            assert (await client.post(base + "/refresh")).json()["state"] == "signed_in"
            assert (await client.post(base + "/sign-out")).json() == {"state": "signed_out"}
            assert vault.values == {}

    asyncio.run(scenario("events:write"))
    assert calls == []
    asyncio.run(scenario("account:manage"))
    assert calls == [
        (
            "/auth/v1/token?grant_type=password",
            {"email": "fixture@example.test", "password": "fixture-password"},
        ),
        ("/auth/v1/token?grant_type=refresh_token", {"refresh_token": "test_refresh_token"}),
    ]


def test_signup_confirmation_and_offline_refresh_keep_local_state(tmp_path):
    vault = MemoryVault()
    outputs = iter(
        [
            (200, {"id": "test-user"}),
            (
                200,
                {"user": {"email": "fixture@example.test"}, "refresh_token": "test_refresh_token"},
            ),
            (503, {}),
            (400, {"error_code": "refresh_token_not_found"}),
        ]
    )
    account = SupabaseAuth(tmp_path, vault, lambda *_: next(outputs))
    assert account.authenticate("fixture@example.test", "fixture", signup=True) == {
        "state": "confirmation_required"
    }
    assert account.status() == {"state": "signed_out"}
    account.authenticate("fixture@example.test", "fixture")
    try:
        account.refresh()
    except PlaybackError as error:
        assert error.code == "account_unavailable"
    else:
        raise AssertionError("unavailable cloud refresh was accepted")
    assert account.status()["state"] == "saved"
    assert account.refresh() == {"state": "signed_out"}


def test_account_buttons_pass_only_the_expected_browser_preflight(tmp_path):
    origin = "http://tauri.localhost"
    account = SupabaseAuth(tmp_path, MemoryVault(), lambda *_: (503, {}))
    app = create_app(
        SecurityPolicy(43123, origin, Credential("a" * 64, frozenset({"account:manage"}))),
        account=account,
    )

    async def scenario():
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app, client=("127.0.0.1", 1)),
            base_url="http://127.0.0.1:43123",
        ) as client:
            base = "/api/v1/account"
            preflight = {
                "Origin": origin,
                "Access-Control-Request-Method": "POST",
                "Access-Control-Request-Headers": "authorization",
            }
            for action in (
                "sign-in",
                "sign-up",
                "refresh",
                "sign-out",
                "google-start",
                "google-cancel",
            ):
                headers = dict(preflight)
                if action in {"sign-in", "sign-up"}:
                    headers["Access-Control-Request-Headers"] = "authorization,content-type"
                response = await client.options(f"{base}/{action}", headers=headers)
                assert response.status_code == 204
                assert response.headers["Access-Control-Allow-Origin"] == origin
                assert response.headers["Access-Control-Allow-Methods"] == "POST"
            assert (
                await client.options(base + "/google-status", headers=preflight)
            ).status_code == 403
            assert (await client.options(base + "/other", headers=preflight)).status_code == 403
            assert (
                await client.options(
                    base + "/google-start",
                    headers={
                        **preflight,
                        "Origin": "https://other.example",
                    },
                )
            ).status_code == 403
            assert (
                await client.post(base + "/google-start", headers={"Origin": origin})
            ).status_code == 401
            assert (
                await client.options(
                    base + "/google-status",
                    headers={
                        **preflight,
                        "Access-Control-Request-Method": "GET",
                    },
                )
            ).status_code == 204

    asyncio.run(scenario())


def test_google_callback_binds_one_code_to_the_browser_attempt(tmp_path):
    links = []
    calls = []
    vault = MemoryVault()
    code = str(uuid4())

    def send(path, body):
        calls.append((path, body))
        return 200, {
            "user": {"email": "fixture@example.test"},
            "refresh_token": "test_refresh_token",
        }

    def launch(url):
        links.append(url)
        return True

    account = SupabaseAuth(
        tmp_path, vault, send, google_enabled=lambda: True, launch=launch, callback_port=0
    )
    try:
        assert account.start_google() == {"state": "google_pending"}
        assert account.start_google() == {"state": "google_pending"}
        assert len(links) == 1
        auth = urlsplit(links[0])
        assert auth.scheme == "https" and auth.hostname == "xvnmljaiyyxhspbohtwj.supabase.co"
        assert auth.path == "/auth/v1/authorize"
        params = parse_qs(auth.query)
        assert params["provider"] == ["google"]
        assert params["code_challenge_method"] == ["s256"]
        redirect = params["redirect_to"][0]
        assert urlsplit(redirect).hostname == "127.0.0.1"
        with httpx.Client(trust_env=False) as browser:
            assert (
                browser.get(redirect + "?code=" + code, headers={"Host": "other.test"}).status_code
                == 404
            )
            assert browser.get(redirect + "wrong?code=" + code).status_code == 404
            assert calls == []
            response = browser.get(redirect + "?code=" + code)
        assert response.status_code == 200
        assert response.headers["cache-control"] == "no-store"
        assert code not in response.text
        assert account.google_status() == {"state": "signed_in", "email": "fixture@example.test"}
        ((path, body),) = calls
        assert path == "/auth/v1/token?grant_type=pkce"
        assert body["auth_code"] == code
        digest = (
            urlsafe_b64encode(sha256(body["code_verifier"].encode()).digest()).decode().rstrip("=")
        )
        assert params["code_challenge"] == [digest]
        assert body["code_verifier"] not in links[0]
        assert body["code_verifier"] not in next(iter(vault.values.values()))
    finally:
        account.cancel_google()


def test_canceling_google_never_exchanges_a_late_callback(tmp_path):
    links = []
    calls = []
    vault = MemoryVault()
    account = SupabaseAuth(
        tmp_path,
        vault,
        lambda *args: calls.append(args),
        google_enabled=lambda: True,
        launch=lambda url: links.append(url) or True,
        callback_port=0,
    )
    account.start_google()
    redirect = parse_qs(urlsplit(links[0]).query)["redirect_to"][0]
    assert account.cancel_google() == {"state": "signed_out"}
    with httpx.Client(trust_env=False, timeout=2) as browser:
        try:
            assert browser.get(redirect + "?code=late").status_code == 404
        except (httpx.NetworkError, httpx.TimeoutException):
            pass
    assert calls == []
    assert vault.values == {}
