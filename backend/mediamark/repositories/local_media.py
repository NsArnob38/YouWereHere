"""Imported file references and exact-path identity; no player I/O or raw event edits."""

from sqlalchemy import case, func, select, tuple_
from sqlalchemy.exc import IntegrityError

from mediamark.db.models import (
    ManualMatchesRow,
    MediaItemsRow,
    PlayableItemsRow,
    PlaybackSessionsRow,
    SourceAssetsRow,
)
from mediamark.domain.playback import PlaybackError
from mediamark.local_media.contracts import ImportFiles
from mediamark.repositories.playback import latest_local_session


class SqlAlchemyLocalMedia:
    def __init__(self, session, guard):
        self.session, self.guard = session, guard

    def check(self, write=False):
        self.guard._assert_owner()
        if write and not self.guard._writable:
            raise PlaybackError("storage_unavailable", 503)

    def import_files(self, command: ImportFiles, files, device, connector, now, new_id):
        try:
            return self._import_files(command, files, device, connector, now, new_id)
        except IntegrityError:
            raise PlaybackError("import_conflict", 409) from None

    def _import_files(self, command: ImportFiles, files, device, connector, now, new_id):
        self.check(True)
        series = None
        if command.series_id:
            series = self.session.get(MediaItemsRow, command.series_id)
            if not series or series.kind != "series":
                raise PlaybackError("invalid_series", 422)
        elif command.series_title:
            candidates = self.session.scalars(
                select(MediaItemsRow).where(
                    MediaItemsRow.kind == "series",
                    MediaItemsRow.canonical_title == command.series_title,
                )
            ).all()
            if len(candidates) > 1:
                raise PlaybackError("ambiguous_series", 409)
            series = candidates[0] if candidates else None
        result = []
        for index, ((path, key), entry) in enumerate(zip(files, command.files, strict=True)):
            existing = self.session.scalar(
                select(SourceAssetsRow).where(
                    SourceAssetsRow.connector_instance_id == connector,
                    SourceAssetsRow.source_key == key,
                )
            )
            if existing:
                result.append({"id": existing.id, "existing": True})
                continue
            peer = self._local_playable(device, key)
            playable = self.session.get(PlayableItemsRow, peer) if peer else None
            manual = playable is not None and (
                playable.identity_status == "confirmed"
                or self.session.scalar(
                    select(ManualMatchesRow.id)
                    .where(ManualMatchesRow.playable_id == playable.id)
                    .limit(1)
                )
                is not None
            )
            if not manual:
                if command.kind == "episode" and series is None:
                    series = MediaItemsRow(
                        id=new_id(),
                        kind="series",
                        canonical_title=command.series_title,
                        created_at=now,
                        updated_at=now,
                    )
                    self.session.add(series)
                    self.session.flush()
                if playable is None:
                    playable = PlayableItemsRow(id=new_id(), created_at=now)
                    self.session.add(playable)
                playable.kind, playable.display_title, playable.identity_status = (
                    command.kind,
                    entry.title,
                    "confirmed",
                )
                playable.parent_media_id = series.id if series else None
                playable.season_number = command.season if series else None
                playable.episode_number = (
                    (
                        entry.episode_number
                        if entry.episode_number is not None
                        else command.first_episode + index
                    )
                    if series
                    else None
                )
                playable.absolute_number = None
                self.session.flush()
            asset = SourceAssetsRow(
                id=new_id(),
                device_id=device,
                connector_instance_id=connector,
                provider="mediamark",
                source_key=key,
                file_path=path,
                playable_id=playable.id,
            )
            self.session.add(asset)
            self.session.flush()
            result.append({"id": asset.id, "existing": bool(manual)})
        return result

    def _local_playable(self, device, key):
        peers = set(
            self.session.scalars(
                select(SourceAssetsRow.playable_id).where(
                    SourceAssetsRow.device_id == device,
                    SourceAssetsRow.source_key == key,
                    SourceAssetsRow.provider.in_(("vlc", "mediamark")),
                )
            )
        )
        if len(peers) > 1:
            raise PlaybackError("local_identity_conflict", 409)
        return next(iter(peers), None)

    def from_history(self, device, connector, key, path, new_id):
        self.check(True)
        asset = self.session.scalar(
            select(SourceAssetsRow).where(
                SourceAssetsRow.connector_instance_id == connector,
                SourceAssetsRow.device_id == device,
                SourceAssetsRow.source_key == key,
            )
        )
        if asset is None:
            playable = self._local_playable(device, key)
            if playable is None:
                raise PlaybackError("local_media_not_found", 404)
            asset = SourceAssetsRow(
                id=new_id(),
                device_id=device,
                connector_instance_id=connector,
                provider="mediamark",
                source_key=key,
                file_path=path,
                playable_id=playable,
            )
            self.session.add(asset)
            self.session.flush()
        return self.get(asset.id, private=False)

    def _query(self):
        return (
            select(SourceAssetsRow, PlayableItemsRow, PlaybackSessionsRow, MediaItemsRow)
            .join(PlayableItemsRow, SourceAssetsRow.playable_id == PlayableItemsRow.id)
            .outerjoin(
                PlaybackSessionsRow,
                PlaybackSessionsRow.id
                == latest_local_session(SourceAssetsRow.device_id, SourceAssetsRow.source_key),
            )
            .outerjoin(MediaItemsRow, PlayableItemsRow.parent_media_id == MediaItemsRow.id)
            .where(SourceAssetsRow.provider == "mediamark")
        )

    def _value(self, row, private=False):
        asset, playable, progress, series = row
        value = {
            "id": asset.id,
            "playable_id": playable.id,
            "title": playable.display_title,
            "kind": playable.kind,
            "series_title": series.canonical_title if series else None,
            "series_id": playable.parent_media_id,
            "season_number": playable.season_number,
            "episode_number": playable.episode_number,
            "absolute_number": playable.absolute_number,
            "position_ms": progress.position_ms if progress else 0,
            "last_session_id": progress.id if progress else None,
        }
        if private:
            value.update(
                file_path=asset.file_path,
                source_key=asset.source_key,
                device_id=asset.device_id,
                connector_instance_id=asset.connector_instance_id,
            )
        return value

    def list_files(self, cursor, limit):
        self.check()
        query = self._query()
        ordering = (
            func.lower(
                func.coalesce(MediaItemsRow.canonical_title, PlayableItemsRow.display_title)
            ),
            func.coalesce(PlayableItemsRow.season_number, -1),
            func.coalesce(PlayableItemsRow.episode_number, -1),
            func.lower(PlayableItemsRow.display_title),
            SourceAssetsRow.id,
        )
        if cursor:
            anchor = self.session.execute(
                self._query().with_only_columns(*ordering).where(SourceAssetsRow.id == cursor)
            ).one_or_none()
            if anchor is None:
                raise PlaybackError("invalid_cursor", 422)
            query = query.where(tuple_(*ordering) > tuple_(*anchor))
        rows = self.session.execute(query.order_by(*ordering).limit(limit + 1)).all()
        return {
            "items": [self._value(row) for row in rows[:limit]],
            "next_cursor": rows[limit - 1][0].id if len(rows) > limit else None,
        }

    def get(self, identity, *, private=True):
        self.check()
        row = self.session.execute(
            self._query().where(SourceAssetsRow.id == identity)
        ).one_or_none()
        if not row:
            raise PlaybackError("local_media_not_found", 404)
        return self._value(row, private)

    def _group_columns(self):
        is_series = (PlayableItemsRow.kind == "episode") & (MediaItemsRow.kind == "series")
        return (
            case((is_series, MediaItemsRow.id), else_=PlayableItemsRow.id),
            case((is_series, MediaItemsRow.canonical_title), else_=PlayableItemsRow.display_title),
            case((is_series, "series"), else_=PlayableItemsRow.kind),
        )

    def groups(self, search, kind, cursor, limit):
        self.check()
        identity, title, category = self._group_columns()
        query = (
            self._query()
            .with_only_columns(
                identity.label("id"),
                title.label("title"),
                category.label("kind"),
                func.count(func.distinct(PlayableItemsRow.id)).label("playable_count"),
            )
            .group_by(identity, title, category)
        )
        if search:
            query = query.where(title.contains(search, autoescape=True))
        if kind:
            query = query.where(category == kind)
        grouped = query.subquery()
        order = (func.lower(grouped.c.title), grouped.c.id)
        listing = select(grouped)
        if cursor:
            anchor = self.session.execute(
                select(*order).where(grouped.c.id == cursor)
            ).one_or_none()
            if not anchor:
                raise PlaybackError("invalid_cursor", 422)
            listing = listing.where(tuple_(*order) > tuple_(*anchor))
        rows = self.session.execute(listing.order_by(*order).limit(limit + 1)).mappings().all()
        return {
            "items": [dict(row) for row in rows[:limit]],
            "next_cursor": rows[limit - 1]["id"] if len(rows) > limit else None,
        }

    def group_items(self, group, season, cursor, limit):
        self.check()
        identity, _, _ = self._group_columns()
        query = self._query().where(identity == group)
        if season is not None:
            query = query.where(PlayableItemsRow.season_number == season)
        order = (
            func.coalesce(PlayableItemsRow.season_number, -1),
            func.coalesce(PlayableItemsRow.episode_number, PlayableItemsRow.absolute_number, -1),
            SourceAssetsRow.id,
        )
        if cursor:
            anchor = self.session.execute(
                query.with_only_columns(*order).where(SourceAssetsRow.id == cursor)
            ).one_or_none()
            if not anchor:
                raise PlaybackError("invalid_cursor", 422)
            query = query.where(tuple_(*order) > tuple_(*anchor))
        rows = self.session.execute(query.order_by(*order).limit(limit + 1)).all()
        seasons = self.session.scalars(
            self._query()
            .with_only_columns(PlayableItemsRow.season_number)
            .where(identity == group, PlayableItemsRow.season_number.is_not(None))
            .distinct()
            .order_by(PlayableItemsRow.season_number)
        ).all()
        return {
            "items": [self._value(row) for row in rows[:limit]],
            "seasons": list(seasons),
            "next_cursor": rows[limit - 1][0].id if len(rows) > limit else None,
        }

    def neighbors(self, asset):
        self.check()
        current = self.get(asset)
        if current["kind"] != "episode" or not current["series_id"]:
            return {"previous": None, "next": None}
        query = self._query().where(
            PlayableItemsRow.kind == "episode",
            PlayableItemsRow.parent_media_id == current["series_id"],
            PlayableItemsRow.id != current["playable_id"],
        )
        order = (
            func.coalesce(PlayableItemsRow.season_number, -1),
            func.coalesce(PlayableItemsRow.episode_number, PlayableItemsRow.absolute_number, -1),
            SourceAssetsRow.id,
        )
        anchor = self.session.execute(
            self._query().with_only_columns(*order).where(SourceAssetsRow.id == asset)
        ).one()
        result = {}
        for name, comparison, sorting in [
            ("previous", tuple_(*order) < tuple_(*anchor), [column.desc() for column in order]),
            ("next", tuple_(*order) > tuple_(*anchor), list(order)),
        ]:
            row = self.session.execute(
                query.where(comparison).order_by(*sorting).limit(1)
            ).one_or_none()
            result[name] = self._value(row) if row else None
        return result
