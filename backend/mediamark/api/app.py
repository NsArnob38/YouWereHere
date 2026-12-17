"""Versioned service-health routes with explicit, sanitized error responses."""

from collections.abc import Callable
from contextlib import asynccontextmanager
from typing import Literal

from fastapi import FastAPI, Query, Request
from fastapi.exceptions import RequestValidationError
from pydantic import ValidationError
from sqlalchemy.exc import SQLAlchemyError
from starlette.concurrency import run_in_threadpool
from starlette.exceptions import HTTPException
from starlette.responses import JSONResponse, Response

from mediamark.api.account import register_account
from mediamark.api.catalog import register_catalog
from mediamark.api.connections import register_connections
from mediamark.api.local_media import register_local_media
from mediamark.api.resume import register_resume
from mediamark.api.security import (
    EPISODE_COVERS_PATH,
    EPISODE_KEY_HEADER,
    EPISODE_PATH,
    EPISODE_TITLE_HEADER,
    EPISODE_PAGE_HEADER,
    YOUTUBE_METADATA_HEADERS,
    SecurityMiddleware,
    SecurityPolicy,
    error_response,
)
from mediamark.api.youtube_pairing import YouTubePairing, register_youtube_pairing
from mediamark.catalog.service import CatalogService
from mediamark.connectors.episode_covers import EpisodeCovers
from mediamark.connectors.vlc.automatic import AutomaticVlc
from mediamark.connectors.vlc.worker import VlcConnection
from mediamark.connectors.youtube_thumbnails import VIDEO_ID, YouTubeThumbnails
from mediamark.core.supabase_auth import SupabaseAuth
from mediamark.db.errors import StorageError
from mediamark.domain.playback import PlaybackError
from mediamark.ingestion.events import EventDecodeError, parse_event_json
from mediamark.ingestion.service import IntakeService
from mediamark.local_media.service import LocalMediaService


