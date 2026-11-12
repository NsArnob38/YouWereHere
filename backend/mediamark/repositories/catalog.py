import re

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError

from mediamark.db.models import ManualMatchesRow, MediaItemsRow, PlayableItemsRow, SourceAssetsRow
from mediamark.domain.playback import PlaybackError


class SqlAlchemyCatalogRepository:
    def __init__(self, session, playback):
        self.session, self.playback = session, playback

    @staticmethod
    def _view(row):
        return {column.name: getattr(row, column.name) for column in row.__table__.columns}

    def put(self, kind: str, values: dict, identity: str, now: str, create: bool) -> dict:
        self.playback._check(True)
        model = MediaItemsRow if kind == "media-items" else PlayableItemsRow
        row = self.session.get(model, identity)
        if not create and row is None:
            raise PlaybackError("catalog_not_found", 404)
        if row is None:
            row = model(id=identity, created_at=now)
            self.session.add(row)
        for key, value in values.items():
            setattr(row, key, value)
        if kind == "media-items":
            row.updated_at = now
        else:
            row.identity_status = "confirmed"
        try:
            self.session.flush()
        except IntegrityError:
            raise PlaybackError("catalog_constraint", 422) from None
        return self._view(row)

    def page(self, kind: str, query: str, cursor: str | None, limit: int) -> dict:
        self.playback._check()
        if kind == "source-assets":
            statement = select(SourceAssetsRow, PlayableItemsRow).join(
                PlayableItemsRow, SourceAssetsRow.playable_id == PlayableItemsRow.id
            )
            key = SourceAssetsRow.id
            title = PlayableItemsRow.display_title
        else:
            model = MediaItemsRow if kind == "media-items" else PlayableItemsRow
            statement = select(model)
            key = model.id
            title = (
                MediaItemsRow.canonical_title
                if kind == "media-items"
                else PlayableItemsRow.display_title
            )
        if cursor:
            if not re.fullmatch(
                r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}", cursor
            ):
                raise PlaybackError("invalid_cursor", 422)
            statement = statement.where(key > cursor)
        statement = (
            statement.where(title.contains(query, autoescape=True)).order_by(key).limit(limit + 1)
        )
        rows = self.session.execute(statement).all()
        if kind == "source-assets":
            items = [
                {
                    "id": asset.id,
                    "playable_id": playable.id,
                    "title": playable.display_title,
                    "identity_status": playable.identity_status,
                    "source": asset.provider,
                    "revision": self.session.scalar(
                        select(func.coalesce(func.max(ManualMatchesRow.revision), 0)).where(
                            ManualMatchesRow.source_asset_id == asset.id
                        )
                    ),
                }
                for asset, playable in rows[:limit]
            ]
        else:
            items = [self._view(row[0]) for row in rows[:limit]]
        return {"items": items, "next_cursor": rows[limit - 1][0].id if len(rows) > limit else None}

    def match(self, asset: str, playable: str, revision: int, identity: str, now: str) -> dict:
        self.playback._check(True)
        row = self.session.get(SourceAssetsRow, asset)
        target = self.session.get(PlayableItemsRow, playable)
        if row is None or target is None:
            raise PlaybackError("catalog_not_found", 404)
        current = self.session.scalar(
            select(func.coalesce(func.max(ManualMatchesRow.revision), 0)).where(
                ManualMatchesRow.source_asset_id == asset
            )
        )
        if current != revision:
            raise PlaybackError("match_revision_conflict")
        previous = row.playable_id
        self.session.add(
            ManualMatchesRow(
                id=identity,
                source_asset_id=asset,
                previous_playable_id=previous,
                playable_id=playable,
                revision=revision + 1,
                confirmed_at=now,
            )
        )
        row.playable_id = playable
        self.session.flush()
        self.playback.rebuild_playable(previous, row.device_id)
        self.playback.rebuild_playable(playable, row.device_id)
        return {"source_asset_id": asset, "playable_id": playable, "revision": revision + 1}
