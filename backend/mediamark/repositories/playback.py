"""SQLite playback adapter; every method is confined to its owning Unit of Work."""

import hashlib
import json
import re
from functools import wraps
from uuid import UUID, uuid5

from sqlalchemy import case, delete, func, literal, select, update
from sqlalchemy.orm import aliased

from mediamark.db.models import (
    ConnectorInstancesRow,
    DevicesRow,
    ManualMatchesRow,
    MediaItemsRow,
    MediaProgressRow,
    PlayableItemsRow,
    PlaybackEventsRow,
    PlaybackSessionsRow,
    ProjectionMetadataRow,
    SessionRecoveriesRow,
    SourceAssetsRow,
)
from mediamark.domain.playback import PlaybackError, PlaybackEvent, SessionProjection, StoredEvent
from mediamark.ingestion.events import UTC_PATTERN
from mediamark.ingestion.ports import ResumeTarget
from mediamark.projection.incremental import FullReplayRequired, ReductionState
from mediamark.projection.reducer import POLICY_NAME, POLICY_VERSION, reduce_session


def latest_local_session(device, source_key):
    asset = aliased(SourceAssetsRow)
    session = aliased(PlaybackSessionsRow)
    return (
        select(session.id)
        .join(asset, session.source_asset_id == asset.id)
        .where(
            asset.device_id == device,
            asset.source_key == source_key,
            asset.provider.in_(("vlc", "mediamark")),
            session.position_ms.is_not(None),
        )
        .order_by(session.first_ingest_ordinal.desc())
        .limit(1)
        .scalar_subquery()
    )


def managed_write(method):
    @wraps(method)
    def call(self, *args, **kwargs):
        self._check(True)
        with self.cache.managed():
            return method(self, *args, **kwargs)

    return call


