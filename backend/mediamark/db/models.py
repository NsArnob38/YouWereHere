"""SQLAlchemy mappings for the local schema. Alembic owns production DDL."""

from sqlalchemy import (
    CheckConstraint,
    ForeignKeyConstraint,
    Index,
    Integer,
    Text,
    UniqueConstraint,
    text,
)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


class Base(DeclarativeBase):
    pass


class ConnectorInstancesRow(Base):
    __tablename__ = "connector_instances"
    id: Mapped[str] = mapped_column(Text, primary_key=True, nullable=False)
    device_id: Mapped[str] = mapped_column(Text, nullable=False)
    source: Mapped[str] = mapped_column(Text, nullable=False)
    enabled: Mapped[int] = mapped_column(Integer, nullable=False, server_default=text("0"))
    __table_args__ = (
        CheckConstraint("length(source) > 0"),
        CheckConstraint("enabled IN (0,1)"),
        UniqueConstraint("id", "device_id"),
        UniqueConstraint("id", "device_id", "source"),
        ForeignKeyConstraint(["device_id"], ["devices.id"]),
    )


class DevicesRow(Base):
    __tablename__ = "devices"
    id: Mapped[str] = mapped_column(Text, primary_key=True, nullable=False)
    friendly_name: Mapped[str] = mapped_column(Text, nullable=False)
    platform: Mapped[str] = mapped_column(Text, nullable=False)
    last_seen_at: Mapped[str | None] = mapped_column(Text, nullable=True)
    __table_args__ = (CheckConstraint("length(trim(friendly_name)) > 0"),)


class ExternalIdentifiersRow(Base):
    __tablename__ = "external_identifiers"
    id: Mapped[str] = mapped_column(Text, primary_key=True, nullable=False)
    media_id: Mapped[str] = mapped_column(Text, nullable=False)
    provider: Mapped[str] = mapped_column(Text, nullable=False)
    provider_item_id: Mapped[str] = mapped_column(Text, nullable=False)
    scope: Mapped[str] = mapped_column(Text, nullable=False)
    __table_args__ = (
        UniqueConstraint("provider", "provider_item_id", "scope"),
        ForeignKeyConstraint(["media_id"], ["media_items.id"]),
    )


class ManualMatchesRow(Base):
    __tablename__ = "manual_matches"
    id: Mapped[str] = mapped_column(Text, primary_key=True, nullable=False)
    source_asset_id: Mapped[str] = mapped_column(Text, nullable=False)
    previous_playable_id: Mapped[str] = mapped_column(Text, nullable=False)
    playable_id: Mapped[str] = mapped_column(Text, nullable=False)
    revision: Mapped[int] = mapped_column(Integer, nullable=False)
    confirmed_at: Mapped[str] = mapped_column(Text, nullable=False)
    __table_args__ = (
        CheckConstraint("revision > 0"),
        UniqueConstraint("source_asset_id", "revision"),
        ForeignKeyConstraint(["playable_id"], ["playable_items.id"]),
        ForeignKeyConstraint(["previous_playable_id"], ["playable_items.id"]),
        ForeignKeyConstraint(["source_asset_id"], ["source_assets.id"]),
    )


class MediaItemsRow(Base):
    __tablename__ = "media_items"
    id: Mapped[str] = mapped_column(Text, primary_key=True, nullable=False)
    kind: Mapped[str] = mapped_column(Text, nullable=False)
    canonical_title: Mapped[str] = mapped_column(Text, nullable=False)
    original_title: Mapped[str | None] = mapped_column(Text, nullable=True)
    release_year: Mapped[int | None] = mapped_column(Integer, nullable=True)
    artwork_ref: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[str] = mapped_column(Text, nullable=False)
    updated_at: Mapped[str] = mapped_column(Text, nullable=False)
    __table_args__ = (
        CheckConstraint("kind IN ('series','movie','video','track','unknown')"),
        CheckConstraint("length(trim(canonical_title)) > 0"),
        CheckConstraint("release_year BETWEEN 1800 AND 9999"),
    )


class MediaProgressRow(Base):
    __tablename__ = "media_progress"
    playable_id: Mapped[str] = mapped_column(Text, primary_key=True, nullable=False)
    device_id: Mapped[str] = mapped_column(Text, primary_key=True, nullable=False)
    position_ms: Mapped[int] = mapped_column(Integer, nullable=False)
    completed: Mapped[int] = mapped_column(Integer, nullable=False)
    current_session_completed: Mapped[int] = mapped_column(Integer, nullable=False)
    last_session_id: Mapped[str] = mapped_column(Text, nullable=False)
    updated_at: Mapped[str] = mapped_column(Text, nullable=False)
    projection_version: Mapped[int] = mapped_column(Integer, nullable=False)
    __table_args__ = (
        CheckConstraint("position_ms >= 0"),
        CheckConstraint("completed IN (0,1)"),
        CheckConstraint("current_session_completed IN (0,1)"),
        CheckConstraint("projection_version > 0"),
        ForeignKeyConstraint(
            ["last_session_id", "device_id"],
            ["playback_sessions.id", "playback_sessions.device_id"],
        ),
        ForeignKeyConstraint(["device_id"], ["devices.id"]),
        ForeignKeyConstraint(["playable_id"], ["playable_items.id"]),
    )


