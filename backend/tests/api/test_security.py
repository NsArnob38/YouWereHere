import asyncio
import json
from dataclasses import replace
from uuid import UUID

import httpx
import pytest
from fastapi import Request
from pydantic import BaseModel

from mediamark.api.app import create_app
from mediamark.api.security import Credential, SecurityPolicy

TOKEN = "a" * 64
ORIGIN = "http://tauri.localhost"
AUTH = {"Authorization": f"Bearer {TOKEN}"}
POLICY = SecurityPolicy(port=43123, origin=ORIGIN, credential=Credential(TOKEN))


def app_with_storage(policy, **kwargs):
    return create_app(policy, storage_probe=lambda: True, **kwargs)


def request(method="GET", path="/api/v1/ready", *, app=None, headers=None, content=None):
    app = app or app_with_storage(POLICY)

    async def run():
        async with app.router.lifespan_context(app):
            async with httpx.AsyncClient(
                transport=httpx.ASGITransport(app=app), base_url="http://127.0.0.1:43123"
            ) as client:
                return await client.request(method, path, headers=headers, content=content)

    return asyncio.run(run())


def assert_error(response, status, code):
    assert response.status_code == status
    error = response.json()["error"]
    assert error["code"] == code
    assert str(UUID(error["correlation_id"])) == response.headers["x-correlation-id"]
    assert response.headers["cache-control"] == "no-store"
    assert response.headers["x-content-type-options"] == "nosniff"
    assert TOKEN not in response.text


def test_health_is_minimal_but_ready_requires_authentication():
    assert request(path="/health").json() == {"status": "ok"}
    denied = request()
    assert_error(denied, 401, "unauthorized")
    assert denied.headers["www-authenticate"] == "Bearer"
    assert request(headers=AUTH).json() == {
        "status": "ready",
        "components": {"api": "ready", "storage": "ready"},
    }


@pytest.mark.parametrize(
    "authorization", ["", "Basic synthetic", "Bearer wrong", "Bearer " + TOKEN + " "]
)
def test_invalid_credentials_are_denied(authorization):
    assert_error(request(headers={"Authorization": authorization}), 401, "unauthorized")


def test_absent_origin_native_request_is_allowed_only_with_token():
    assert request(headers=AUTH).status_code == 200
    assert_error(request(), 401, "unauthorized")


@pytest.mark.parametrize(
    "origin", ["null", "https://evil.invalid", "http://127.0.0.1:1420", ORIGIN + "/"]
)
def test_origin_allowlist_is_exact_and_per_process(origin):
    result = request(headers={**AUTH, "Origin": origin})
    assert_error(result, 403, "origin_denied")
    assert "access-control-allow-origin" not in result.headers


def test_explicit_development_policy_does_not_allow_production_origin():
    app = app_with_storage(replace(POLICY, origin="http://127.0.0.1:1420"))
    assert request(app=app, headers={**AUTH, "Origin": "http://127.0.0.1:1420"}).status_code == 200
    assert_error(request(app=app, headers={**AUTH, "Origin": ORIGIN}), 403, "origin_denied")


@pytest.mark.parametrize(
    "host",
    [
        "evil.invalid:43123",
        "localhost:43123",
        "127.0.0.1:1",
        "127.0.0.1",
        "127.0.0.1:43123.evil.invalid",
    ],
)
def test_host_rebinding_and_wrong_ports_are_denied(host):
    assert_error(request(headers={**AUTH, "Host": host}), 403, "host_denied")


@pytest.mark.parametrize(
    "header,value",
    [
        ("Host", "127.0.0.1:43123"),
        ("Origin", ORIGIN),
        ("Authorization", "Bearer " + TOKEN),
        ("Content-Length", "0"),
    ],
)
def test_duplicate_security_headers_are_denied(header, value):
    headers = [(header, value), (header, value)]
    assert_error(request(headers=headers), 400, "ambiguous_headers")


