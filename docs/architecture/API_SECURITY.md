# Local API and security boundary — B-012

Implemented transport: FastAPI behind pure ASGI guards; one Uvicorn asyncio/h11 thread on one socket bound to `127.0.0.1:0`. The same socket is passed into Uvicorn; no free-port probing/rebind. Windows uses exclusive address ownership. No reload, worker subprocesses, forwarded-header trust, server-identifying header, access log or Swagger/OpenAPI endpoints are enabled. Core composition may import transport frameworks; domain rules must not.

## Current API

B-041 adds `GET /api/v1/connectors` with `media:read` and exact POST enable/disable routes under `/api/v1/connectors/vlc/` with `connectors:write`. The trusted desktop runtime token gains that control scope, while event writes remain separately bound/scoped. The enable body uses SecretStr validation and is never returned/logged; it is not persisted. See [ADR-012](../decisions/ADR-012-opt-in-vlc-observation.md). A 202 response means connecting, not verified playback; only subsequent worker observations establish connected status.

| Route | Credential | Result |
|---|---|---|
| `GET /health` | Public, still subject to Host/Origin/client/limits | `{"status":"ok"}` only; no paths, PID, port, versions or history. |
| `GET /api/v1/ready` | Runtime bearer + `status:read` | `{"status":"ready","components":{"api":"ready","storage":"ready"}}` only after API/storage validation; otherwise 503. |
| Browser `OPTIONS` | No bearer; exact Origin, route-specific method and requested headers; empty body | 204 narrow preflight; never reads or changes application data. |
| Playback/catalog routes | Explicit read/write scopes; event writer bound to device/connector | See [current pipeline](PLAYBACK_PIPELINE.md) for routes, scopes, pagination and sanitized errors. |
| Other routes/methods | Credential required before routing | Sanitized routing/validation failure; no arbitrary command or filesystem API. |

Readiness now includes B-013's actual migration/schema/database checks, not playback tracking. Live storage probes run off the event loop and fail with sanitized `storage_not_ready`/503. Health/readiness accept no query parameters; URL tokens never authenticate. No token/path is returned over HTTP. Browser credentials come from restricted native bootstrap and remain in memory. Details: [storage contract](STORAGE.md).

## Request processing

1. One per-service token bucket: burst 100, refill 50 requests/s, no per-IP dictionary. All HTTP attempts count. Exhaustion returns 429 with `Retry-After: 1`.
2. Decoded headers: at most 64 fields / 8192 bytes of names+values. Duplicate Host, Origin, Authorization, Content-Length or Transfer-Encoding is rejected. These application limits supplement h11's 8192-byte incomplete-header parser limit.
3. Exact Host must be `127.0.0.1:<this listener's port>`. No `localhost`, omitted/wrong port, DNS alias or forwarded-host override. Actual ASGI peer must be IPv4 `127.0.0.1`; forwarded headers are never trusted.
4. If Origin exists, it must equal the process's one approved origin. A native request may omit Origin but still needs authentication for private routes. `null`, suffix tricks, trailing slash, foreign origins and the other build mode are rejected.
5. A validated bodyless browser preflight may return without authentication. It allows GET for reads, POST for exact create/intake routes and PUT for catalog/confirmation paths, with requested headers from `{authorization, content-type}`. No wildcard or cookie credentials. A preflight grant does not authorize the subsequent request.
6. All remaining routes except exact GET `/health` require a single Bearer credential compared in constant time. The runtime credential currently grants only `status:read`; missing scope denies `/api/v1/ready`. Future write routes must explicitly enforce their own scopes when implemented; no write API exists now.
7. Validate request framing/declared length and read at most 16384 body bytes under a 2 s total read budget. Count streamed chunks too; no large body is routed or Pydantic-validated first. CL/TE ambiguity is rejected. Unauthorized bodies are not consumed by application routing.
8. Route and validate input. Application errors use a stable code/message plus a new server-generated correlation UUID; validation details, exception text, supplied request IDs, query strings and bodies are not echoed.

Every application response adds `Cache-Control: no-store`, `X-Content-Type-Options: nosniff` and `X-Correlation-ID`. An exact valid Origin receives only itself in Access-Control-Allow-Origin plus `Vary: Origin`; foreign origins receive no CORS grant. Early rate/header denials do not add CORS. HTTP parser/concurrency rejection occurs outside ASGI and may use Uvicorn's minimal plain-text 400/503 response rather than this JSON envelope.

## Errors and privacy

Error body: `{"error":{"code":"unauthorized","message":"A valid runtime credential is required.","correlation_id":"uuid"}}`. Codes cover auth/scope/host/origin, ambiguous headers/framing, size, timeout, rate, route/method, input validation, readiness and internal error. 401 carries `WWW-Authenticate: Bearer`. Unhandled application errors log only the fixed `request_failed` label and correlation UUID; no traceback, path, token, title or body. Access logs and persistent log files are not enabled. No telemetry/exporter is configured.

