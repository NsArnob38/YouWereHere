"""Pure ASGI guards around the local API, before routing or body validation."""

from __future__ import annotations

import asyncio
import hmac
import logging
import re
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from uuid import uuid4

from starlette.responses import JSONResponse, Response
from starlette.types import ASGIApp, Message, Receive, Scope, Send

ALLOWED_ORIGINS = frozenset({"http://127.0.0.1:1420", "http://tauri.localhost"})
YOUTUBE_TITLE_HEADER = b"x-mediamark-youtube-title"
YOUTUBE_CHANNEL_HEADER = b"x-mediamark-youtube-channel"
YOUTUBE_CATEGORY_HEADER = b"x-mediamark-youtube-category"
YOUTUBE_DESCRIPTION_HEADER = b"x-mediamark-youtube-description"
YOUTUBE_METADATA_HEADERS = (
    YOUTUBE_TITLE_HEADER, YOUTUBE_CHANNEL_HEADER, YOUTUBE_CATEGORY_HEADER, YOUTUBE_DESCRIPTION_HEADER,
)
EPISODE_PATH = "/api/v1/episode-observations"
EPISODE_PAGE_HEADER = b"x-mediamark-episode-page"
EPISODE_TITLE_HEADER = b"x-mediamark-episode-title"
EPISODE_COVERS_PATH = "/api/v1/episode-covers"
EPISODE_KEY_HEADER = b"x-mediamark-episode-key"
logger = logging.getLogger("mediamark.api")


@dataclass(frozen=True)
class Credential:
    token: str = field(repr=False)
    scopes: frozenset[str] = frozenset({"status:read"})
    device_id: str | None = None
    connector_instance_id: str | None = None

    def __post_init__(self):
        if not re.fullmatch(r"[0-9a-f]{64}", self.token):
            raise ValueError("invalid_runtime_credential")


@dataclass(frozen=True)
class SecurityPolicy:
    port: int
    origin: str
    credential: Credential = field(repr=False)
    max_body_bytes: int = 16 * 1024
    max_header_bytes: int = 8192
    max_header_count: int = 64
    body_timeout: float = 2.0
    burst: int = 100
    requests_per_second: float = 50.0

    def __post_init__(self):
        if not 1 <= self.port <= 65535 or self.origin not in ALLOWED_ORIGINS:
            raise ValueError("invalid_local_api_policy")


class TokenBucket:
    """One bounded bucket per process; no unbounded client/IP dictionary."""

    def __init__(self, policy: SecurityPolicy, clock: Callable[[], float]):
        self.capacity = policy.burst
        self.rate = policy.requests_per_second
        self.tokens = float(self.capacity)
        self.clock = clock
        self.updated = clock()

    def consume(self) -> bool:
        now = self.clock()
        self.tokens = min(self.capacity, self.tokens + max(0, now - self.updated) * self.rate)
        self.updated = now
        if self.tokens < 1:
            return False
        self.tokens -= 1
        return True


def error_response(status: int, code: str, message: str, correlation_id: str) -> JSONResponse:
    return JSONResponse(
        {"error": {"code": code, "message": message, "correlation_id": correlation_id}},
        status_code=status,
    )


