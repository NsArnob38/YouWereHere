# Current playback and catalog boundary

Foundation implemented on 2026-10-28, with opt-in VLC observation added 2026-10-29. See [event contract](../../packages/event-contracts/README.md), [storage](STORAGE.md) and ADR-010/011/012. User desktop collection verification remains open; the adapter's synthetic/HTTP/Windows evidence is recorded separately.

## Modules and transactions

B-042 resume uses a typed saved-target repository read, discards its UoW, then serialized VLC control. Drain pending evidence and commit a qualified observation disconnect before control; normal polling afterward creates a fresh snapshot. This excludes the controlled pause interval from active time and avoids intermediate open-at-zero progress. Command acknowledgements never directly update projections or rewrite events. See [ADR-017](../decisions/ADR-017-verified-vlc-resume.md).

`ingestion/events.py` validates transport and `canonical.py` supplies immutable content identity. `ingestion/service.py` injects UoW, clock, IDs and reducer. Domain dataclasses are framework-free; `projection/reducer.py` has no HTTP/ORM/provider dependencies. UoW-bound `repositories/playback.py` implements stored-context checks and writes. `catalog/service.py` and `repositories/catalog.py` own explicit manual commands and confirmation revisions. API routes move synchronous work to worker threads.

Each intake checks credential binding and enabled connector ownership; then checks event ID/hash, recovery closure, immutable session/source binding, sequence uniqueness and monotonic neighbors. It creates missing provisional source/playable records, appends canonical JSON/scalars/receipt ordinal, recomputes session and affected playable/device progress, and commits once. A duplicate preserves ordinal/receipt/projections. Failed validation, reducer, constraints or commit leaves no partially accepted event. SQLite uniqueness and the owned writer UoW remain final concurrency controls. The initial limit is 100000 observations per session; producers must start another epoch before that limit, and no active interval bridges epochs.

Replay orders by sequence, excludes terminal suffixes and uses stored recovery boundaries/current source mappings. It preserves last non-null position and selects the known-position session with greatest first-ingest ordinal, while maintaining completion history separately. Progress timestamps come from selected position evidence's receipt, never the replay execution clock. Policy metadata records version 1 and gap/tolerance constants. Explicit maintenance replay is internal, transactional and has no HTTP route. Current full-session/playable recomputation and query diagnostics are not a performance claim for long histories.

Before starting HTTP, the service records recovery prefixes for pending/playing/paused sessions and rebuilds their projections. It fabricates no raw playback events or playing time. Retrying an old ID still succeeds; new observations for recovered sessions return `session_closed`. Native restart creates a fresh runtime token and reuses only the owned validated data root/origin.

## HTTP surface

All routes below require exact Host/Origin policy and bearer auth; only minimal `/health` is public. Desktop bootstrap grants `status:read`, `media:read`, `catalog:write`. It cannot post playback events. A producer credential additionally requires `events:write` and explicit device/connector binding; no public registration/pairing route exists yet.

B-041 additionally grants the desktop `connectors:write` for exact `POST /api/v1/connectors/vlc/enable` (202 connecting; secret body, integer port) and `/disable` (empty body). `GET /api/v1/connectors` requires `media:read` and returns only sanitized state/error/freshness/port. No credential or raw URI/title is returned. CORS permits POST only on these exact write paths; Host/Origin/auth checks still run before body parsing.

| Route | Required scope | Behavior |
|---|---|---|
| `POST /api/v1/playback-events` | `events:write` + bound enabled producer | JSON <=16 KiB; 201 accepted, 200 exact retry, 409 content/sequence/binding/closed conflicts, 422 malformed/type/neighbor/limit failures. |
| `GET /api/v1/sessions`, `/progress` | `media:read` | `{items,next_cursor}`; default 50/max 200, strict supported query parameters. No raw evidence, paths or opaque asset keys returned. |
| `GET /api/v1/catalog/{media-items,playable-items,source-assets}` | `media:read` | Bounded title search (`q` max 200), cursor/limit; source views omit path/URL/source key and include current match revision. |
| `POST /api/v1/{media-items,playable-items}` | `catalog:write` | Strict bounded create command; 201. |
| `PUT /api/v1/{media-items,playable-items}/{id}` | `catalog:write` | Full manual editable fields; existing creation metadata retained; 200 or sanitized 404/422. |
| `PUT /api/v1/source-assets/{id}/match` | `catalog:write` | Target playable and expected revision; append revision/change mapping/rebuild both groups atomically; stale revision 409. |

Unsupported media types return 415, denied scopes 403, auth 401, oversized input 413 and unavailable storage 503. Errors keep the stable code/message/correlation shape and omit validation input/context/SQL. New CORS write methods are permitted only on the matching routes and do not replace authentication.

Session cursors are descending first-ingest ordinals. Progress cursors are ascending `(playable_id,device_id)`; catalog cursors are ascending IDs. These are live pages, not a snapshot across concurrent changes. The local desktop token may read the local catalog/history as designed; future extension tokens must not inherit desktop scopes.

## Development and UI

Simulation is an explicit source command against an empty/marked isolated root; normal startup seeds nothing and enables no connector. The React Home reads stored progress/sessions, polls every 2 s and shows truthful loading/empty/failure states. Library supports manual titles/playables/search/edit and explicit source confirmation. Values are React text, not HTML; credentials are held only in memory. Native process/HTTP/browser evidence does not imply rendered native IPC/CSP or clean-VM success. The first VLC connection is a separate read-only [probe gate](../development/VLC_CONNECTION.md).

The user-run basic probe is now recorded. Connections opts into one VLC endpoint per session and clears the password form immediately. A worker normalizes only validated local-file observations through the same intake; hashed path identity is not anonymization or rename-proof. Shutdown drains/disconnects the observation worker before API/database closure; a blocked worker retains native forced-cleanup fallback. Startup recovery and disabled VLC flags require explicit reconnect. Stop's reset-to-zero is never used as final progress; inferred EOF completion and resume remain open. Details: [ADR-012](../decisions/ADR-012-opt-in-vlc-observation.md).

The title correction carries a private filename label alongside pending events, outside canonical JSON/hash. On a new accepted event it updates only the provisional, non-manually-matched playable's display_title in the same transaction. Duplicates do not relabel; confirmed/manual labels remain authoritative. History/progress use the same current catalog label. The public event envelope is unchanged and cannot accept that field. See [ADR-013](../decisions/ADR-013-observed-playable-labels.md).

## Interrupted in-app startup (ADR-022)

LocalPlayer owns each mounted lifetime and pending setup. A finish action cancels further setup, waits for issued startup and cleans up its exact returned session before VLC/episode/done actions. Post-await activation checks prevent late observations after unmount. Metadata-restored status is separate from retry readiness; at-duration restore seeks and verifies, beyond-duration/invalid-duration blocks observations while retaining progress. No backend/event/reducer/schema change. See [ADR-022](../decisions/ADR-022-player-lifetime-and-restore-guards.md).

## Performance boundary (ADR-023)

Event reads select canonical payload/ordinal/receipt/digest directly without ORM entity hydration. Intake passes its immutable reduction to same-UoW progress rebuilding, used only if that exact session is selected; otherwise reduce selected history as before. Recovery/replay/catalog default to full reduction. No persistent cache or schema change. See [ADR-023](../decisions/ADR-023-playback-performance-measurement.md).
