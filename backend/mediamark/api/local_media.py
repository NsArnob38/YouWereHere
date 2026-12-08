import asyncio
import threading
from typing import Annotated, Literal
from uuid import UUID

from fastapi import FastAPI, Query, Request
from starlette.concurrency import run_in_threadpool
from starlette.responses import Response

from mediamark.domain.playback import PlaybackError
from mediamark.ingestion.ports import ResumeTarget
from mediamark.local_media.contracts import ImportFiles, ObservationBody
from mediamark.local_media.service import LocalMediaService


async def requested_fragment(request, operation, *args):
    """Set a thread-visible stop signal when HLS abandons a segment fetch."""
    cancelled = threading.Event()

    async def watch():
        while not cancelled.is_set():
            if await request.is_disconnected():
                cancelled.set()
                return
            await asyncio.sleep(0.05)

    content, failure = None, None
    async with asyncio.TaskGroup() as group:
        watcher = group.create_task(watch())
        try:
            content = await run_in_threadpool(operation, *args, cancelled)
        except Exception as error:
            failure = error
        finally:
            cancelled.set()
            watcher.cancel()
    # Keep the existing stable API errors, outside TaskGroup's ExceptionGroup.
    if failure is not None:
        raise failure
    return content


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

    @app.post("/api/v1/local-playback/from-history/{session}")
    async def from_history(session: str, request: Request):
        await empty(request)
        return await run_in_threadpool(service.from_history, identity(session))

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

    @app.get("/api/v1/local-media/{asset}/original")
    async def original(asset: str, request: Request):
        if request.query_params:
            raise PlaybackError("invalid_query", 422)
        item = await run_in_threadpool(service.file, identity(asset))
        return {"file_path": item["file_path"]}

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

    @app.post("/api/v1/local-media/{asset}/stream")
    async def stream(asset: str, request: Request):
        await empty(request)
        return await run_in_threadpool(service.stream, identity(asset))

    @app.get("/api/v1/local-media/{asset}/stream/{stream_id}/index.m3u8")
    async def manifest(asset: str, stream_id: str, request: Request):
        if request.query_params:
            raise PlaybackError("invalid_query", 422)
        content = await run_in_threadpool(service.stream_data, identity(asset), identity(stream_id))
        return Response(content, media_type="application/vnd.apple.mpegurl")

    @app.get("/api/v1/local-media/{asset}/stream/{stream_id}/segment/{number}.ts")
    async def fragment(asset: str, stream_id: str, number: int, request: Request):
        if request.query_params:
            raise PlaybackError("invalid_query", 422)
        content = await requested_fragment(
            request, service.stream_data, identity(asset), identity(stream_id), number
        )
        return Response(content, media_type="video/mp2t")

    @app.post("/api/v1/local-media/{asset}/stream/{stream_id}/close")
    async def close_stream(asset: str, stream_id: str, request: Request):
        await empty(request)
        return await run_in_threadpool(service.close_stream, identity(asset), identity(stream_id))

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
