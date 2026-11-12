"""Versioned service-health routes with explicit, sanitized error responses."""

from collections.abc import Callable
from contextlib import asynccontextmanager

from fastapi import FastAPI, Query, Request
from fastapi.exceptions import RequestValidationError
from pydantic import ValidationError
from sqlalchemy.exc import SQLAlchemyError
from starlette.concurrency import run_in_threadpool
from starlette.exceptions import HTTPException
from starlette.responses import JSONResponse

from mediamark.api.catalog import register_catalog
from mediamark.api.connections import register_connections
from mediamark.api.local_media import register_local_media
from mediamark.api.resume import register_resume
from mediamark.api.security import SecurityMiddleware, SecurityPolicy, error_response
from mediamark.catalog.service import CatalogService
from mediamark.connectors.vlc.automatic import AutomaticVlc
from mediamark.connectors.vlc.worker import VlcConnection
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
        credential = policy.credential
        if not credential.device_id or not credential.connector_instance_id:
            raise PlaybackError("scope_denied", 403)
        try:
            event = parse_event_json(await request.body())
        except (ValidationError, EventDecodeError):
            raise PlaybackError("invalid_event", 422) from None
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
    ):
        if intake is None:
            raise PlaybackError("not_ready", 503)
        if any(
            key not in {"cursor", "limit"} or len(request.query_params.getlist(key)) != 1
            for key in request.query_params
        ):
            raise PlaybackError("invalid_query", 422)
        return await run_in_threadpool(
            intake.page, request.url.path.rsplit("/", 1)[-1], cursor, limit
        )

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
    app.add_middleware(SecurityMiddleware, policy=policy, **kwargs)
    return app