def test_preflight_is_narrow_and_not_a_substitute_for_auth():
    response = request(
        "OPTIONS",
        headers={
            "Origin": ORIGIN,
            "Access-Control-Request-Method": "GET",
            "Access-Control-Request-Headers": "authorization, content-type",
        },
    )
    assert response.status_code == 204
    assert response.headers["access-control-allow-origin"] == ORIGIN
    assert response.headers["access-control-allow-methods"] == "GET"
    assert "access-control-allow-credentials" not in response.headers
    result = request(headers={"Origin": ORIGIN})
    assert_error(result, 401, "unauthorized")
    assert result.headers["access-control-allow-origin"] == ORIGIN


@pytest.mark.parametrize(
    "changes",
    [
        {"Origin": "null"},
        {"Access-Control-Request-Method": "POST"},
        {"Access-Control-Request-Headers": "x-unapproved"},
        {"Origin": None},
    ],
)
def test_invalid_preflight_never_enables_cross_origin_access(changes):
    headers = {"Origin": ORIGIN, "Access-Control-Request-Method": "GET"} | changes
    headers = {key: value for key, value in headers.items() if value is not None}
    response = request("OPTIONS", headers=headers)
    assert response.status_code == 403


def test_authentication_does_not_imply_scope_permission():
    app = app_with_storage(replace(POLICY, credential=Credential(TOKEN, frozenset())))
    assert_error(request(app=app, headers=AUTH), 403, "scope_denied")


def test_denied_requests_never_reach_a_mutation_handler():
    app = app_with_storage(POLICY)
    calls = []

    @app.post("/test-only-mutation")
    async def mutate():
        calls.append("called")
        return {"ok": True}

    assert_error(
        request("POST", "/test-only-mutation", app=app, content="private"), 401, "unauthorized"
    )
    assert_error(
        request("POST", "/test-only-mutation", app=app, headers={**AUTH, "Origin": "null"}),
        403,
        "origin_denied",
    )
    assert_error(
        request("POST", "/test-only-mutation", app=app, headers=AUTH, content=b"x" * 16385),
        413,
        "body_too_large",
    )
    assert calls == []


@pytest.mark.parametrize("length", ["-1", "invalid", "9999999999999999999999999"])
def test_invalid_declared_lengths_are_rejected(length):
    assert_error(request(headers={**AUTH, "Content-Length": length}), 400, "invalid_length")


def test_header_limits_are_bounded():
    assert_error(request(headers={**AUTH, "X-Test": "x" * 8192}), 431, "headers_too_large")
    assert_error(
        request(headers={**AUTH, **{f"X-Test-{number}": "v" for number in range(64)}}),
        431,
        "headers_too_large",
    )


def test_forwarded_headers_cannot_override_the_validated_host():
    assert_error(
        request(headers={**AUTH, "Host": "evil.invalid", "X-Forwarded-Host": "127.0.0.1:43123"}),
        403,
        "host_denied",
    )


def test_errors_do_not_echo_input_or_exception_details(caplog):
    app = app_with_storage(POLICY)

    class Input(BaseModel):
        position: int

    @app.post("/test-only-validation")
    async def validate(body: Input):
        return body

    @app.get("/test-only-exception")
    async def crash(_request: Request):
        raise RuntimeError("private-path private-token " + TOKEN)

    invalid = request(
        "POST",
        "/test-only-validation",
        app=app,
        headers={**AUTH, "Content-Type": "application/json"},
        content='{"position":"private-title"}',
    )
    assert_error(invalid, 422, "invalid_request")
    failure = request(path="/test-only-exception", app=app, headers={**AUTH, "Origin": ORIGIN})
    assert_error(failure, 500, "internal_error")
    assert failure.headers["access-control-allow-origin"] == ORIGIN
    combined = failure.text + invalid.text + caplog.text
    for secret in ["private-title", "private-token", "private-path", TOKEN]:
        assert secret not in combined


