"""Explicit local import and one bounded in-app observation session."""

import json
import threading
from collections.abc import Callable

from mediamark.connectors.local_files import MEDIA_EXTENSIONS, file_key, validated_file
from mediamark.domain.playback import PlaybackError
from mediamark.ingestion.events import PlaybackEventV1
from mediamark.ingestion.service import IntakeService
from mediamark.local_media.contracts import ImportFiles, LocalMediaWork, ObservationBody


class LocalMediaService:
    def __init__(
        self, intake: IntakeService, uow: Callable[[], LocalMediaWork], compatibility=None
    ):
        self.intake, self.uow = intake, uow
        self.lock = threading.RLock()
        self.active = None
        self.compatibility = compatibility

    def prepare(self, identity):
        item = self.file(identity)
        if self.compatibility is None:
            return {"state": "ready", "converted": False}
        return self.compatibility.prepare(validated_file(item["file_path"], item["source_key"]))

    def preparation(self, identity):
        item = self.file(identity)
        if self.compatibility is None:
            return {"state": "ready", "converted": False}
        return self.compatibility.status(validated_file(item["file_path"], item["source_key"]))

    def playback_file(self, identity):
        item = self.file(identity)
        source = validated_file(item["file_path"], item["source_key"])
        return str(self.compatibility.playback_file(source) if self.compatibility else source)

    def stream(self, identity):
        item = self.file(identity)
        if self.compatibility is None:
            return {"streaming": False}
        try:
            return self.compatibility.begin_stream(
                validated_file(item["file_path"], item["source_key"])
            )
        except PlaybackError:
            raise
        except (OSError, ValueError, UnicodeError):
            raise PlaybackError("stream_cache_unavailable", 409) from None

    def stream_data(self, identity, stream, segment=None, cancelled=None):
        item = self.file(identity)
        source = validated_file(item["file_path"], item["source_key"])
        manager = self.compatibility.segments if self.compatibility else None
        if manager is None:
            raise PlaybackError("stream_closed", 409)
        try:
            return (
                manager.manifest(source, stream)
                if segment is None
                else manager.segment(source, stream, segment, cancelled)
            )
        except PlaybackError:
            raise
        except (OSError, ValueError, UnicodeError):
            raise PlaybackError("stream_cache_unavailable", 409) from None

    def close_stream(self, identity, stream):
        # Cancellation must still work if the registered original disappeared.
        with self.uow() as work:
            item = work.local_media.get(identity)
        manager = self.compatibility.segments if self.compatibility else None
        if manager:
            manager.cancel(item["file_path"], stream)
        return {"status": "closed"}

    def import_files(self, command: ImportFiles):
        files = []
        for entry in command.files:
            path = validated_file(entry.path)
            if path.suffix.lower() not in MEDIA_EXTENSIONS:
                raise PlaybackError("unsupported_media_file", 422)
            files.append((str(path), file_key(str(path))))
        if len({key for _, key in files}) != len(files):
            raise PlaybackError("duplicate_import_file", 422)
        with self.lock, self.uow() as work:
            device, connector = work.playback.local_connector(
                "mediamark", "native", self.intake.new_id()
            )
            result = work.local_media.import_files(
                command, files, device, connector, self.intake.clock(), self.intake.new_id
            )
            work.commit()
            return {"items": result}

    def list_files(self, cursor, limit):
        with self.uow() as work:
            return work.local_media.list_files(cursor, limit)

    def from_history(self, session: str):
        with self.uow() as work:
            target = work.playback.resume_target(session)
        if target.source not in {"vlc", "mediamark"} or not target.file_path:
            raise PlaybackError("local_path_unavailable", 409)
        path = validated_file(target.file_path, target.source_key)
        if path.suffix.lower() not in MEDIA_EXTENSIONS:
            raise PlaybackError("unsupported_media_file", 422)
        with self.lock, self.uow() as work:
            device, connector = work.playback.local_connector(
                "mediamark", "native", self.intake.new_id()
            )
            if device != target.device_id:
                raise PlaybackError("resume_source_unavailable", 409)
            item = work.local_media.from_history(
                device, connector, target.source_key, str(path), self.intake.new_id
            )
            work.commit()
            return item

    def groups(self, search, kind, cursor, limit):
        with self.uow() as work:
            return work.local_media.groups(search, kind, cursor, limit)

    def group_items(self, group, season, cursor, limit):
        with self.uow() as work:
            return work.local_media.group_items(group, season, cursor, limit)

    def neighbors(self, asset):
        with self.uow() as work:
            return work.local_media.neighbors(asset)

    def file(self, identity):
        with self.uow() as work:
            value = work.local_media.get(identity)
        validated_file(value["file_path"], value["source_key"])
        return value

    def start(self, identity):
        with self.lock:
            self.close()
            item = self.file(identity)
            with self.uow() as work:
                work.playback.provision(
                    item["device_id"], item["connector_instance_id"], "mediamark"
                )
                work.commit()
            session = self.intake.new_id()
            self.active = {
                "session": session,
                "item": item,
                "next": 0,
                "pending": None,
                "last": None,
                "last_body": None,
                "last_result": None,
                "closing": None,
            }
            return {
                "session_id": session,
                "position_ms": item["position_ms"],
                "title": item["title"],
            }

    def observe(self, session, body: ObservationBody):
        with self.lock:
            actor = self.active
            if not actor or actor["session"] != session:
                raise PlaybackError("local_session_closed", 409)
            serialized = json.dumps(body.model_dump(), sort_keys=True)
            if body.sequence == actor["next"] - 1 and actor["last_body"] == serialized:
                return actor["last_result"]
            if actor["closing"]:
                raise PlaybackError("local_session_closed", 409)
            if body.sequence != actor["next"]:
                raise PlaybackError("observation_sequence_conflict", 409)
            if body.sequence == 0 and body.state == "stopped":
                raise PlaybackError("invalid_initial_observation", 422)
            pending = actor["pending"]
            if pending and pending[0] != serialized:
                raise PlaybackError("observation_conflict", 409)
            item = actor["item"]
            if pending:
                dto = pending[1]
            else:
                dto = PlaybackEventV1(
                    schema_version=1,
                    event_id=body.event_id,
                    session_id=session,
                    device_id=item["device_id"],
                    connector_instance_id=item["connector_instance_id"],
                    source="mediamark",
                    source_item_key=item["source_key"],
                    sequence=body.sequence,
                    event_type="snapshot" if body.sequence == 0 else body.kind,
                    occurred_at=self.intake.clock(),
                    observed_monotonic_ms=body.elapsed_ms,
                    position_ms=body.position_ms,
                    duration_ms=body.duration_ms,
                    playback_rate=body.rate,
                    observed_state=body.state,
                    reason="startup" if body.sequence == 0 else "observed",
                )
                actor["pending"] = (serialized, dto)
            result = self.intake.accept(dto, item["device_id"], item["connector_instance_id"])
            actor.update(
                next=body.sequence + 1,
                pending=None,
                last=dto,
                last_body=serialized,
                last_result=result,
            )
            return result

    def close(self, session=None):
        with self.lock:
            actor = self.active
            if not actor:
                return {"status": "closed"}
            if session is not None and session != actor["session"]:
                raise PlaybackError("local_session_closed", 409)
            if actor["pending"]:
                serialized, dto = actor["pending"]
                self.observe(actor["session"], ObservationBody.model_validate_json(serialized))
            last = actor["last"]
            if last and last.event_type != "stop":
                dto = actor["closing"] or last.model_copy(
                    update={
                        "event_id": self.intake.new_id(),
                        "sequence": actor["next"],
                        "event_type": "disconnect",
                        "observed_state": "disconnected",
                        "position_ms": None,
                        "reason": "user_action",
                        "occurred_at": self.intake.clock(),
                    }
                )
                actor["closing"] = dto
                self.intake.accept(dto, last.device_id, last.connector_instance_id)
            self.active = None
            return {"status": "closed"}
