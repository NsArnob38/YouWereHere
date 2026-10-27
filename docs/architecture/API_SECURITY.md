# Local API and security boundary — B-012

Implemented transport: FastAPI behind pure ASGI guards; one Uvicorn asyncio/h11 thread on one socket bound to `127.0.0.1:0`. The same socket is passed into Uvicorn; no free-port probing/rebind. Windows uses exclusive address ownership. No reload, worker subprocesses, forwarded-header trust, server-identifying header, access log or Swagger/OpenAPI endpoints are enabled. Core composition may import transport frameworks; domain rules must not.

## Current API

| Route | Credential | Result |
|---|---|---|
| `GET /health` | Public, still subject to Host/Origin/client/limits | `{"status":"ok"}` only; no paths, PID, port, versions or history. |
| `GET /api/v1/ready` | Runtime bearer + `status:read` | `{"status":"ready","components":{"api":"ready","storage":"not_configured"}}` after API lifespan startup; otherwise 503. |
| Browser `OPTIONS` | No bearer; exact permitted Origin/GET/request headers; empty body | 204 narrow preflight; never reads or changes application data. |
| Other routes/methods | Credential required before routing | Sanitized 404/405; no catalog, ingestion or persistence endpoints yet. |

Readiness is API-foundation readiness, not storage or tracking completion. B-013 must add actual migration/database checks before reporting storage ready. Health/readiness accept no query parameters; URL tokens never authenticate. No token is returned by any HTTP route. Browser credentials come from the restricted native bootstrap command and remain in memory.

## Request processing

1. One per-service token bucket: burst 100, refill 50 requests/s, no per-IP dictionary. All HTTP attempts count. Exhaustion returns 429 with `Retry-After: 1`.
2. Decoded headers: at most 64 fields / 8192 bytes of names+values. Duplicate Host, Origin, Authorization, Content-Length or Transfer-Encoding is rejected. These application limits supplement h11's 8192-byte incomplete-header parser limit.
3. Exact Host must be `127.0.0.1:<this listener's port>`. No `localhost`, omitted/wrong port, DNS alias or forwarded-host override. Actual ASGI peer must be IPv4 `127.0.0.1`; forwarded headers are never trusted.
4. If Origin exists, it must equal the process's one approved origin. A native request may omit Origin but still needs authentication for private routes. `null`, suffix tricks, trailing slash, foreign origins and the other build mode are rejected.
5. A validated bodyless browser preflight may return without authentication. It allows only GET and requested headers from `{authorization, content-type}`. No wildcard or cookie credentials. A preflight grant does not authorize the subsequent request.
6. All remaining routes except exact GET `/health` require a single Bearer credential compared in constant time. The runtime credential currently grants only `status:read`; missing scope denies `/api/v1/ready`. Future write routes must explicitly enforce their own scopes when implemented; no write API exists now.
7. Validate request framing/declared length and read at most 16384 body bytes under a 2 s total read budget. Count streamed chunks too; no large body is routed or Pydantic-validated first. CL/TE ambiguity is rejected. Unauthorized bodies are not consumed by application routing.
8. Route and validate input. Application errors use a stable code/message plus a new server-generated correlation UUID; validation details, exception text, supplied request IDs, query strings and bodies are not echoed.

Every application response adds `Cache-Control: no-store`, `X-Content-Type-Options: nosniff` and `X-Correlation-ID`. An exact valid Origin receives only itself in Access-Control-Allow-Origin plus `Vary: Origin`; foreign origins receive no CORS grant. Early rate/header denials do not add CORS. HTTP parser/concurrency rejection occurs outside ASGI and may use Uvicorn's minimal plain-text 400/503 response rather than this JSON envelope.

## Errors and privacy

Error body: `{"error":{"code":"unauthorized","message":"A valid runtime credential is required.","correlation_id":"uuid"}}`. Codes cover auth/scope/host/origin, ambiguous headers/framing, size, timeout, rate, route/method, input validation, readiness and internal error. 401 carries `WWW-Authenticate: Bearer`. Unhandled application errors log only the fixed `request_failed` label and correlation UUID; no traceback, path, token, title or body. Access logs and persistent log files are not enabled. No telemetry/exporter is configured.

The threat boundary resists unrelated browser pages, accidental LAN exposure and callers without the runtime capability. It does not defend against a compromised same-user OS process that can read memory or replace installed binaries. Loopback HTTP is unencrypted; no public listener, cloud account or credential in environment/argv is introduced. This milestone has no database and cannot prove a database write policy; tests instead verify denied requests do not reach a test mutation handler.

## Origins and desktop connection

Tauri uses `useHttpsScheme=false` on Windows. Bootstrap waits for the main page's finished-load event and derives the URL origin from that event. Only `http://tauri.localhost` (release) or `http://127.0.0.1:1420` (development) is accepted; each service enables one. The native release smoke verifies the resulting production allowlist using real HTTP. Rendering and native JS IPC/CORS end-to-end remain a separate visual/UI gate.

Production CSP permits `http://127.0.0.1:*` because the service port is ephemeral, with no other network host granted. `api_bootstrap` returns only a fixed-loopback URL generated from the validated port and its credential. The frontend also validates the URL before sending Authorization, disables redirects/cookies/referrers, uses no-store caching, and validates readiness JSON. Tokens are never put in browser storage. Sidecar messages use [private protocol v2](SIDECAR_PROTOCOL.md); the REST API remains v1.

## Validation and remaining scope

ASGI tests cover hostile Host/Origin/auth/scope/preflight/header/body/stream/timeout/rate/exception paths. Protocol tests inject the service factory so unit tests bind no sockets. Source/frozen integration tests exercise real loopback HTTP and EOF cleanup. Rust tests consume the actual bootstrap URL/credential and verify 200 versus 401. Native portable smoke checks its listener's IPv4 address and production-only Origin behavior. Frontend tests mock IPC/fetch and do not prove webview rendering.

No event DTO/ingestion, catalog, database, migrations, player adapter, extension pairing, durable credentials, full single-instance/retry UI or clean-VM release proof is added here. See [B-012 report](../planning/B012_API_REPORT.md). Primary references: [FastAPI explicit CORS](https://fastapi.tiangolo.com/tutorial/cors/), [Tauri Windows scheme](https://v2.tauri.app/start/migrate/from-tauri-1/), [Tauri application ACLs](https://v2.tauri.app/security/capabilities/). Uvicorn startup/socket behavior was also inspected in the installed pinned 0.54.0 source.