def create_app(
    policy: SecurityPolicy,
    *,
    clock: Callable[[], float] | None = None,
    storage_probe: Callable[[], bool] | None = None,
    intake: IntakeService | None = None,
    catalog: CatalogService | None = None,
    connection: VlcConnection | AutomaticVlc | None = None,
    local_media: LocalMediaService | None = None,
    youtube: YouTubePairing | None = None,
    youtube_thumbnails: YouTubeThumbnails | None = None,
    episode_covers: EpisodeCovers | None = None,
    account: SupabaseAuth | None = None,
) -> FastAPI:
    @asynccontextmanager
    async def lifespan(app: FastAPI):
        app.state.api_ready = True
        try:
            yield
        finally:
            app.state.api_ready = False

    app = FastAPI(
        title="MediaMark local API",
        lifespan=lifespan,
        docs_url=None,
        redoc_url=None,
        openapi_url=None,
        debug=False,
        redirect_slashes=False,
    )
    app.state.api_ready = False

    @app.exception_handler(PlaybackError)
    async def playback_error(request: Request, exc: PlaybackError):
        return error_response(
            exc.status,
            exc.code,
            "Playback request could not be accepted.",
            request.state.correlation_id,
        )

    @app.exception_handler(StorageError)
    @app.exception_handler(SQLAlchemyError)
    async def storage_error(request: Request, _exc: Exception):
        return error_response(
            503,
            "storage_unavailable",
            "Storage is unavailable. Retry shortly.",
            request.state.correlation_id,
        )

    @app.post("/api/v1/playback-events")
    @app.post(EPISODE_PATH)
    async def accept_event(request: Request):
        if intake is None:
            raise PlaybackError("not_ready", 503)
        if (
            request.headers.get("content-type", "").split(";", 1)[0].strip().lower()
            != "application/json"
        ):
            raise PlaybackError("unsupported_content_type", 415)
        if request.query_params:
            raise PlaybackError("invalid_query", 422)
        credential = request.state.credential
        if not credential.device_id or not credential.connector_instance_id:
            raise PlaybackError("scope_denied", 403)
        try:
            event = parse_event_json(await request.body())
        except (ValidationError, EventDecodeError):
            raise PlaybackError("invalid_event", 422) from None
        if request.url.path == EPISODE_PATH:
            if youtube is None:
                raise PlaybackError("not_ready", 503)
            result = await run_in_threadpool(
                youtube.accept_episode, event, credential,
                request.headers.get(EPISODE_TITLE_HEADER.decode("ascii")),
                request.headers.get(EPISODE_PAGE_HEADER.decode("ascii")),
            )
        elif youtube is not None and credential is not policy.credential:
            labels = [request.headers.get(header.decode("ascii")) for header in YOUTUBE_METADATA_HEADERS]
            result = await run_in_threadpool(youtube.accept, event, credential, *labels)
        else:
            result = await run_in_threadpool(
                intake.accept, event, credential.device_id, credential.connector_instance_id
            )
        return JSONResponse(result, status_code=200 if result["status"] == "duplicate" else 201)

    @app.get("/api/v1/sessions")
    @app.get("/api/v1/progress")
    async def media_page(
        request: Request,
        cursor: str | None = Query(default=None, max_length=100),
        limit: int = Query(default=50, ge=1, le=200),
        history: Literal["all", "youtube", "local", "anime"] | None = None,
    ):
        if intake is None:
            raise PlaybackError("not_ready", 503)
        if any(
            key not in {"cursor", "limit", "history"} or len(request.query_params.getlist(key)) != 1
            for key in request.query_params
        ):
            raise PlaybackError("invalid_query", 422)
        page = await run_in_threadpool(
            intake.page, request.url.path.rsplit("/", 1)[-1], cursor, limit, history=history
        )
        if episode_covers is not None:
            return await run_in_threadpool(episode_covers.mark_available, page)
        return page

    @app.post(EPISODE_COVERS_PATH, status_code=204)
    async def upload_episode_cover(request: Request):
        if youtube is None or episode_covers is None:
            raise PlaybackError("not_ready", 503)
        if request.query_params:
            raise PlaybackError("invalid_query", 422)
        if request.headers.get("content-type") != "image/jpeg":
            raise PlaybackError("unsupported_content_type", 415)
        await run_in_threadpool(
            youtube.accept_cover, request.state.credential,
            request.headers.get(EPISODE_KEY_HEADER.decode("ascii"), ""),
            await request.body(), episode_covers,
        )
        return Response(status_code=204)

    @app.get(EPISODE_COVERS_PATH + "/{identity}")
    def episode_cover(identity: str, request: Request):
        if request.query_params:
            raise PlaybackError("invalid_query", 422)
        image = episode_covers.get(identity) if episode_covers is not None else None
        if image is None:
            raise PlaybackError("cover_unavailable", 404)
        return Response(image, media_type="image/jpeg")

    @app.get("/api/v1/youtube/category-history")
    def youtube_category_history(
        request: Request,
        cursor: str | None = Query(default=None, pattern=r"^[A-Za-z0-9_-]{11}$"),
        limit: int = Query(default=200, ge=1, le=200),
    ):
        if intake is None:
            raise PlaybackError("not_ready", 503)
        if any(
            key not in {"cursor", "limit"} or len(request.query_params.getlist(key)) != 1
            for key in request.query_params
        ):
            raise PlaybackError("invalid_query", 422)
        with intake.uow() as work:
            return work.playback.youtube_category_history(cursor, limit)

    @app.get("/api/v1/youtube/thumbnails/{video_id}")
    def youtube_thumbnail(video_id: str, request: Request):
        if request.query_params or not VIDEO_ID.fullmatch(video_id):
            raise PlaybackError("invalid_request", 422)
        if intake is None or youtube_thumbnails is None:
            raise PlaybackError("thumbnail_unavailable", 404)
        with intake.uow() as work:
            observed = work.playback.has_observation("youtube", video_id)
        image = youtube_thumbnails.get(video_id) if observed else None
        if image is None:
            raise PlaybackError("thumbnail_unavailable", 404)
        return Response(image, media_type="image/jpeg")

    @app.exception_handler(HTTPException)
    async def http_error(request: Request, exc: HTTPException):
        codes = {404: "not_found", 405: "method_not_allowed"}
        return error_response(
            exc.status_code,
            codes.get(exc.status_code, "request_failed"),
            "The requested operation is unavailable.",
            request.state.correlation_id,
        )

    @app.exception_handler(RequestValidationError)
    async def invalid_input(request: Request, _exc: RequestValidationError):
        return error_response(
            422, "invalid_request", "Request validation failed.", request.state.correlation_id
        )

    @app.get("/health")
    async def health():
        return {"status": "ok"}

    @app.get("/api/v1/ready")
    async def ready(request: Request):
        if not app.state.api_ready:
            return error_response(
                503, "not_ready", "API startup is incomplete.", request.state.correlation_id
            )
        try:
            storage_ready = storage_probe is not None and await run_in_threadpool(storage_probe)
        except Exception:
            storage_ready = False
        if not storage_ready:
            return error_response(
                503,
                "storage_not_ready",
                "Local storage is unavailable.",
                request.state.correlation_id,
            )
        return {"status": "ready", "components": {"api": "ready", "storage": "ready"}}

    kwargs = {"clock": clock} if clock is not None else {}
    if catalog is not None:
        register_catalog(app, catalog)
    if local_media is not None:
        register_local_media(app, local_media, connection)
    if connection is not None:
        register_connections(app, connection)
        if intake is not None:
            register_resume(app, intake, connection)
    if youtube is not None:
        register_youtube_pairing(app, youtube, policy.port)
    if account is not None:
        register_account(app, account)
    app.add_middleware(
        SecurityMiddleware,
        policy=policy,
        browser_writer=(lambda: youtube.writer) if youtube is not None else None,
        episode_writer=(lambda: youtube.episode_writer) if youtube is not None else None,
        **kwargs,
    )
    return app
