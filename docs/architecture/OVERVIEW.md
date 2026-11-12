# Architecture

## Shape and dependency rule

A modular monolith runs as one Python backend beside one Tauri desktop process. React renders views; Rust supervises the service. SQLite is the local source of truth. No cloud service is on the core path. Components, class contracts, sequences, state machine and ERD are in [diagrams](diagrams/README.md).

Dependencies point inward: UI -> HTTP DTOs -> application use cases -> domain ports/rules. SQLAlchemy repositories and player adapters implement ports and are wired in `core`; domain imports neither. Single responsibility governs each module; new integrations implement narrow ports instead of editing core switches. Tests substitute clock/transport/unit-of-work; no speculative plugin loader or microservice split.

| Boundary / directory | Owns | Must not own |
|---|---|---|
| `apps/desktop` React | View state, typed API client, accessible dashboard | SQL, provider polling, projection rules |
| `apps/desktop` Tauri/Rust | Child lifecycle, private bootstrap, capabilities, credential bridge | Media matching or projection rules |
| `api` | Versioned routes, transport validation, auth/origin policy, error mapping | ORM business rules |
| `core` | Composition, config, shutdown, startup reconciliation | Generic dumping ground for domain behavior |
| `domain` | IDs, observation invariants, state/value types, ports | Network, ORM, framework imports |
| `ingestion` | Session binding, canonical hash, dedup, transactional orchestration | VLC response parsing |
| `projection` | Pure ordered reducers, active time, per-device progress | Direct HTTP or UI callbacks |
| `catalog` | Canonical/provisional playable identities, confirmation use case | Filename confidence guesses |
| `db`, `repositories` | Mapping, Alembic, UoW, queries, durable transactions | User-facing transport decisions |
| `connectors/simulation`, later `vlc` | Observe, normalize, session sequencing, bounded retries | Direct DB writes or completion policy |
| Later `matching`, `metadata` | Candidate proposals; provider caching/provenance | Silently confirming uncertain matches |

Deferred continuity/discovery/analytics/sync are logical boundaries only; create no runtime modules yet.

## Boundary contracts

- `PlaybackConnector.observe() -> AsyncIterator[PlaybackEvent]`, `status() -> ConnectorStatus`, `stop()`: implementations emit the shared schema. A separate optional `PlaybackController.open_and_seek(asset, position)` capability prevents assuming all observers can control players.
- `UnitOfWork`: begin/commit/rollback and event, session, asset, catalog, progress repositories. Application use cases control transactions, not HTTP handlers.
- `EventRepository.insert_if_absent(event, canonical_hash)` distinguishes duplicate, conflict, new. A database uniqueness constraint is authoritative under races.
- `ProjectionReducer.reduce(ordered_events, policy_version) -> SessionProjection`: pure and deterministic. `Clock` and `IdGenerator` are injected at boundaries, never called during replay.
- `CatalogResolver.resolve(source_asset) -> playable_id`: provisional identity is valid; confirmation is an explicit separate command. `MetadataProvider` is deferred until a real provider use case.

## Data flow and lifetime

1. Tauri acquires the single-instance lock, creates a 256-bit random runtime credential, starts its owned backend with a private inherited pipe, and waits for a structured readiness message including bound ephemeral port and process nonce. No token on argv, environment dumps, URL or disk. Bind port 0 to avoid port-probing races.
2. Backend opens the user-data SQLite database, checks migration/recovery, enables FK/WAL/busy timeout, reconciles interrupted sessions, and returns readiness only after database access succeeds. A mismatched schema fails closed with recovery instructions.
3. React receives bootstrap data through a restricted Tauri command and keeps credentials in memory. Authenticated loopback HTTP serves data. Initial dashboard polling every 2 s is adequate; no WebSocket requirement yet.
4. Connector submits normalized observations through the same ingestion use case used by HTTP (not necessarily a loopback round trip). Transaction resolves/provisions identity, inserts event, recomputes affected projections and commits before acknowledgement.
5. On shutdown stop intake, stop adapters, drain committed work, terminate owned backend gracefully then bounded kill. Never kill unrelated Python/VLC processes. Crashes are reconciled on the next launch with no fabricated intervals.

B-013 implements [private protocol v3](SIDECAR_PROTOCOL.md), [guarded storage](STORAGE.md) and authenticated API/storage readiness. Tauri supplies the data root and observed Origin; Python validates/migrates the database under an OS lease before acknowledging its loopback listener. No collection runs yet. Database ownership is enforced, while full single-instance activation/retry UX remains B-018.

B-014 implements the strict Pydantic v1 transport boundary and canonical hashing inside `ingestion`, outside pure domain. Both future HTTP and in-process producers share that boundary; [ADR-009](../decisions/ADR-009-event-validation-canonicalization.md) defines exact bytes and schema reconciliation. Storage-dependent session validation, atomic ingestion and projections remain B-015; no event route or collection runs yet.

