# Initial SQLite design

The executable [schema.sql](schema.sql) is the design reference. B-013 implements its 12 tables in SQLAlchemy mappings and a frozen Alembic `0001` migration; never run this documentation file as a production auto-create script. [ERD](diagrams/erd.mmd) shows the relationships. Current startup, transaction, readiness and recovery behavior is specified in [STORAGE](STORAGE.md).

## Identity choices

`media_items` holds optional canonical work metadata (including parent series). Every observable unit has a `playable_items` UUID even if its title is unknown. Episodes are playable rows with a parent series FK and season/episode/absolute numbers; there is no parallel episodes table or polymorphic progress FK. Source assets bind one device/connector/provider opaque key to a provisional or confirmed playable. Multiple encodings can map to one playable; a filename is not a canonical identity. Initially generate/store asset keys from normalized absolute paths per endpoint; renames can create a new asset and need manual reconciliation. Windows case/Unicode handling must be tested; hashing a path is not anonymization or proof of file identity. File fingerprinting is deferred.

`media_progress` is unique per `(playable_id, device_id)` with neither key nullable, avoiding SQLite NULL uniqueness ambiguity. It is derived from sessions and source mappings. Unknown files therefore retain progress before matching. Confirmation appends a `manual_matches` revision, updates the asset mapping and rebuilds old/new playable progress in one transaction. Raw events remain unchanged. Keep orphaned provisional playable records until an explicit cleanup policy exists.

## Tables and key constraints

| Table | Ownership / invariants |
|---|---|
| `devices` | Local device UUID and platform, no authentication secrets. |
| `connector_instances` | Configured endpoint identity and enabled state; one device/source binding. Persistent credentials stored externally. |
| `media_items` | Canonical work/series; nonempty title, optional year. |
| `playable_items` | Provisional or canonical unit; episode requires parent series and either season/episode pair or absolute number; season zero supports specials. Parent must be a series (SQL triggers). |
| `external_identifiers` | Deferred consumers, initial integrity model only; unique provider/item/scope points to canonical work. No provider API client is scaffolded. |
| `source_assets` | Device + connector + opaque key unique; optional local path/URL treated as private; required provisional/confirmed playable FK. |
| `playback_sessions` | Derived header, immutable binding, current state, last position, observed active ms, terminal outcome. Composite FKs enforce device/connector/asset consistency. Header may be pending without sequence 0. |
| `playback_events` | Append-only normalized JSON plus indexed fields, canonical hash, global autoincrement ordinal. UUID unique; session sequence unique. FK to session; trigger guards updates/deletes. |
| `session_recoveries` | Persisted non-playback boundary: sequence prefix closed on service restart. Separates observed facts from inferred recovery. |
| `media_progress` | Per-playable/device materialized progress, latest session, completion-history flag and latest-session flag; rebuildable. |
| `manual_matches` | Immutable-by-application confirmation revision, previous/new playable FKs, ordered revision unique per asset. Supports correction and replay using confirmed mapping state. |
| `projection_metadata` | Reducer policy/schema version and replay status; no reliance on implicit current code defaults. |

Session/event receipt metadata is part of replay input. `first_ingest_ordinal` is computed as MIN(event.ingest_ordinal), not wall time. `projection_version` is set by the reducer. UUID shape, UTC timestamp format, canonical JSON hash and event scalar/JSON equivalence are application checks plus contract tests; DDL alone cannot enforce all these. JSON is stored as text with `json_valid`; checks run using SQLite with JSON support. Positions may exceed inaccurate reported duration; do not drop truthful observations to satisfy a duration upper bound.

Indexes support per-session sequence/replay, latest sessions per device, asset-to-playable lookup and progress lists. Events are append-only inside the retained database; production migration/explicit privacy deletion requires a controlled maintenance path for triggers and an audited backup/rebuild, never a broad runtime DELETE capability. No notes, sync, AI, graph or provider cache tables yet.

## Transaction and migration strategy

Use one serialized write coordinator, short transactions, `PRAGMA foreign_keys=ON` on every connection; WAL for a local disk and a 5000 ms busy timeout initially. Network shares are unsupported database locations. No ORM session crosses async tasks. Thread/executor use must respect connection ownership; avoid synchronous SQLite calls blocking the FastAPI event loop.

Ingestion transaction: check ID/hash -> bind/resolve asset and provisional playable -> create/bind session -> insert event -> recompute canonical session -> recompute affected progress -> commit/ack. Circular session/progress references do not require an event FK on session; ordinal fields are checked by the application. Integrity violations map to deterministic conflict responses.

Phase 2 migration tests: empty upgrade, prior-version seeded upgrade when a prior version exists, checks/FKs/indexes, data preservation, transaction failure, consistent online backup/restore with WAL, and interrupted upgrade. Before upgrade acquire exclusive app ownership, create verified backup with SQLite backup API, record version, apply transaction where SQLite/Alembic supports it, run integrity/FK checks, then readiness. Failure retains the original/backup and reports recovery. Downgrade is not an automatic rollback policy; recover a copied verified snapshot. Later add tables/indexes additively, backfill with explicit versioned scripts, rebuild projections from immutable events and confirmed match revisions. No migration files are claimed complete in Phase 1.

B-013 implements these gates for initial revision `0001`, including real process interruption and verified new-copy restore. There is no previous production revision yet; seeded cross-version upgrades remain mandatory when a second revision is introduced. The event ordinal's explicit `NOT NULL` spelling aligns inspection with the ORM while retaining automatic rowid assignment. Application ingestion and derived projections remain B-014–016; storage tables alone do not implement those features.
