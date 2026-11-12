from typing import Annotated, Literal
from uuid import UUID

from fastapi import FastAPI, Query, Request
from starlette.concurrency import run_in_threadpool

from mediamark.domain.playback import PlaybackError
from mediamark.ingestion.ports import ResumeTarget
from mediamark.local_media.contracts import ImportFiles, ObservationBody
from mediamark.local_media.service import LocalMediaService


def identity(value: str) -> str:
    try:
        if str(UUID(value)) != value:
            raise ValueError()
    except ValueError:
        raise PlaybackError("invalid_identity", 422) from None
    return value


def register_local_media(app: FastAPI, service: LocalMediaService, connection=None):
    async def empty(request):
        if request.query_params or await request.body():
            raise PlaybackError("invalid_request", 422)

    @app.get("/api/v1/local-media")
    async def listing(
        request: Request, cursor: str | None = None, limit: Annotated[int, Query(ge=1, le=200)] = 50
    ):
        if set(request.query_params) - {"cursor", "limit"}:
            raise PlaybackError("invalid_query", 422)
        return await run_in_threadpool(
            service.list_files, identity(cursor) if cursor else None, limit
        )

    @app.post("/api/v1/local-media/import")
    async def importing(request: Request, body: ImportFiles):
        if request.query_params:
            raise PlaybackError("invalid_query", 422)
        return await run_in_threadpool(service.import_files, body)

    @app.get("/api/v1/local-library")
    async def groups(
        request: Request,
        search: Annotated[str, Query(max_length=200)] = "",
        kind: Literal["series", "movie"] | None = None,
        cursor: str | None = None,
        limit: Annotated[int, Query(ge=1, le=100)] = 40,
    ):
        if set(request.query_params) - {"search", "kind", "cursor", "limit"}:
            raise PlaybackError("invalid_query", 422)
        return await run_in_threadpool(
            service.groups, search, kind, identity(cursor) if cursor else None, limit
        )

    @app.get("/api/v1/local-library/{group}")
    async def group_items(
        group: str,
        request: Request,
        season: Annotated[int, Query(ge=0, le=9999)] | None = None,
        cursor: str | None = None,
        limit: Annotated[int, Query(ge=1, le=200)] = 100,
    ):
        if set(request.query_params) - {"season", "cursor", "limit"}:
            raise PlaybackError("invalid_query", 422)
        return await run_in_threadpool(
            service.group_items,
            identity(group),
            season,
            identity(cursor) if cursor else None,
            limit,
        )

    @app.get("/api/v1/local-media/{asset}/neighbors")
    async def neighbors(asset: str, request: Request):
        if request.query_params:
            raise PlaybackError("invalid_query", 422)
        return await run_in_threadpool(service.neighbors, identity(asset))

    @app.get("/api/v1/local-media/{asset}/file")
    async def file(asset: str, request: Request):
        if request.query_params:
            raise PlaybackError("invalid_query", 422)
        value = await run_in_threadpool(service.playback_file, identity(asset))
        return {"file_path": value}

    @app.post("/api/v1/local-media/{asset}/prepare")
    async def prepare(asset: str, request: Request):
        await empty(request)
        return await run_in_threadpool(service.prepare, identity(asset))

    @app.get("/api/v1/local-media/{asset}/preparation")
    async def preparation(asset: str, request: Request):
        if request.query_params:
            raise PlaybackError("invalid_query", 422)
        return await run_in_threadpool(service.preparation, identity(asset))

    @app.post("/api/v1/local-media/{asset}/play")
    async def play(asset: str, request: Request):
        await empty(request)
        return await run_in_threadpool(service.start, identity(asset))

    @app.post("/api/v1/local-media/{asset}/vlc")
    async def vlc(asset: str, request: Request):
        await empty(request)
        if connection is None:
            raise PlaybackError("vlc_connection_required", 409)

        def execute():
            service.close()
            item = service.file(identity(asset))
            return connection.resume(
                ResumeTarget(
                    item["device_id"],
                    "vlc",
                    item["source_key"],
                    item["file_path"],
                    item["position_ms"],
                )
            )

        return await run_in_threadpool(execute)

    @app.post("/api/v1/local-playback/{session}/observations")
    async def observe(session: str, request: Request, body: ObservationBody):
        if request.query_params:
            raise PlaybackError("invalid_query", 422)
        return await run_in_threadpool(service.observe, identity(session), body)

    @app.post("/api/v1/local-playback/{session}/close")
    async def close(session: str, request: Request):
        await empty(request)
        return await run_in_threadpool(service.close, identity(session))