class SecurityMiddleware:
    def __init__(
        self,
        app: ASGIApp,
        policy: SecurityPolicy,
        clock: Callable[[], float] = time.monotonic,
        browser_writer: Callable[[], tuple[str, Credential] | None] | None = None,
        episode_writer: Callable[[], tuple[str, Credential] | None] | None = None,
    ):
        self.app = app
        self.policy = policy
        self.limiter = TokenBucket(policy, clock)
        self.browser_writer = browser_writer
        self.episode_writer = episode_writer

    async def __call__(self, scope: Scope, receive: Receive, send: Send):
        if scope["type"] == "websocket":
            await send({"type": "websocket.close", "code": 1008})
            return
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        correlation = str(uuid4())
        scope.setdefault("state", {})["correlation_id"] = correlation
        cors_origin: str | None = None
        started = False

        async def guarded_send(message: Message):
            nonlocal started
            if message["type"] == "http.response.start":
                started = True
                headers = list(message.get("headers", []))
                headers.extend(
                    [
                        (b"cache-control", b"no-store"),
                        (b"x-content-type-options", b"nosniff"),
                        (b"x-correlation-id", correlation.encode("ascii")),
                    ]
                )
                if cors_origin:
                    headers.extend(
                        [
                            (b"access-control-allow-origin", cors_origin.encode("ascii")),
                            (b"vary", b"Origin"),
                        ]
                    )
                message = {**message, "headers": headers}
            await send(message)

        async def reject(status: int, code: str, message: str):
            response = error_response(status, code, message, correlation)
            if status == 401:
                response.headers["WWW-Authenticate"] = "Bearer"
            if status == 429:
                response.headers["Retry-After"] = "1"
            await response(scope, receive, guarded_send)

        if not self.limiter.consume():
            await reject(429, "rate_limited", "Request limit reached. Retry shortly.")
            return
        headers = scope.get("headers", [])
        if (
            len(headers) > self.policy.max_header_count
            or sum(len(key) + len(value) for key, value in headers) > self.policy.max_header_bytes
        ):
            await reject(431, "headers_too_large", "Request headers exceed the limit.")
            return

        values: dict[bytes, list[bytes]] = {}
        for key, value in headers:
            values.setdefault(key.lower(), []).append(value)
        for key in (
            b"host",
            b"origin",
            b"authorization",
            b"content-length",
            b"transfer-encoding",
            *YOUTUBE_METADATA_HEADERS,
            EPISODE_TITLE_HEADER,
            EPISODE_PAGE_HEADER,
            EPISODE_KEY_HEADER,
        ):
            if len(values.get(key, [])) > 1:
                await reject(
                    400, "ambiguous_headers", "Duplicate security headers are not allowed."
                )
                return
        if values.get(b"host") != [f"127.0.0.1:{self.policy.port}".encode("ascii")]:
            await reject(403, "host_denied", "Request host is not allowed.")
            return
        client = scope.get("client")
        if not client or client[0] != "127.0.0.1":
            await reject(403, "client_denied", "Only local clients are allowed.")
            return
        origins = values.get(b"origin")
        credential = self.policy.credential
        path = scope["path"]
        writer_for_path = {
            "/api/v1/playback-events": self.browser_writer,
            EPISODE_PATH: self.episode_writer,
            EPISODE_COVERS_PATH: self.episode_writer,
        }.get(path)
        writer = writer_for_path() if writer_for_path else None
        if origins is not None:
            if origins == [self.policy.origin.encode("ascii")]:
                cors_origin = self.policy.origin
            elif (
                writer
                and origins == [writer[0].encode("ascii")]
                and scope["method"] in {"POST", "OPTIONS"}
            ):
                cors_origin, credential = writer
            else:
                await reject(403, "origin_denied", "Request origin is not allowed.")
                return
        browser_event = credential is not self.policy.credential
        browser_headers = ()
        if browser_event:
            browser_headers = {
                EPISODE_PATH: (EPISODE_TITLE_HEADER, EPISODE_PAGE_HEADER),
                EPISODE_COVERS_PATH: (EPISODE_KEY_HEADER,),
            }.get(path, YOUTUBE_METADATA_HEADERS)
        private_headers = (*YOUTUBE_METADATA_HEADERS, EPISODE_TITLE_HEADER, EPISODE_PAGE_HEADER, EPISODE_KEY_HEADER)
        if any(header in values and header not in browser_headers for header in private_headers):
            await reject(403, "scope_denied", "This metadata requires an approved browser writer.")
            return

        if scope["method"] == "OPTIONS":
            allowed_headers = [b"authorization", b"content-type"]
            allowed_headers.extend(browser_headers)
            if (
                values.get(b"content-length") not in (None, [b"0"])
                or b"transfer-encoding" in values
            ):
                await reject(400, "invalid_preflight", "Preflight requests must have no body.")
                return
            requested_methods = values.get(b"access-control-request-method")
            allowed_method = (
                b"POST" if path in {"/api/v1/playback-events", EPISODE_PATH, EPISODE_COVERS_PATH}
                else b"GET"
            )
            if re.fullmatch(r"/api/v1/sessions/[0-9a-f-]{36}/resume", scope["path"]):
                allowed_method = b"POST"
            catalog_write = (
                scope["path"] in {"/api/v1/media-items", "/api/v1/playable-items"}
                or bool(re.fullmatch(r"/api/v1/(media-items|playable-items)/[^/]+", scope["path"]))
                or bool(re.fullmatch(r"/api/v1/source-assets/[^/]+/match", scope["path"]))
            )
            if catalog_write:
                allowed_method = (
                    b"POST"
                    if scope["path"] in {"/api/v1/media-items", "/api/v1/playable-items"}
                    else b"PUT"
                )
            if scope["path"] in {
                "/api/v1/connectors/vlc/enable",
                "/api/v1/connectors/vlc/disable",
                "/api/v1/connectors/vlc/automatic/setup",
                "/api/v1/connectors/vlc/automatic/start",
                "/api/v1/connectors/vlc/automatic/forget",
                "/api/v1/connectors/youtube/approve",
                "/api/v1/connectors/youtube/remember",
                "/api/v1/connectors/youtube/connect",
                "/api/v1/connectors/youtube/disconnect",
                "/api/v1/account/sign-in",
                "/api/v1/account/sign-up",
                "/api/v1/account/refresh",
                "/api/v1/account/sign-out",
                "/api/v1/account/google-start",
                "/api/v1/account/google-cancel",
            }:
                allowed_method = b"POST"
            requested_headers = values.get(b"access-control-request-headers", [b""])
            if (
                scope["path"] == "/api/v1/local-media/import"
                or re.fullmatch(
                    r"/api/v1/local-media/[0-9a-f-]{36}/(play|vlc|prepare|stream)", scope["path"]
                )
                or re.fullmatch(
                    r"/api/v1/local-media/[0-9a-f-]{36}/stream/[0-9a-f-]{36}/close", scope["path"]
                )
                or re.fullmatch(
                    r"/api/v1/local-playback/[0-9a-f-]{36}/(observations|close)", scope["path"]
                )
                or re.fullmatch(r"/api/v1/local-playback/from-history/[0-9a-f-]{36}", scope["path"])
            ):
                allowed_method = b"POST"
            if len(requested_headers) != 1:
                await reject(400, "invalid_preflight", "Invalid preflight request.")
                return
            requested = {
                part.strip().lower() for part in requested_headers[0].split(b",") if part.strip()
            }
            if (
                not cors_origin
                or requested_methods != [allowed_method]
                or not requested <= set(allowed_headers)
            ):
                await reject(403, "preflight_denied", "Preflight request is not allowed.")
                return
            # Preflight exposes no application data and does not carry a bearer token.
            await Response(
                status_code=204,
                headers={
                    "Access-Control-Allow-Methods": allowed_method.decode("ascii"),
                    "Access-Control-Allow-Headers": b", ".join(allowed_headers).decode("ascii"),
                    "Access-Control-Max-Age": "60",
                },
            )(scope, receive, guarded_send)
            return

        public_health = scope["path"] == "/health" and scope["method"] == "GET"
        if not public_health:
            provided = values.get(b"authorization", [b""])[0]
            scheme, separator, token = provided.partition(b" ")
            valid = (
                scheme.lower() == b"bearer"
                and separator
                and hmac.compare_digest(token, credential.token.encode("ascii"))
            )
            if not valid:
                await reject(401, "unauthorized", "A valid runtime credential is required.")
                return
            if scope["path"] == "/api/v1/ready" and "status:read" not in credential.scopes:
                await reject(403, "scope_denied", "Credential lacks the required scope.")
                return
            required = {
                "/api/v1/playback-events": "events:write",
                EPISODE_PATH: "episodes:write",
                EPISODE_COVERS_PATH: "episodes:write",
                "/api/v1/sessions": "media:read",
                "/api/v1/progress": "media:read",
                "/api/v1/youtube/category-history": "media:read",
            }.get(scope["path"])
            if path.startswith(EPISODE_COVERS_PATH + "/"):
                required = "media:read"
            if scope["path"] == "/api/v1/account" or scope["path"].startswith("/api/v1/account/"):
                required = "account:manage"
            if re.fullmatch(r"/api/v1/sessions/[^/]+/resume", scope["path"]):
                required = "playback:control"
            if scope["path"] in {"/api/v1/connectors", "/api/v1/connectors/youtube"}:
                required = "media:read"
            elif scope["path"].startswith("/api/v1/youtube/thumbnails/"):
                required = "media:read"
            elif scope["path"].startswith("/api/v1/connectors/"):
                required = "connectors:write"
            if scope["path"].startswith("/api/v1/catalog/"):
                required = "media:read"
            elif scope["path"].startswith(
                ("/api/v1/media-items", "/api/v1/playable-items", "/api/v1/source-assets/")
            ):
                required = "catalog:write"
            if scope["path"] == "/api/v1/local-media":
                required = "media:read"
            elif scope["path"] == "/api/v1/local-library" or scope["path"].startswith(
                "/api/v1/local-library/"
            ):
                required = "media:read"
            elif scope["path"] == "/api/v1/local-media/import":
                required = "catalog:write"
            elif re.fullmatch(r"/api/v1/local-media/[^/]+/vlc", scope["path"]):
                required = "playback:control"
            elif scope["path"].startswith(("/api/v1/local-media/", "/api/v1/local-playback/")):
                required = "local:play"
            if required and required not in credential.scopes:
                await reject(403, "scope_denied", "Credential lacks the required scope.")
                return
        scope["state"]["credential"] = credential
        if scope["path"] in {"/health", "/api/v1/ready"} and scope.get("query_string"):
            await reject(400, "query_not_supported", "This endpoint accepts no query parameters.")
            return

        lengths = values.get(b"content-length")
        transfers = values.get(b"transfer-encoding")
        if transfers is not None and (transfers != [b"chunked"] or lengths is not None):
            await reject(400, "ambiguous_length", "Ambiguous request framing is not allowed.")
            return
        declared: int | None = None
        if lengths:
            if not re.fullmatch(rb"[0-9]{1,10}", lengths[0]):
                await reject(400, "invalid_length", "Invalid request length.")
                return
            declared = int(lengths[0])
            if declared > self.policy.max_body_bytes:
                await reject(413, "body_too_large", "Request body exceeds the limit.")
                return
        body = bytearray()
        try:
            async with asyncio.timeout(self.policy.body_timeout):
                while True:
                    message = await receive()
                    if message["type"] == "http.disconnect":
                        await reject(400, "client_disconnected", "Request was interrupted.")
                        return
                    chunk = message.get("body", b"")
                    if len(body) + len(chunk) > self.policy.max_body_bytes:
                        await reject(413, "body_too_large", "Request body exceeds the limit.")
                        return
                    body.extend(chunk)
                    if not message.get("more_body", False):
                        break
        except TimeoutError:
            await reject(408, "body_timeout", "Request body timed out.")
            return
        if declared is not None and declared != len(body):
            await reject(400, "invalid_length", "Request body length does not match its header.")
            return
        delivered = False

        async def replay_receive() -> Message:
            nonlocal delivered
            if not delivered:
                delivered = True
                return {"type": "http.request", "body": bytes(body), "more_body": False}
            return await receive()

        try:
            await self.app(scope, replay_receive, guarded_send)
        except Exception:
            # Deliberately omit exception text/traceback, URL, headers and body.
            logger.error("request_failed correlation_id=%s", correlation)
            if not started:
                await reject(500, "internal_error", "The request could not be completed.")
            else:
                await send({"type": "http.response.body", "body": b"", "more_body": False})