The B-015 continuation wires atomic intake, pure reduction, recovery, paginated reads and manual catalog/confirmation as documented in [PLAYBACK_PIPELINE](PLAYBACK_PIPELINE.md). Earlier B-013/014 paragraphs above are historical slice boundaries. The desktop credential reads media and writes the manual catalog; it cannot impersonate an event producer. B-041 adds the explicitly enabled VLC worker and Connections control scope, described in [ADR-012](../decisions/ADR-012-opt-in-vlc-observation.md); normal startup still collects nothing, and live desktop verification remains open.

## HTTP design (implemented and planned)

`GET /health` gives minimal liveness only; all other routes including `/api/v1/ready` require auth. The public health response contains no DB path, version details, history or secrets. Planned routes:

| Route | Semantics |
|---|---|
| `POST /api/v1/playback-events` | One event <=16 KiB, transactional; 201 accepted, 200 identical duplicate, 409 ID/sequence/session-binding conflict, 422 invalid/version, 413 size, 503 retryable storage failure. |
| `GET /api/v1/sessions`, `/progress` | Cursor pagination, limit default 50/max 200; per-device projected summaries. |
| `GET /api/v1/connectors` | Sanitized health and observation freshness. |
| `POST /api/v1/media-items`, `/playable-items` | Offline manual catalog (P3). |
| `PUT /api/v1/source-assets/{id}/match` | Confirm a playable mapping and reproject atomically (P3). |
| `POST /api/v1/source-assets/{id}/resume` | Explicit user command, scoped control capability (P5); accept structured arguments, never raw command lines. |

Error shape: `{ "error": { "code": "event_conflict", "message": "...", "correlation_id": "uuid" } }`. No request body or secrets in errors. Future extension pairing needs a separate persisted writer-scoped credential, explicit consent and exact extension origin; the runtime desktop token is never reused for extension pairing.

## Security and storage boundaries

Authenticated loopback is defense against unrelated websites, not protection from a fully compromised OS user. Validate Host to resist DNS rebinding and Origin on browser requests; reject unexpected or `null` origins, allow absent Origin only with credentials for native/internal clients. Derive exact Tauri production origin from a tested Windows build; do not assume development origins are production origins. CORS does not replace authentication. Apply CSP, disable remote web content, restrict native commands and assets, and avoid direct filesystem exposure. Persistent VLC secrets belong in Windows Credential Manager through a narrow credential port; DB stores nonsecret configuration only.

DB lives beneath the OS-provided application data directory, never the repository/install path. It is not encrypted in the first milestone: rely on OS account/file permissions and disclose this limitation. Use consistent SQLite online backup APIs; copying only the main file while WAL is active is unsafe. No automatic data pruning; append-only applies within the retained dataset, while future explicit user deletion must remove derived/raw records together under a documented retention policy.

## Sources and proof limits

Current VLC composition adds [ADR-014](../decisions/ADR-014-remembered-vlc-tracking.md): `AutomaticVlc` owns remembered consent, a narrow Windows credential port, and explicit normal-launch preferences setup; `VlcConnection` still owns observation/normalization/intake. Data-root JSON contains only nonsecret settings, so no database migration is needed. Existing source-asset file metadata powers authenticated session/progress details without changing the canonical event contract. Shutdown preserves consent while Pause/Forget revoke collection. The collector runs only within MediaMark's lifetime.

Checked 2026-10-27: [Tauri Windows prerequisites](https://v2.tauri.app/start/prerequisites/) require the Windows toolchain/WebView2; [external binaries](https://v2.tauri.app/develop/sidecar/) support bundling per-target sidecars but do not establish a working Python packaging solution. [VideoLAN request documentation](https://github.com/videolan/vlc/blob/master/share/lua/http/requests/README.txt) documents status, open and seek commands. These are design inputs; neither a particular VLC release nor a packaged MediaMark build has been tested. Freeze an actual version matrix in the Phase 5 probe.

## Local import/player boundary

`local_media` owns reviewed import commands and one in-app observation actor; its repository uses the existing thread-owned UoW. Local/VLC adapters share only validated file identity, device and normal intake/projections. Rust grants exact imported-file asset access; React observes HTML media state, not a second persistence engine. No schema migration or domain policy change. See [ADR-018](../decisions/ADR-018-local-import-and-playback.md).

## Grouped local library and player tools

ADR-021 adds bounded read projections in LocalMediaRepository, detached through LocalMediaService to authenticated library routes. LibraryBrowser owns shelves/search/season details; PlayerTools owns media-element controls and session-only caption tracks. LocalPlayer drains/closes its publisher before manual numeric episode navigation. No domain/event/schema change or metadata service is required. See [ADR-021](../decisions/ADR-021-grouped-library-and-player-tools.md).