class SqlAlchemyPlaybackRepository:
    MAX_SESSION_EVENTS = 100000

    def local_owner(self, key: str, device: str) -> str | None:
        self._check()
        return self.session.scalar(
            select(SourceAssetsRow.provider)
            .join(PlaybackSessionsRow, PlaybackSessionsRow.source_asset_id == SourceAssetsRow.id)
            .join(MediaProgressRow, MediaProgressRow.last_session_id == PlaybackSessionsRow.id)
            .where(SourceAssetsRow.source_key == key, MediaProgressRow.device_id == device)
            .limit(1)
        )

    def resume_target(self, session: str) -> ResumeTarget:
        self._check()
        row = self.session.execute(
            select(PlaybackSessionsRow, SourceAssetsRow)
            .join(SourceAssetsRow, PlaybackSessionsRow.source_asset_id == SourceAssetsRow.id)
            .where(PlaybackSessionsRow.id == session)
        ).one_or_none()
        if row is None:
            raise PlaybackError("session_not_found", 404)
        header, asset = row
        position = header.position_ms
        if asset.provider in {"vlc", "mediamark"} and asset.file_path:
            position = self.latest_local_position(header.device_id, asset.source_key)
        return ResumeTarget(
            header.device_id, asset.provider, asset.source_key, asset.file_path, position
        )

    def latest_local_position(self, device: str, source_key: str) -> int | None:
        self._check()
        return self.session.scalar(
            select(PlaybackSessionsRow.position_ms).where(
                PlaybackSessionsRow.id == latest_local_session(device, source_key)
            )
        )

    def has_observation(self, source: str, source_key: str) -> bool:
        self._check()
        return (
            self.session.scalar(
                select(PlaybackSessionsRow.id)
                .join(SourceAssetsRow, SourceAssetsRow.id == PlaybackSessionsRow.source_asset_id)
                .where(SourceAssetsRow.provider == source, SourceAssetsRow.source_key == source_key)
                .limit(1)
            )
            is not None
        )

    def episode_asset(self, device: str, connector: str, key: str) -> str | None:
        self._check()
        return self.session.scalar(
            select(SourceAssetsRow.id).where(
                SourceAssetsRow.device_id == device,
                SourceAssetsRow.connector_instance_id == connector,
                SourceAssetsRow.provider == "anime_browser",
                SourceAssetsRow.source_key == key,
            )
        )

    def __init__(self, session, guard, cache):
        self.session = session
        self.guard = guard
        self.cache = cache
        self._prior = {}

    def _check(self, write=False):
        self.guard._assert_owner()
        if write and not self.guard._writable:
            from mediamark.db.errors import StorageError

            raise StorageError("uow_already_committed")

    @managed_write
    def local_connector(self, source: str, endpoint: str, device_id: str) -> tuple[str, str]:
        self._check(True)
        # This milestone supports one local device for this source. Reuse its
        # persisted connector binding, never infer identity from a display name.
        desktop_sources = ("vlc", "mediamark", "anime_browser")
        devices = set(
            self.session.scalars(
                select(ConnectorInstancesRow.device_id).where(
                    ConnectorInstancesRow.source.in_(desktop_sources)
                    if source in desktop_sources
                    else ConnectorInstancesRow.source == source
                )
            )
        )
        if len(devices) > 1:
            raise PlaybackError("ambiguous_local_device")
        if devices:
            device_id = devices.pop()
        else:
            self.session.add(
                DevicesRow(id=device_id, friendly_name="MediaMark desktop", platform="windows")
            )
            self.session.flush()
        connector_id = str(uuid5(UUID(device_id), f"{source}:{endpoint}"))
        self.provision(device_id, connector_id, source)
        return device_id, connector_id

    def has_local_connector(self, source: str) -> bool:
        self._check()
        return (
            self.session.scalar(
                select(ConnectorInstancesRow.id)
                .where(ConnectorInstancesRow.source == source)
                .limit(1)
            )
            is not None
        )

    @managed_write
    def disable_connector(self, connector: str):
        self._check(True)
        row = self.session.get(ConnectorInstancesRow, connector)
        if row:
            row.enabled = 0
            self.session.flush()

    @managed_write
    def disable_source(self, source: str):
        self._check(True)
        self.session.execute(
            update(ConnectorInstancesRow)
            .where(ConnectorInstancesRow.source == source)
            .values(enabled=0)
        )

    @managed_write
    def provision(self, device: str, connector: str, source: str):
        self._check(True)
        current = self.session.get(ConnectorInstancesRow, connector)
        if current and (current.device_id != device or current.source != source):
            raise PlaybackError("connector_conflict")
        if not self.session.get(DevicesRow, device):
            self.session.add(
                DevicesRow(id=device, friendly_name="Local device", platform="windows")
            )
            self.session.flush()
        if current:
            current.enabled = 1
        else:
            self.session.add(
                ConnectorInstancesRow(id=connector, device_id=device, source=source, enabled=1)
            )
        self.session.flush()

    def authorize(self, device: str, connector: str, source: str):
        self._check()
        row = self.session.get(ConnectorInstancesRow, connector)
        if not row or row.device_id != device or row.source != source or not row.enabled:
            raise PlaybackError("connector_denied", 403)

    @staticmethod
    def _stored(row):
        return StoredEvent(
            PlaybackEvent(**json.loads(row.payload_json)),
            row.ingest_ordinal,
            row.received_at,
            row.canonical_hash,
        )

    def find_event(self, event_id: str) -> StoredEvent | None:
        self._check()
        row = self.session.scalar(
            select(PlaybackEventsRow).where(PlaybackEventsRow.event_id == event_id)
        )
        return self._stored(row) if row else None

    @managed_write
    def bind(self, event: PlaybackEvent, now: str, asset_id: str, playable_id: str):
        self._check(True)
        asset = self.session.scalar(
            select(SourceAssetsRow).where(
                SourceAssetsRow.device_id == event.device_id,
                SourceAssetsRow.connector_instance_id == event.connector_instance_id,
                SourceAssetsRow.source_key == event.source_item_key,
            )
        )
        header = self.session.get(PlaybackSessionsRow, event.session_id)
        if header:
            if (
                not asset
                or header.source_asset_id != asset.id
                or header.device_id != event.device_id
                or header.connector_instance_id != event.connector_instance_id
            ):
                raise PlaybackError("session_binding_conflict")
            return
        if not asset:
            peer_sources = (
                ("anime_browser",) if event.source == "anime_browser" else ("vlc", "mediamark")
            )
            peers = (
                set(
                    self.session.scalars(
                        select(SourceAssetsRow.playable_id).where(
                            SourceAssetsRow.device_id == event.device_id,
                            SourceAssetsRow.source_key == event.source_item_key,
                            SourceAssetsRow.provider.in_(peer_sources),
                        )
                    )
                )
                if event.source in {"vlc", "mediamark", "anime_browser"}
                else set()
            )
            if len(peers) == 1:
                playable_id = peers.pop()
            else:
                self.session.add(
                    PlayableItemsRow(
                        id=playable_id,
                        kind="unknown",
                        display_title="Unmatched media",
                        identity_status="provisional",
                        created_at=now,
                    )
                )
            self.session.flush()
            asset = SourceAssetsRow(
                id=asset_id,
                device_id=event.device_id,
                connector_instance_id=event.connector_instance_id,
                provider=event.source,
                source_key=event.source_item_key,
                playable_id=playable_id,
            )
            self.session.add(asset)
            self.session.flush()
        self.session.add(
            PlaybackSessionsRow(
                id=event.session_id,
                device_id=event.device_id,
                connector_instance_id=event.connector_instance_id,
                source_asset_id=asset.id,
                state="pending",
            )
        )
        self.session.flush()

    @managed_write
    def label_source(
        self, session: str, label: str | None, path: str | None = None, *,
        youtube_channel: str | None = None, youtube_category: str | None = None,
        youtube_description: str | None = None,
        episode_path: str | None = None,
    ):
        self._check(True)
        header = self.session.get(PlaybackSessionsRow, session)
        asset = self.session.get(SourceAssetsRow, header.source_asset_id)
        if path is not None:
            asset.file_path = path
        if asset.provider == "anime_browser" and episode_path:
            asset.source_url = "https://" + asset.source_key.partition(":")[0] + episode_path
        if asset.provider == "youtube":
            if youtube_channel:
                asset.youtube_channel = youtube_channel
            if youtube_category:
                asset.youtube_category = youtube_category
            if youtube_description:
                asset.youtube_description = youtube_description
        self.session.flush()
        playable = self.session.get(PlayableItemsRow, asset.playable_id)
        if (
            label is None
            or playable.identity_status != "provisional"
            or playable.display_title == label
        ):
            return
        manually_matched = self.session.scalar(
            select(ManualMatchesRow.id)
            .where(
                (ManualMatchesRow.source_asset_id == asset.id)
                | (ManualMatchesRow.playable_id == playable.id)
            )
            .limit(1)
        )
        if not manually_matched:
            playable.display_title = label
            self.session.flush()

    def events(self, session: str) -> list[StoredEvent]:
        self._check()
        rows = self.session.execute(
            select(
                PlaybackEventsRow.payload_json,
                PlaybackEventsRow.ingest_ordinal,
                PlaybackEventsRow.received_at,
                PlaybackEventsRow.canonical_hash,
            )
            .where(PlaybackEventsRow.session_id == session)
            .order_by(PlaybackEventsRow.sequence)
            .limit(self.MAX_SESSION_EVENTS + 1)
        ).all()
        if len(rows) > self.MAX_SESSION_EVENTS:
            raise PlaybackError("session_event_limit", 422)
        return [self._stored(row) for row in rows]

    def recovery(self, session: str) -> tuple[int, str] | None:
        self._check()
        row = self.session.get(SessionRecoveriesRow, session)
        return (row.through_sequence, row.recovered_at) if row else None

    def event_neighbors(self, session: str, sequence: int) -> list[StoredEvent]:
        self._check()
        base = select(PlaybackEventsRow).where(PlaybackEventsRow.session_id == session)
        rows = []
        for condition, ordering in [
            (PlaybackEventsRow.sequence <= sequence, PlaybackEventsRow.sequence.desc()),
            (PlaybackEventsRow.sequence > sequence, PlaybackEventsRow.sequence.asc()),
        ]:
            row = self.session.scalar(base.where(condition).order_by(ordering).limit(1))
            if row is not None:
                rows.append(self._stored(row))
        return rows

    def checkpoint(self, session: str) -> ReductionState:
        self._check()
        recovery = self.recovery(session)
        value = self.cache.get(session)
        header = self.session.get(PlaybackSessionsRow, session)
        asset = self.session.get(SourceAssetsRow, header.source_asset_id) if header else None
        binding_matches = True
        if value is not None and value.previous is not None:
            previous = value.previous.event
            binding_matches = bool(
                header
                and asset
                and (
                    previous.session_id,
                    previous.device_id,
                    previous.connector_instance_id,
                    previous.source,
                    previous.source_item_key,
                    previous.schema_version,
                )
                == (
                    header.id,
                    header.device_id,
                    header.connector_instance_id,
                    asset.provider,
                    asset.source_key,
                    1,
                )
            )
        if (
            value is None
            or not binding_matches
            or value.recovery != recovery
            or value.policy != (POLICY_VERSION, POLICY_NAME)
            or (value.previous is not None and value.previous.event.session_id != session)
        ):
            value = ReductionState.load(self.events(session), recovery)
            self.cache.put(session, value)
        return value

    def project_session(self, session: str, stored: StoredEvent, reducer) -> SessionProjection:
        self._check()
        # Custom reducers and fault injection must never be bypassed by a hit.
        if reducer is not reduce_session:
            self._prior.pop(session, None)
            return reducer(self.events(session))
        prior, generation = self._prior.pop(session, (None, -1))
        if prior is not None and generation == self.cache.generation:
            try:
                state = prior.append(stored)
            except FullReplayRequired:
                state = ReductionState.load(self.events(session), self.recovery(session))
        else:
            state = ReductionState.load(self.events(session), self.recovery(session))
        self.cache.put(session, state)
        return state.projection

    @managed_write
    def append(self, event: PlaybackEvent, payload: str, digest: str, now: str) -> StoredEvent:
        self._check(True)
        self._prior[event.session_id] = (self.cache.get(event.session_id), self.cache.generation)
        self.cache.invalidate(event.session_id)
        if (
            self.session.scalar(
                select(func.count())
                .select_from(PlaybackEventsRow)
                .where(PlaybackEventsRow.session_id == event.session_id)
            )
            >= self.MAX_SESSION_EVENTS
        ):
            raise PlaybackError("session_event_limit", 422)
        row = PlaybackEventsRow(
            event_id=event.event_id,
            schema_version=1,
            session_id=event.session_id,
            sequence=event.sequence,
            event_type=event.event_type,
            occurred_at=event.occurred_at,
            received_at=now,
            observed_monotonic_ms=event.observed_monotonic_ms,
            position_ms=event.position_ms,
            duration_ms=event.duration_ms,
            payload_json=payload,
            canonical_hash=digest,
        )
        self.session.add(row)
        self.session.flush()
        return self._stored(row)

    @managed_write
    def save_projection(self, session: str, projection: SessionProjection, now: str):
        self._check(True)
        cached = self.cache.get(session)
        if cached is not None and cached.projection != projection:
            self.cache.invalidate(session)
        row = self.session.get(PlaybackSessionsRow, session)
        for name in (
            "state",
            "started_at",
            "ended_at",
            "last_sequence",
            "position_ms",
            "duration_ms",
            "active_time_ms",
        ):
            setattr(row, name, getattr(projection, name))
        row.completed = int(projection.completed)
        row.projection_version = POLICY_VERSION
        row.first_ingest_ordinal = self.session.scalar(
            select(func.min(PlaybackEventsRow.ingest_ordinal)).where(
                PlaybackEventsRow.session_id == session
            )
        )
        self.session.merge(
            ProjectionMetadataRow(
                name=POLICY_NAME, policy_version=POLICY_VERSION, status="ready", updated_at=now
            )
        )
        self.session.flush()

    @managed_write
    def rebuild_progress(self, session: str, projection: SessionProjection | None = None):
        self._check(True)
        header = self.session.get(PlaybackSessionsRow, session)
        asset = self.session.get(SourceAssetsRow, header.source_asset_id)
        self.rebuild_playable(
            asset.playable_id, header.device_id, (session, projection) if projection else None
        )

    @managed_write
    def rebuild_playable(
        self, playable: str, device: str, current: tuple[str, SessionProjection] | None = None
    ):
        self._check(True)
        sessions = self.session.scalars(
            select(PlaybackSessionsRow)
            .join(SourceAssetsRow, PlaybackSessionsRow.source_asset_id == SourceAssetsRow.id)
            .where(SourceAssetsRow.playable_id == playable, PlaybackSessionsRow.device_id == device)
            .order_by(PlaybackSessionsRow.first_ingest_ordinal.desc())
        ).all()
        selected = next((row for row in sessions if row.position_ms is not None), None)
        if selected is None:
            self.session.execute(
                delete(MediaProgressRow).where(
                    MediaProgressRow.playable_id == playable, MediaProgressRow.device_id == device
                )
            )
        else:
            projection = (
                current[1]
                if current is not None and current[0] == selected.id
                else self.checkpoint(selected.id).projection
            )
            self.session.merge(
                MediaProgressRow(
                    playable_id=playable,
                    device_id=device,
                    position_ms=selected.position_ms,
                    completed=int(any(row.completed for row in sessions)),
                    current_session_completed=selected.completed,
                    last_session_id=selected.id,
                    updated_at=projection.position_received_at,
                    projection_version=POLICY_VERSION,
                )
            )
        self.session.flush()

    @managed_write
    def recover_open(self, now: str, connector: str | None = None):
        self._check(True)
        query = select(PlaybackSessionsRow).where(
            PlaybackSessionsRow.state.in_(["pending", "playing", "paused"])
        )
        if connector is not None:
            query = query.where(PlaybackSessionsRow.connector_instance_id == connector)
        rows = self.session.scalars(query).all()
        for row in rows:
            self.cache.invalidate(row.id)
            events = self.events(row.id)
            if not events:
                continue
            sequence = max(item.event.sequence for item in events)
            self.session.merge(
                SessionRecoveriesRow(
                    session_id=row.id,
                    through_sequence=sequence,
                    recovered_at=now,
                    reason="backend_restart",
                )
            )
            self.session.flush()
            self.save_projection(row.id, reduce_session(events, (sequence, now)), now)
            self.rebuild_progress(row.id)

    @managed_write
    def replay_all(self, now: str):
        self._check(True)
        self.cache.clear()
        identities = list(self.session.scalars(select(PlaybackSessionsRow.id)))
        for identity in identities:
            self.save_projection(
                identity, reduce_session(self.events(identity), self.recovery(identity)), now
            )
        for identity in identities:
            self.rebuild_progress(identity)

    def youtube_category_history(self, cursor: str | None, limit: int) -> dict:
        self._check()
        asset = SourceAssetsRow
        session = PlaybackSessionsRow
        playable = PlayableItemsRow
        ordinal = session.first_ingest_ordinal
        key = asset.source_key
        watched = (session.active_time_ms > 0) | (session.position_ms > 0) | (session.completed == 1)
        eligible = (
            select(
                key.label("video_id"),
                func.coalesce(func.max(case((watched, ordinal))), func.max(ordinal)).label("latest"),
            )
            .join(session, session.source_asset_id == asset.id)
            .where(
                asset.provider == "youtube",
                func.length(key) == 11,
                key.bool_op("NOT GLOB")("*[^A-Za-z0-9_-]*"),
            )
        )
        if cursor is not None:
            eligible = eligible.where(key > cursor)
        page = eligible.group_by(key).order_by(key).limit(limit + 1).cte("category_video_page")

        # Re-pairing can create a new asset for a video. Keep the latest known
        # value per field when a newer observation does not have that label.
        def latest_label(column, missing):
            return func.first_value(column).over(
                partition_by=key, order_by=(missing, ordinal.desc()), rows=(None, None)
            )

        metadata = (
            select(
                key.label("video_id"),
                func.row_number().over(partition_by=key, order_by=ordinal.desc()).label("rank"),
                latest_label(
                    playable.display_title, playable.display_title == "Unmatched media"
                ).label("title"),
                latest_label(asset.youtube_channel, asset.youtube_channel.is_(None)).label("youtube_channel"),
                latest_label(asset.youtube_category, asset.youtube_category.is_(None)).label("youtube_category"),
                latest_label(asset.youtube_description, asset.youtube_description.is_(None)).label("youtube_description"),
            )
            .select_from(page)
            .join(asset, (key == page.c.video_id) & (asset.provider == "youtube"))
            .join(session, session.source_asset_id == asset.id)
            .join(playable, playable.id == asset.playable_id)
            .subquery()
        )
        query = (
            select(
                page.c.video_id.label("youtube_video_id"),
                metadata.c.title,
                metadata.c.youtube_channel,
                metadata.c.youtube_category,
                metadata.c.youtube_description,
                session.started_at,
                ordinal.label("first_ingest_ordinal"),
            )
            .join(session, ordinal == page.c.latest)
            .join(metadata, (metadata.c.video_id == page.c.video_id) & (metadata.c.rank == 1))
            .order_by(page.c.video_id)
        )
        rows = self.session.execute(query).mappings().all()
        return {
            "items": [dict(row) for row in rows[:limit]],
            "next_cursor": rows[limit - 1]["youtube_video_id"] if len(rows) > limit else None,
        }

    def page(
        self, kind: str, cursor: str | None, limit: int, *, history: str | None = None
    ) -> dict:
        self._check()
        if kind == "sessions":
            query = (
                select(
                    PlaybackSessionsRow,
                    PlayableItemsRow,
                    SourceAssetsRow,
                    MediaItemsRow.canonical_title,
                )
                .join(SourceAssetsRow, PlaybackSessionsRow.source_asset_id == SourceAssetsRow.id)
                .join(PlayableItemsRow, SourceAssetsRow.playable_id == PlayableItemsRow.id)
                .outerjoin(MediaItemsRow, PlayableItemsRow.parent_media_id == MediaItemsRow.id)
            )
            ordinal = PlaybackSessionsRow.first_ingest_ordinal
            if history is not None:
                ranked = _history_rows(history)
                query = (
                    query.join(ranked, ranked.c.session_id == PlaybackSessionsRow.id)
                    .where(ranked.c.newest == 1)
                    .add_columns(ranked.c.history_key, ranked.c.position_ms, ranked.c.duration_ms)
                )
                started = func.coalesce(PlaybackSessionsRow.started_at, "")
                if cursor:
                    parts = cursor.split(",")
                    if (
                        len(parts) != 3
                        or parts[0] != history
                        or (parts[1] and not re.fullmatch(UTC_PATTERN, parts[1]))
                    ):
                        raise PlaybackError("invalid_cursor", 422)
                    stamp, before = parts[1], _session_ordinal(parts[2])
                    query = query.where(
                        (started < stamp) | ((started == stamp) & (ordinal < before))
                    )
                query = query.order_by(started.desc(), ordinal.desc())
            else:
                query = query.add_columns(
                    literal(None), PlaybackSessionsRow.position_ms, PlaybackSessionsRow.duration_ms
                )
                if cursor:
                    query = query.where(ordinal < _session_ordinal(cursor))
                query = query.order_by(ordinal.desc())
            rows = self.session.execute(query.limit(limit + 1)).all()
            items = [
                {
                    "id": row.id,
                    "device_id": row.device_id,
                    "title": playable.display_title,
                    "playable_id": playable.id,
                    "identity_status": playable.identity_status,
                    "source": asset.provider,
                    **_bookmark_metadata(asset, playable.display_title),
                    **({"youtube_description": asset.youtube_description}
                       if history == "youtube" and asset.youtube_description else {}),
                    "file_path": asset.file_path,
                    "state": row.state,
                    **({"history_key": history_key} if history_key is not None else {}),
                    "position_ms": position,
                    "duration_ms": duration,
                    "active_time_ms": row.active_time_ms,
                    "completed": bool(row.completed),
                    "started_at": row.started_at,
                    "playable_kind": playable.kind,
                    "series_id": playable.parent_media_id,
                    "series_title": series_title,
                    "season_number": playable.season_number,
                    "episode_number": playable.episode_number,
                    "ended_at": row.ended_at,
                    "first_ingest_ordinal": row.first_ingest_ordinal,
                    "diagnostics": list(self.checkpoint(row.id).projection.diagnostics),
                }
                for row, playable, asset, series_title, history_key, position, duration in rows[
                    :limit
                ]
            ]
            next_cursor = None
            if len(rows) > limit:
                edge = rows[limit - 1][0]
                next_cursor = str(edge.first_ingest_ordinal)
                if history is not None:
                    next_cursor = f"{history},{edge.started_at or ''},{next_cursor}"
        else:
            query = (
                select(MediaProgressRow, PlayableItemsRow, SourceAssetsRow)
                .join(PlayableItemsRow, MediaProgressRow.playable_id == PlayableItemsRow.id)
                .join(
                    PlaybackSessionsRow, MediaProgressRow.last_session_id == PlaybackSessionsRow.id
                )
                .join(SourceAssetsRow, PlaybackSessionsRow.source_asset_id == SourceAssetsRow.id)
            )
            if cursor:
                if not re.fullmatch(r"[0-9a-f-]{36},[0-9a-f-]{36}", cursor):
                    raise PlaybackError("invalid_cursor", 422)
                playable, device = cursor.split(",")
                query = query.where(
                    (MediaProgressRow.playable_id > playable)
                    | (
                        (MediaProgressRow.playable_id == playable)
                        & (MediaProgressRow.device_id > device)
                    )
                )
            rows = self.session.execute(
                query.order_by(MediaProgressRow.playable_id, MediaProgressRow.device_id).limit(
                    limit + 1
                )
            ).all()
            items = [
                {
                    "playable_id": row.playable_id,
                    "device_id": row.device_id,
                    "title": playable.display_title,
                    "identity_status": playable.identity_status,
                    "position_ms": row.position_ms,
                    "completed": bool(row.completed),
                    "current_session_completed": bool(row.current_session_completed),
                    "last_session_id": row.last_session_id,
                    "source": asset.provider,
                    **_bookmark_metadata(asset, playable.display_title),
                    "file_path": asset.file_path,
                    "updated_at": row.updated_at,
                }
                for row, playable, asset in rows[:limit]
            ]
            next_cursor = (
                f"{rows[limit - 1][0].playable_id},{rows[limit - 1][0].device_id}"
                if len(rows) > limit
                else None
            )
        return {"items": items, "next_cursor": next_cursor}


