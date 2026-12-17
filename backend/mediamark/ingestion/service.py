"""Transactional intake shared by trusted in-process producers and scoped HTTP."""

import ntpath
import re
import unicodedata
from collections.abc import Callable

from mediamark.domain.playback import PlaybackError, PlaybackEvent
from mediamark.ingestion.canonical import canonical_event_bytes, canonical_event_hash
from mediamark.ingestion.events import PlaybackEventV1
from mediamark.ingestion.ports import PlaybackUnitOfWork
from mediamark.projection.reducer import reduce_session


class IntakeService:
    def __init__(
        self,
        uow: Callable[[], PlaybackUnitOfWork],
        clock: Callable[[], str],
        new_id: Callable[[], str],
        reducer=reduce_session,
    ):
        self.uow = uow
        self.clock = clock
        self.new_id = new_id
        self.reducer = reducer

    def accept(
        self,
        dto: PlaybackEventV1,
        device: str,
        connector: str,
        *,
        display_label: str | None = None,
        source_path: str | None = None,
        youtube_channel: str | None = None,
        youtube_category: str | None = None,
        youtube_description: str | None = None,
        episode_path: str | None = None,
    ) -> dict:
        # Do not trust an unchecked Pydantic copy or payload IDs as authorization.
        dto = PlaybackEventV1.model_validate(dto.wire_dict())
        if episode_path is not None and (
            dto.source != "anime_browser"
            or not re.fullmatch(r"/[a-zA-Z0-9._~-][a-zA-Z0-9._~/-]{0,1022}", episode_path)
            or any(part in (".", "..") for part in episode_path.split("/"))
        ):
            raise PlaybackError("invalid_episode_page", 422)
        if source_path is not None:
            if (
                type(source_path) is not str
                or len(source_path) > 32768
                or not re.match(r"^[A-Za-z]:\\", source_path)
                or any(ord(char) < 32 for char in source_path)
            ):
                raise PlaybackError("invalid_source_path", 422)
            try:
                source_path.encode("utf-8")
            except UnicodeError:
                raise PlaybackError("invalid_source_path", 422) from None
            source_path = ntpath.normpath(source_path)
        if display_label is not None:
            if (
                type(display_label) is not str
                or not display_label.strip()
                or len(display_label) > 256
                or any(unicodedata.category(char) in {"Cc", "Cf"} for char in display_label)
            ):
                raise PlaybackError("invalid_source_label", 422)
            try:
                display_label.encode("utf-8")
            except UnicodeError:
                raise PlaybackError("invalid_source_label", 422) from None
        if dto.device_id != device or dto.connector_instance_id != connector:
            raise PlaybackError("scope_denied", 403)
        digest = canonical_event_hash(dto)
        event = PlaybackEvent(**dto.wire_dict())
        with self.uow() as work:
            store = work.playback
            store.authorize(device, connector, event.source)
            existing = store.find_event(event.event_id)
            if existing:
                if existing.canonical_hash != digest:
                    raise PlaybackError("event_conflict")
                return {
                    "status": "duplicate",
                    "event_id": event.event_id,
                    "ingest_ordinal": existing.ordinal,
                }
            if store.recovery(event.session_id):
                raise PlaybackError("session_closed")
            now = self.clock()
            store.bind(event, now, self.new_id(), self.new_id())
            neighbors = store.event_neighbors(event.session_id, event.sequence)
            for neighbor in neighbors:
                prior = neighbor.event
                if prior.sequence == event.sequence:
                    raise PlaybackError("sequence_conflict")
                if (
                    prior.sequence < event.sequence
                    and prior.observed_monotonic_ms > event.observed_monotonic_ms
                ) or (
                    prior.sequence > event.sequence
                    and prior.observed_monotonic_ms < event.observed_monotonic_ms
                ):
                    raise PlaybackError("monotonic_conflict", 422)
            stored = store.append(event, canonical_event_bytes(dto).decode("utf-8"), digest, now)
            if any(value is not None for value in (
                display_label, source_path, episode_path, youtube_channel, youtube_category, youtube_description,
            )):
                store.label_source(
                    event.session_id, display_label.strip() if display_label else None, source_path,
                    youtube_channel=youtube_channel, youtube_category=youtube_category,
                    youtube_description=youtube_description, episode_path=episode_path,
                )
            projection = store.project_session(event.session_id, stored, self.reducer)
            store.save_projection(event.session_id, projection, now)
            store.rebuild_progress(event.session_id, projection)
            work.commit()
            return {
                "status": "accepted",
                "event_id": event.event_id,
                "ingest_ordinal": stored.ordinal,
            }

    def page(
        self, kind: str, cursor: str | None, limit: int, *, history: str | None = None
    ) -> dict:
        if kind not in {"sessions", "progress"} or not 1 <= limit <= 200:
            raise PlaybackError("invalid_query", 422)
        if history is not None and (
            kind != "sessions" or history not in {"all", "youtube", "local", "anime"}
        ):
            raise PlaybackError("invalid_query", 422)
        with self.uow() as work:
            return work.playback.page(kind, cursor, limit, history=history)

    def recover(self) -> None:
        with self.uow() as work:
            work.playback.recover_open(self.clock())
            work.commit()

    def provision(self, device: str, connector: str, source: str) -> None:
        with self.uow() as work:
            work.playback.provision(device, connector, source)
            work.commit()

    def replay(self) -> None:
        """Explicit maintenance operation; no unauthenticated/replay HTTP route."""
        with self.uow() as work:
            work.playback.replay_all(self.clock())
            work.commit()