class PlayableItemsRow(Base):
    __tablename__ = "playable_items"
    id: Mapped[str] = mapped_column(Text, primary_key=True, nullable=False)
    kind: Mapped[str] = mapped_column(Text, nullable=False)
    media_id: Mapped[str | None] = mapped_column(Text, nullable=True)
    parent_media_id: Mapped[str | None] = mapped_column(Text, nullable=True)
    display_title: Mapped[str] = mapped_column(Text, nullable=False)
    season_number: Mapped[int | None] = mapped_column(Integer, nullable=True)
    episode_number: Mapped[int | None] = mapped_column(Integer, nullable=True)
    absolute_number: Mapped[int | None] = mapped_column(Integer, nullable=True)
    duration_ms: Mapped[int | None] = mapped_column(Integer, nullable=True)
    identity_status: Mapped[str] = mapped_column(Text, nullable=False)
    created_at: Mapped[str] = mapped_column(Text, nullable=False)
    __table_args__ = (
        CheckConstraint("kind IN ('episode','movie','video','track','unknown')"),
        CheckConstraint("length(trim(display_title)) > 0"),
        CheckConstraint("season_number >= 0"),
        CheckConstraint("episode_number > 0"),
        CheckConstraint("absolute_number > 0"),
        CheckConstraint("duration_ms > 0"),
        CheckConstraint("identity_status IN ('provisional','confirmed')"),
        CheckConstraint(
            "kind != 'episode' OR (parent_media_id IS NOT NULL AND ((season_number IS NOT NULL AND episode_number IS NOT NULL) OR absolute_number IS NOT NULL))"
        ),
        CheckConstraint(
            "kind = 'episode' OR (parent_media_id IS NULL AND season_number IS NULL AND episode_number IS NULL AND absolute_number IS NULL)"
        ),
        UniqueConstraint("parent_media_id", "season_number", "episode_number"),
        UniqueConstraint("parent_media_id", "absolute_number"),
        ForeignKeyConstraint(["parent_media_id"], ["media_items.id"]),
        ForeignKeyConstraint(["media_id"], ["media_items.id"]),
    )


class PlaybackEventsRow(Base):
    __tablename__ = "playback_events"
    ingest_ordinal: Mapped[int] = mapped_column(Integer, primary_key=True, nullable=False)
    event_id: Mapped[str] = mapped_column(Text, nullable=False)
    schema_version: Mapped[int] = mapped_column(Integer, nullable=False)
    session_id: Mapped[str] = mapped_column(Text, nullable=False)
    sequence: Mapped[int] = mapped_column(Integer, nullable=False)
    event_type: Mapped[str] = mapped_column(Text, nullable=False)
    occurred_at: Mapped[str] = mapped_column(Text, nullable=False)
    received_at: Mapped[str] = mapped_column(Text, nullable=False)
    observed_monotonic_ms: Mapped[int] = mapped_column(Integer, nullable=False)
    position_ms: Mapped[int | None] = mapped_column(Integer, nullable=True)
    duration_ms: Mapped[int | None] = mapped_column(Integer, nullable=True)
    payload_json: Mapped[str] = mapped_column(Text, nullable=False)
    canonical_hash: Mapped[str] = mapped_column(Text, nullable=False)
    __table_args__ = (
        CheckConstraint("schema_version=1"),
        CheckConstraint("sequence BETWEEN 0 AND 2147483647"),
        CheckConstraint(
            "event_type IN ('snapshot','play','pause','heartbeat','seek','stop','end','disconnect')"
        ),
        CheckConstraint("observed_monotonic_ms >= 0"),
        CheckConstraint("position_ms >= 0"),
        CheckConstraint("duration_ms > 0"),
        CheckConstraint("json_valid(payload_json)"),
        CheckConstraint("length(canonical_hash)=64"),
        UniqueConstraint("session_id", "sequence"),
        UniqueConstraint("event_id"),
        ForeignKeyConstraint(["session_id"], ["playback_sessions.id"]),
        {"sqlite_autoincrement": True},
    )