def _history_rows(source: str):
    session = PlaybackSessionsRow
    asset = SourceAssetsRow
    episode_key = literal("anime:") + asset.device_id + ":" + asset.playable_id
    matching_anime = aliased(SourceAssetsRow)
    linked_to_anime = (
        select(matching_anime.id)
        .where(
            matching_anime.provider == "anime_browser",
            matching_anime.device_id == asset.device_id,
            matching_anime.playable_id == asset.playable_id,
        )
        .exists()
    )
    local = asset.provider.in_(("vlc", "mediamark"))
    key = case(
        ((asset.provider == "anime_browser") | (local & linked_to_anime & (source == "all")), episode_key),
        (
            local,
            literal("file:") + asset.device_id + ":" + asset.source_key,
        ),
        (asset.provider == "youtube", literal("youtube:") + asset.source_key),
        else_=literal("session:") + session.id,
    )
    newest = session.first_ingest_ordinal.desc()
    bookmark_order = (session.position_ms.is_(None), newest)
    rows = select(
        session.id.label("session_id"),
        key.label("history_key"),
        func.row_number().over(partition_by=key, order_by=newest).label("newest"),
        func.first_value(session.position_ms)
        .over(partition_by=key, order_by=bookmark_order)
        .label("position_ms"),
        func.first_value(session.duration_ms)
        .over(partition_by=key, order_by=bookmark_order)
        .label("duration_ms"),
    ).join(asset, session.source_asset_id == asset.id)
    if source == "youtube":
        rows = rows.where(asset.provider == "youtube")
    elif source == "anime":
        rows = rows.where(asset.provider == "anime_browser")
    elif source == "local":
        rows = rows.where(asset.provider.in_(("vlc", "mediamark")))
    return rows.subquery()