def test_unknown_routes_docs_and_unsupported_methods_are_protected():
    for path in ["/docs", "/redoc", "/openapi.json", "/api/v1/unknown"]:
        assert_error(request(path=path), 401, "unauthorized")
        assert_error(request(path=path, headers=AUTH), 404, "not_found")
    assert_error(request("POST", headers=AUTH), 405, "method_not_allowed")


def test_query_tokens_are_never_an_authentication_path():
    assert_error(request(path="/api/v1/ready?token=" + TOKEN), 401, "unauthorized")
    assert_error(
        request(path="/api/v1/ready?token=" + TOKEN, headers=AUTH), 400, "query_not_supported"
    )


def test_token_bucket_has_bounded_state_and_recovers_after_refill():
    now = [0.0]
    app = app_with_storage(replace(POLICY, burst=2, requests_per_second=1), clock=lambda: now[0])
    assert request(app=app, headers=AUTH).status_code == 200
    assert request(app=app, headers=AUTH).status_code == 200
    limited = request(app=app, headers=AUTH)
    assert_error(limited, 429, "rate_limited")
    assert limited.headers["retry-after"] == "1"
    now[0] = 1.0
    assert request(app=app, headers=AUTH).status_code == 200


def test_ready_before_lifespan_start_returns_503():
    app = app_with_storage(POLICY)

    async def run():
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app), base_url="http://127.0.0.1:43123"
        ) as client:
            return await client.get("/api/v1/ready", headers=AUTH)

    assert_error(asyncio.run(run()), 503, "not_ready")


@pytest.mark.parametrize("probe", [None, lambda: False])
def test_storage_must_be_configured_and_healthy_before_ready(probe):
    app = create_app(POLICY, storage_probe=probe)
    assert_error(request(app=app, headers=AUTH), 503, "storage_not_ready")


def test_storage_probe_failure_is_sanitized_and_does_not_block_the_event_loop():
    import threading

    owner = threading.get_ident()
    observed = []

    def probe():
        observed.append(threading.get_ident())
        raise RuntimeError("private-database-path")

    response = request(app=create_app(POLICY, storage_probe=probe), headers=AUTH)
    assert_error(response, 503, "storage_not_ready")
    assert "private-database-path" not in response.text
    assert observed and observed[0] != owner


def test_streamed_body_limits_timeout_and_remote_client_are_checked_before_routing():
    async def raw(chunks, *, client=("127.0.0.1", 1234), extra=(), delay=0):
        app = app_with_storage(replace(POLICY, body_timeout=0.01))
        messages = []
        position = 0

        async def receive():
            nonlocal position
            if delay:
                await asyncio.sleep(delay)
            body = chunks[position]
            position += 1
            return {"type": "http.request", "body": body, "more_body": position < len(chunks)}

        async def send(message):
            messages.append(message)

        scope = {
            "type": "http",
            "asgi": {"version": "3.0"},
            "method": "GET",
            "path": "/api/v1/ready",
            "query_string": b"",
            "headers": [
                (b"host", b"127.0.0.1:43123"),
                (b"authorization", b"Bearer " + TOKEN.encode()),
                *extra,
            ],
            "client": client,
        }
        await app(scope, receive, send)
        start = next(msg for msg in messages if msg["type"] == "http.response.start")
        body = b"".join(
            msg.get("body", b"") for msg in messages if msg["type"] == "http.response.body"
        )
        return start["status"], json.loads(body)["error"]["code"]

    assert asyncio.run(raw([b"x" * 10000, b"x" * 6385])) == (413, "body_too_large")
    assert asyncio.run(raw([b""], delay=0.02)) == (408, "body_timeout")
    assert asyncio.run(raw([b""], client=("192.0.2.1", 1234))) == (403, "client_denied")
    assert asyncio.run(raw([b""], extra=[(b"content-length", b"1")])) == (400, "invalid_length")
    assert asyncio.run(
        raw([b""], extra=[(b"content-length", b"0"), (b"transfer-encoding", b"chunked")])
    ) == (400, "ambiguous_length")