class PlaybackSessionsRow(Base):
    __tablename__ = "playback_sessions"
    id: Mapped[str] = mapped_column(Text, primary_key=True, nullable=False)
    device_id: Mapped[str] = mapped_column(Text, nullable=False)
    connector_instance_id: Mapped[str] = mapped_column(Text, nullable=False)
    source_asset_id: Mapped[str] = mapped_column(Text, nullable=False)
    state: Mapped[str] = mapped_column(Text, nullable=False)
    started_at: Mapped[str | None] = mapped_column(Text, nullable=True)
    ended_at: Mapped[str | None] = mapped_column(Text, nullable=True)
    first_ingest_ordinal: Mapped[int | None] = mapped_column(Integer, nullable=True)
    last_sequence: Mapped[int | None] = mapped_column(Integer, nullable=True)
    position_ms: Mapped[int | None] = mapped_column(Integer, nullable=True)
    duration_ms: Mapped[int | None] = mapped_column(Integer, nullable=True)
    active_time_ms: Mapped[int] = mapped_column(Integer, nullable=False, server_default=text("0"))
    completed: Mapped[int] = mapped_column(Integer, nullable=False, server_default=text("0"))
    projection_version: Mapped[int] = mapped_column(
        Integer, nullable=False, server_default=text("1")
    )
    __table_args__ = (
        CheckConstraint(
            "state IN ('pending','playing','paused','stopped','ended','disconnected','interrupted')"
        ),
        CheckConstraint("first_ingest_ordinal > 0"),
        CheckConstraint("last_sequence >= 0"),
        CheckConstraint("position_ms >= 0"),
        CheckConstraint("duration_ms > 0"),
        CheckConstraint("active_time_ms >= 0"),
        CheckConstraint("completed IN (0,1)"),
        CheckConstraint("projection_version > 0"),
        UniqueConstraint("id", "device_id"),
        ForeignKeyConstraint(
            ["source_asset_id", "device_id", "connector_instance_id"],
            ["source_assets.id", "source_assets.device_id", "source_assets.connector_instance_id"],
        ),
        Index("sessions_asset", "source_asset_id"),
    )


class ProjectionMetadataRow(Base):
    __tablename__ = "projection_metadata"
    name: Mapped[str] = mapped_column(Text, primary_key=True, nullable=False)
    policy_version: Mapped[int] = mapped_column(Integer, nullable=False)
    status: Mapped[str] = mapped_column(Text, nullable=False)
    updated_at: Mapped[str] = mapped_column(Text, nullable=False)
    __table_args__ = (
        CheckConstraint("policy_version > 0"),
        CheckConstraint("status IN ('ready','rebuilding','failed')"),
    )


class SessionRecoveriesRow(Base):
    __tablename__ = "session_recoveries"
    session_id: Mapped[str] = mapped_column(Text, primary_key=True, nullable=False)
    through_sequence: Mapped[int] = mapped_column(Integer, nullable=False)
    recovered_at: Mapped[str] = mapped_column(Text, nullable=False)
    reason: Mapped[str] = mapped_column(Text, nullable=False)
    __table_args__ = (
        CheckConstraint("through_sequence >= 0"),
        CheckConstraint("reason='backend_restart'"),
        ForeignKeyConstraint(["session_id"], ["playback_sessions.id"]),
    )


class SourceAssetsRow(Base):
    __tablename__ = "source_assets"
    id: Mapped[str] = mapped_column(Text, primary_key=True, nullable=False)
    device_id: Mapped[str] = mapped_column(Text, nullable=False)
    connector_instance_id: Mapped[str] = mapped_column(Text, nullable=False)
    provider: Mapped[str] = mapped_column(Text, nullable=False)
    source_key: Mapped[str] = mapped_column(Text, nullable=False)
    playable_id: Mapped[str] = mapped_column(Text, nullable=False)
    file_path: Mapped[str | None] = mapped_column(Text, nullable=True)
    source_url: Mapped[str | None] = mapped_column(Text, nullable=True)
    youtube_channel: Mapped[str | None] = mapped_column(Text, nullable=True)
    youtube_category: Mapped[str | None] = mapped_column(Text, nullable=True)
    youtube_description: Mapped[str | None] = mapped_column(Text, nullable=True)
    __table_args__ = (
        UniqueConstraint("connector_instance_id", "device_id", "source_key"),
        UniqueConstraint("id", "device_id", "connector_instance_id"),
        ForeignKeyConstraint(
            ["connector_instance_id", "device_id", "provider"],
            [
                "connector_instances.id",
                "connector_instances.device_id",
                "connector_instances.source",
            ],
        ),
        ForeignKeyConstraint(["playable_id"], ["playable_items.id"]),
        ForeignKeyConstraint(["device_id"], ["devices.id"]),
        Index("assets_playable", "playable_id"),
    )


Index(
    "sessions_device_latest",
    PlaybackSessionsRow.device_id,
    PlaybackSessionsRow.first_ingest_ordinal.desc(),
)
