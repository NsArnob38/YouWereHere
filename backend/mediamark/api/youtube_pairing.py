"""One explicitly approved browser writer for the current desktop runtime."""

import re
import unicodedata
from secrets import token_hex
from threading import Lock
from typing import Annotated
from urllib.parse import unquote

from fastapi import FastAPI, Request
from pydantic import BaseModel, ConfigDict, Field
from starlette.concurrency import run_in_threadpool

from mediamark.api.security import Credential
from mediamark.core.browser_bridge import ChromeBridge
from mediamark.domain.playback import PlaybackError
from mediamark.ingestion.events import PlaybackEventV1
from mediamark.ingestion.service import IntakeService


def _observed_title(encoded: str | None, limit: int = 256) -> str | None:
    if (
        not encoded
        or len(encoded) > limit * 12
        or not re.fullmatch(r"(?:[A-Za-z0-9_.!~*'()-]|%[0-9a-fA-F]{2})+", encoded)
    ):
        return None
    try:
        title = unquote(encoded, encoding="utf-8", errors="strict").strip()
    except UnicodeError:
        return None
    if (
        not title
        or len(title) > limit
        or any(unicodedata.category(char) in {"Cc", "Cf"} for char in title)
    ):
        return None
    return title


class YouTubePairing:
    def __init__(self, intake: IntakeService, bridge: ChromeBridge | None = None):
        self._intake = intake
        self.bridge = bridge
        self._lock = Lock()
        self._writer: tuple[str, Credential] | None = None

    @property
    def writer(self) -> tuple[str, Credential] | None:
        return self._writer

    def approve(
        self, extension_id: str, *, remember_port: int | None = None, restore: bool = False
    ) -> Credential:
        if not re.fullmatch(r"[a-p]{32}", extension_id):
            raise PlaybackError("invalid_extension_id", 422)
        with self._lock:
            if self._writer:
                raise PlaybackError("youtube_already_approved", 409)
            if remember_port is not None and self.bridge is None:
                raise PlaybackError("youtube_registration_unavailable", 503)
            with self._intake.uow() as work:
                device, connector = work.playback.local_connector(
                    "youtube", extension_id, self._intake.new_id()
                )
                work.commit()
            credential = Credential(token_hex(32), frozenset({"events:write"}), device, connector)
            self._writer = (f"chrome-extension://{extension_id}", credential)
            if remember_port is not None and self.bridge is not None:
                try:
                    if not restore:
                        self.bridge.register(extension_id)
                    self.bridge.publish(self.grant(extension_id, credential, remember_port))
                    if not restore:
                        self.bridge.allow()
                except (OSError, PlaybackError):
                    self._writer = None
                    raise
            return credential

    def restore(self, port: int):
        if self.bridge is None or self.bridge.blocked():
            return
        if extension := self.bridge.registered_extension():
            self.approve(extension, remember_port=port, restore=True)
            return
        with self._intake.uow() as work:
            previously_configured = work.playback.has_local_connector("youtube")
        # Earlier releases removed registration on disconnect without leaving a marker.
        if not previously_configured and self.bridge.bundled_extension():
            self.connect_bundled(port)

    def connect_bundled(self, port: int):
        if self.bridge is None or not (extension := self.bridge.bundled_extension()):
            raise PlaybackError("youtube_registration_unavailable", 503)
        self.approve(extension, remember_port=port)

    @staticmethod
    def grant(extension_id: str, writer: Credential, port: int):
        return {
            "port": port,
            "extension_id": extension_id,
            "token": writer.token,
            "device_id": writer.device_id,
            "connector_instance_id": writer.connector_instance_id,
        }

    def accept(
        self, event: PlaybackEventV1, credential: Credential, encoded_title: str | None = None,
        encoded_channel: str | None = None, encoded_category: str | None = None,
        encoded_description: str | None = None,
    ) -> dict:
        with self._lock:
            if (
                self._writer is None
                or self._writer[1] is not credential
                or event.source != "youtube"
                or not re.fullmatch(r"[A-Za-z0-9_-]{11}", event.source_item_key)
                or event.device_id != credential.device_id
                or event.connector_instance_id != credential.connector_instance_id
            ):
                raise PlaybackError("connector_denied", 403)
            title, channel, category = (
                (None, None, None) if event.event_type == "disconnect" else
                tuple(_observed_title(value) for value in (encoded_title, encoded_channel, encoded_category))
            )
            description = _observed_title(encoded_description, 160) if event.event_type != "disconnect" else None
            return self._intake.accept(
                event, event.device_id, event.connector_instance_id, display_label=title,
                youtube_channel=channel, youtube_category=category, youtube_description=description,
            )

    def disconnect(self) -> None:
        with self._lock:
            if self._writer is not None:
                connector = self._writer[1].connector_instance_id
                with self._intake.uow() as work:
                    work.playback.disable_connector(connector)
                    work.playback.recover_open(self._intake.clock(), connector)
                    work.commit()
                self._writer = None
            if self.bridge is not None:
                self.bridge.forget()


class ExtensionApproval(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid")
    extension_id: Annotated[str, Field(pattern=r"^[a-p]{32}$")]


def register_youtube_pairing(app: FastAPI, pairing: YouTubePairing, port: int):
    @app.get("/api/v1/connectors/youtube")
    async def youtube_status(request: Request):
        if request.query_params:
            raise PlaybackError("invalid_query", 422)
        writer = pairing.writer
        extension_id = writer[0].removeprefix("chrome-extension://") if writer else None
        if pairing.bridge is not None:
            registered = await run_in_threadpool(pairing.bridge.registered_extension)
            return {
                "extension_id": extension_id or registered,
                "connected": writer is not None,
                "bundled": await run_in_threadpool(pairing.bridge.bundled_extension) is not None,
            }
        return {"extension_id": extension_id}

    @app.post("/api/v1/connectors/youtube/approve")
    async def youtube_approve(request: Request, body: ExtensionApproval):
        if request.query_params:
            raise PlaybackError("invalid_query", 422)
        writer = await run_in_threadpool(pairing.approve, body.extension_id)
        return pairing.grant(body.extension_id, writer, port)

    @app.post("/api/v1/connectors/youtube/remember")
    async def youtube_remember(request: Request, body: ExtensionApproval):
        if request.query_params:
            raise PlaybackError("invalid_query", 422)
        await run_in_threadpool(pairing.approve, body.extension_id, remember_port=port)
        return {"status": "approved"}

    @app.post("/api/v1/connectors/youtube/disconnect")
    async def youtube_disconnect(request: Request):
        if request.query_params or await request.body():
            raise PlaybackError("invalid_request", 422)
        await run_in_threadpool(pairing.disconnect)
        return {"status": "disabled"}

    @app.post("/api/v1/connectors/youtube/connect")
    async def youtube_connect(request: Request):
        if request.query_params or await request.body():
            raise PlaybackError("invalid_request", 422)
        await run_in_threadpool(pairing.connect_bundled, port)
        return {"status": "approved"}
