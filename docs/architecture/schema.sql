-- Phase 1 reference DDL, not a production migration.
PRAGMA foreign_keys = ON;

CREATE TABLE devices (
 id TEXT PRIMARY KEY NOT NULL,
 friendly_name TEXT NOT NULL CHECK(length(trim(friendly_name)) > 0),
 platform TEXT NOT NULL,
 last_seen_at TEXT
);
CREATE TABLE connector_instances (
 id TEXT PRIMARY KEY NOT NULL,
 device_id TEXT NOT NULL REFERENCES devices(id),
 source TEXT NOT NULL CHECK(length(source) > 0),
 enabled INTEGER NOT NULL DEFAULT 0 CHECK(enabled IN (0,1)),
 UNIQUE(id, device_id), UNIQUE(id, device_id, source)
);
CREATE TABLE media_items (
 id TEXT PRIMARY KEY NOT NULL,
 kind TEXT NOT NULL CHECK(kind IN ('series','movie','video','track','unknown')),
 canonical_title TEXT NOT NULL CHECK(length(trim(canonical_title)) > 0),
 original_title TEXT, release_year INTEGER CHECK(release_year BETWEEN 1800 AND 9999),
 artwork_ref TEXT, created_at TEXT NOT NULL, updated_at TEXT NOT NULL
);
CREATE TABLE playable_items (
 id TEXT PRIMARY KEY NOT NULL,
 kind TEXT NOT NULL CHECK(kind IN ('episode','movie','video','track','unknown')),
 media_id TEXT REFERENCES media_items(id),
 parent_media_id TEXT REFERENCES media_items(id),
 display_title TEXT NOT NULL CHECK(length(trim(display_title)) > 0),
 season_number INTEGER CHECK(season_number >= 0),
 episode_number INTEGER CHECK(episode_number > 0),
 absolute_number INTEGER CHECK(absolute_number > 0),
 duration_ms INTEGER CHECK(duration_ms > 0),
 identity_status TEXT NOT NULL CHECK(identity_status IN ('provisional','confirmed')),
 created_at TEXT NOT NULL,
 CHECK(kind != 'episode' OR (parent_media_id IS NOT NULL AND ((season_number IS NOT NULL AND episode_number IS NOT NULL) OR absolute_number IS NOT NULL))),
 CHECK(kind = 'episode' OR (parent_media_id IS NULL AND season_number IS NULL AND episode_number IS NULL AND absolute_number IS NULL)),
 UNIQUE(parent_media_id, season_number, episode_number),
 UNIQUE(parent_media_id, absolute_number)
);
CREATE TRIGGER episode_parent_insert BEFORE INSERT ON playable_items
WHEN NEW.parent_media_id IS NOT NULL AND NOT EXISTS (SELECT 1 FROM media_items WHERE id=NEW.parent_media_id AND kind='series')
BEGIN SELECT RAISE(ABORT, 'episode parent must be series'); END;
CREATE TRIGGER episode_parent_update BEFORE UPDATE ON playable_items
WHEN NEW.parent_media_id IS NOT NULL AND NOT EXISTS (SELECT 1 FROM media_items WHERE id=NEW.parent_media_id AND kind='series')
BEGIN SELECT RAISE(ABORT, 'episode parent must be series'); END;
CREATE TRIGGER series_kind_update BEFORE UPDATE OF kind ON media_items
WHEN NEW.kind != 'series' AND EXISTS (SELECT 1 FROM playable_items WHERE parent_media_id=OLD.id)
BEGIN SELECT RAISE(ABORT, 'series has episodes'); END;
CREATE TABLE external_identifiers (
 id TEXT PRIMARY KEY NOT NULL,
 media_id TEXT NOT NULL REFERENCES media_items(id),
 provider TEXT NOT NULL, provider_item_id TEXT NOT NULL, scope TEXT NOT NULL,
 UNIQUE(provider, provider_item_id, scope)
);
CREATE TABLE source_assets (
 id TEXT PRIMARY KEY NOT NULL,
 device_id TEXT NOT NULL REFERENCES devices(id),
 connector_instance_id TEXT NOT NULL,
 provider TEXT NOT NULL,
 source_key TEXT NOT NULL,
 playable_id TEXT NOT NULL REFERENCES playable_items(id),
 file_path TEXT, source_url TEXT,
 FOREIGN KEY(connector_instance_id,device_id,provider) REFERENCES connector_instances(id,device_id,source),
 UNIQUE(connector_instance_id,device_id,source_key),
 UNIQUE(id,device_id,connector_instance_id)
);
CREATE INDEX assets_playable ON source_assets(playable_id);
CREATE TABLE playback_sessions (
 id TEXT PRIMARY KEY NOT NULL,
 device_id TEXT NOT NULL,
 connector_instance_id TEXT NOT NULL,
 source_asset_id TEXT NOT NULL,
 state TEXT NOT NULL CHECK(state IN ('pending','playing','paused','stopped','ended','disconnected','interrupted')),
 started_at TEXT, ended_at TEXT,
 first_ingest_ordinal INTEGER CHECK(first_ingest_ordinal > 0),
 last_sequence INTEGER CHECK(last_sequence >= 0),
 position_ms INTEGER CHECK(position_ms >= 0),
 duration_ms INTEGER CHECK(duration_ms > 0),
 active_time_ms INTEGER NOT NULL DEFAULT 0 CHECK(active_time_ms >= 0),
 completed INTEGER NOT NULL DEFAULT 0 CHECK(completed IN (0,1)),
 projection_version INTEGER NOT NULL DEFAULT 1 CHECK(projection_version > 0),
 FOREIGN KEY(source_asset_id,device_id,connector_instance_id) REFERENCES source_assets(id,device_id,connector_instance_id),
 UNIQUE(id,device_id)
);
CREATE INDEX sessions_device_latest ON playback_sessions(device_id,first_ingest_ordinal DESC);
CREATE INDEX sessions_asset ON playback_sessions(source_asset_id);
CREATE TABLE playback_events (
 ingest_ordinal INTEGER PRIMARY KEY AUTOINCREMENT NOT NULL,
 event_id TEXT NOT NULL UNIQUE,
 schema_version INTEGER NOT NULL CHECK(schema_version=1),
 session_id TEXT NOT NULL REFERENCES playback_sessions(id),
 sequence INTEGER NOT NULL CHECK(sequence BETWEEN 0 AND 2147483647),
 event_type TEXT NOT NULL CHECK(event_type IN ('snapshot','play','pause','heartbeat','seek','stop','end','disconnect')),
 occurred_at TEXT NOT NULL, received_at TEXT NOT NULL,
 observed_monotonic_ms INTEGER NOT NULL CHECK(observed_monotonic_ms >= 0),
 position_ms INTEGER CHECK(position_ms >= 0),
 duration_ms INTEGER CHECK(duration_ms > 0),
 payload_json TEXT NOT NULL CHECK(json_valid(payload_json)),
 canonical_hash TEXT NOT NULL CHECK(length(canonical_hash)=64),
 UNIQUE(session_id,sequence)
);
CREATE TRIGGER events_no_update BEFORE UPDATE ON playback_events
BEGIN SELECT RAISE(ABORT, 'playback events are immutable'); END;
CREATE TRIGGER events_no_delete BEFORE DELETE ON playback_events
BEGIN SELECT RAISE(ABORT, 'playback events are immutable'); END;
CREATE TABLE session_recoveries (
 session_id TEXT PRIMARY KEY NOT NULL REFERENCES playback_sessions(id),
 through_sequence INTEGER NOT NULL CHECK(through_sequence >= 0),
 recovered_at TEXT NOT NULL,
 reason TEXT NOT NULL CHECK(reason='backend_restart')
);
CREATE TABLE media_progress (
 playable_id TEXT NOT NULL REFERENCES playable_items(id),
 device_id TEXT NOT NULL REFERENCES devices(id),
 position_ms INTEGER NOT NULL CHECK(position_ms >= 0),
 completed INTEGER NOT NULL CHECK(completed IN (0,1)),
 current_session_completed INTEGER NOT NULL CHECK(current_session_completed IN (0,1)),
 last_session_id TEXT NOT NULL,
 updated_at TEXT NOT NULL,
 projection_version INTEGER NOT NULL CHECK(projection_version > 0),
 PRIMARY KEY(playable_id,device_id),
 FOREIGN KEY(last_session_id,device_id) REFERENCES playback_sessions(id,device_id)
);
CREATE TABLE manual_matches (
 id TEXT PRIMARY KEY NOT NULL,
 source_asset_id TEXT NOT NULL REFERENCES source_assets(id),
 previous_playable_id TEXT NOT NULL REFERENCES playable_items(id),
 playable_id TEXT NOT NULL REFERENCES playable_items(id),
 revision INTEGER NOT NULL CHECK(revision > 0),
 confirmed_at TEXT NOT NULL,
 UNIQUE(source_asset_id,revision)
);
CREATE TABLE projection_metadata (
 name TEXT PRIMARY KEY NOT NULL,
 policy_version INTEGER NOT NULL CHECK(policy_version > 0),
 status TEXT NOT NULL CHECK(status IN ('ready','rebuilding','failed')),
 updated_at TEXT NOT NULL
);
ALTER TABLE source_assets ADD COLUMN youtube_channel TEXT;
ALTER TABLE source_assets ADD COLUMN youtube_category TEXT;
ALTER TABLE source_assets ADD COLUMN youtube_description TEXT;