The boundary resists unrelated browser pages, accidental LAN exposure and callers without the runtime capability. It does not defend against compromised same-user processes. Loopback HTTP is unencrypted; there is no public listener, cloud account or credential in environment/argv. B-013 also verifies denied requests do not reach a test mutation handler backed by a real database and leave it unchanged. There are still no production write routes.

## Origins and desktop connection

Tauri uses `useHttpsScheme=false` on Windows. Bootstrap waits for the main page's finished-load event and derives the URL origin from that event. Only `http://tauri.localhost` (release) or `http://127.0.0.1:1420` (development) is accepted; each service enables one. The native release smoke verifies the resulting production allowlist using real HTTP. Rendering and native JS IPC/CORS end-to-end remain a separate visual/UI gate.

Production CSP permits `http://127.0.0.1:*` for the ephemeral port, with no other network host granted. `api_bootstrap` returns only the fixed-loopback URL and credential. The frontend validates both API and storage readiness, uses no-store and disables redirects/cookies/referrers. Tokens never enter browser storage. [Private protocol v3](SIDECAR_PROTOCOL.md) additionally conveys a non-secret data root; REST remains v1.

## Validation and remaining scope

B-042 adds `playback:control` to the desktop bootstrap and exact POST preflight for `/api/v1/sessions/{canonical-uuid}/resume`. It requires an empty body/no query and resolves paths/offsets only from saved context. Read/catalog/connector credentials alone cannot issue this action. Replies expose only fixed result/error and verified offset, no path/secret. Player credentials stay in the existing transport; HTTPX diagnostics omit private command URL arguments. See ADR-017. This is separate from `events:write` and cannot submit arbitrary events/player commands.

Current remembered VLC routes (ADR-014): `POST /api/v1/connectors/vlc/automatic/setup` accepts strict port/SecretStr input; `POST .../automatic/start` and `POST .../automatic/forget` require empty bodies. All require `connectors:write`, reject queries and use exact POST preflight entries. Existing `POST .../disable` persists disabled consent. `GET /api/v1/connectors` exposes only state, consent, credential-presence flag and fixed diagnostics under `media:read`, never credential content. Media rows can include private `file_path`; canonical event payloads do not. Application files contain no VLC password; VLC retains its own previously saved password in its own preferences. The runtime bearer token is never persisted.

ASGI tests cover hostile Host/Origin/auth/scope/preflight/header/body/stream/timeout/rate/exception paths. Protocol tests inject the service factory so unit tests bind no sockets. Source/frozen integration tests exercise real loopback HTTP and EOF cleanup. Rust tests consume the actual bootstrap URL/credential and verify 200 versus 401. Native portable smoke checks its listener's IPv4 address and production-only Origin behavior. Frontend tests mock IPC/fetch and do not prove webview rendering.

B-013 adds storage/migrations; event DTO/ingestion, catalog API, players, pairing, durable credentials, full single-instance/retry UI and clean-VM proof are still absent. See historical [B-012 report](../planning/B012_API_REPORT.md) and current [B-013 report](../planning/B013_STORAGE_REPORT.md). Primary references: [FastAPI explicit CORS](https://fastapi.tiangolo.com/tutorial/cors/), [Tauri Windows scheme](https://v2.tauri.app/start/migrate/from-tauri-1/), [Tauri application ACLs](https://v2.tauri.app/security/capabilities/). Uvicorn behavior was inspected in the pinned 0.54.0 source.

## Explicit local playback

`/api/v1/local-media` lists require media:read, imports catalog:write, native file resolution/start/observations/close local:play, and VLC handoff playback:control. File resolution returns only a validated path through authenticated loopback; Rust grants a single-file asset scope. Playback URLs contain no API token. No unauthenticated HTTP media route or folder wildcard exists. Samples exclude paths/titles; errors remain sanitized. See ADR-018.

## Audio compatibility preparation

Authenticated local:play POST `/api/v1/local-media/{asset}/prepare` accepts no body/query or arbitrary path. GET `/preparation` exposes state only. GET `/file` returns only the selected original or verified generated cache file for native per-file asset grants. Existing CORS/Host/body/rate rules remain. Conversion launches fixed installed VLC argv without a shell, source logs, credentials or external listener. It is owned by the sidecar Job, not a breakaway player. Raw events retain original asset identity.

## Grouped library reads (ADR-021)

GET `/api/v1/local-library` accepts only bounded `search`, optional `kind=series|movie`, UUID `cursor` and `limit=1..100`; GET `/{group}` accepts only `season=0..9999`, UUID cursor and `limit=1..200`. Both require `media:read`. GET `/api/v1/local-media/{asset}/neighbors` requires existing `local:play` scope and no query/body. Canonical UUIDs and filtered cursor anchors are validated; replies contain titles/IDs/order/progress, no file paths. Local caption Blob URLs are permitted only by media-src, with explicit selection, text sanitation and lifetime revocation; no network provider or directory grant.