def _legacy_episode_path(host: str, digest: str, title: str) -> str | None:
    # Earlier captures kept only SHA-256([host, pathname, lowercased page label]).
    label = title.lower()
    stem = re.split(r"\s+[|??-]\s+", label.removeprefix("watch "))[0]
    slug = re.sub(r"[^a-z0-9]+", "-", stem).strip("-")
    if not slug:
        return None
    for path in (f"/{slug}/", f"/{slug}"):
        data = json.dumps([host, path, label], ensure_ascii=False, separators=(",", ":"))
        if hashlib.sha256(data.encode()).hexdigest() == digest:
            return path
    return None


def _bookmark_metadata(asset: SourceAssetsRow, title: str) -> dict[str, str]:
    if asset.provider == "anime_browser":
        host, _, digest = asset.source_key.partition(":")
        if re.fullmatch(r"[a-z0-9.-]{1,253}", host) and re.fullmatch(r"[0-9a-f]{64}", digest):
            metadata = {"episode_site": host, "episode_cover_id": asset.id}
            origin = "https://" + host
            path = (asset.source_url.removeprefix(origin) if asset.source_url
                    else _legacy_episode_path(host, digest, title))
            if path and path.startswith("/"):
                metadata["episode_path"] = path
            return metadata
    if asset.provider == "youtube" and re.fullmatch(r"[A-Za-z0-9_-]{11}", asset.source_key):
        metadata = {"youtube_video_id": asset.source_key}
        if asset.youtube_channel:
            metadata["youtube_channel"] = asset.youtube_channel
        if asset.youtube_category:
            metadata["youtube_category"] = asset.youtube_category
        return metadata
    return {}


def _session_ordinal(value: str) -> int:
    if not re.fullmatch(r"[1-9][0-9]{0,18}", value) or int(value) > 9223372036854775807:
        raise PlaybackError("invalid_cursor", 422)
    return int(value)
