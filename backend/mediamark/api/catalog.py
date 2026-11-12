"""Authenticated offline catalog routes; no provider lookup or path handling."""

from typing import Literal

from fastapi import FastAPI, Query, Request
from pydantic import ValidationError
from starlette.concurrency import run_in_threadpool
from starlette.responses import JSONResponse

from mediamark.catalog.contracts import MatchCommand, MediaCommand, PlayableCommand
from mediamark.catalog.service import CatalogService
from mediamark.domain.playback import PlaybackError


def register_catalog(app: FastAPI, catalog: CatalogService):
    @app.get("/api/v1/catalog/{kind}")
    async def catalog_page(
        request: Request,
        kind: Literal["media-items", "playable-items", "source-assets"],
        q: str = Query(default="", max_length=200),
        cursor: str | None = Query(default=None, max_length=36),
        limit: int = Query(default=50, ge=1, le=200),
    ):
        if any(
            key not in {"q", "cursor", "limit"} or len(request.query_params.getlist(key)) != 1
            for key in request.query_params
        ):
            raise PlaybackError("invalid_query", 422)
        return await run_in_threadpool(catalog.page, kind, q, cursor, limit)

    @app.post("/api/v1/{kind}")
    @app.put("/api/v1/{kind}/{identity}")
    async def put_item(
        request: Request,
        kind: Literal["media-items", "playable-items"],
        identity: str | None = None,
    ):
        if request.query_params:
            raise PlaybackError("invalid_query", 422)
        if (
            request.headers.get("content-type", "").split(";", 1)[0].strip().lower()
            != "application/json"
        ):
            raise PlaybackError("unsupported_content_type", 415)
        try:
            model = MediaCommand if kind == "media-items" else PlayableCommand
            values = model.model_validate_json(await request.body()).model_dump()
        except ValidationError:
            raise PlaybackError("invalid_catalog_item", 422) from None
        result = await run_in_threadpool(catalog.put, kind, values, identity)
        return JSONResponse(result, status_code=200 if identity else 201)

    @app.put("/api/v1/source-assets/{identity}/match")
    async def confirm_match(request: Request, identity: str, body: MatchCommand):
        if request.query_params:
            raise PlaybackError("invalid_query", 422)
        return await run_in_threadpool(
            catalog.match, identity, body.playable_id, body.expected_revision
        )
