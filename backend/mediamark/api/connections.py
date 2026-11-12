from typing import Annotated

from fastapi import FastAPI, Request
from pydantic import BaseModel, ConfigDict, Field, SecretStr
from starlette.concurrency import run_in_threadpool
from starlette.responses import JSONResponse

from mediamark.connectors.vlc.automatic import AutomaticVlc
from mediamark.connectors.vlc.worker import VlcConnection
from mediamark.domain.playback import PlaybackError


class VlcConfiguration(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid", hide_input_in_errors=True)
    port: Annotated[int, Field(ge=1, le=65535)] = 8080
    password: Annotated[SecretStr, Field(min_length=1, max_length=256, repr=False)]


def register_connections(app: FastAPI, connection: VlcConnection | AutomaticVlc):
    @app.get("/api/v1/connectors")
    async def status(request: Request):
        if request.query_params:
            raise PlaybackError("invalid_query", 422)
        return {"vlc": connection.status()}

    @app.post("/api/v1/connectors/vlc/enable")
    async def enable(request: Request, body: VlcConfiguration):
        if request.query_params:
            raise PlaybackError("invalid_query", 422)
        await run_in_threadpool(connection.enable, body.port, body.password.get_secret_value())
        return JSONResponse({"status": "connecting"}, status_code=202)

    @app.post("/api/v1/connectors/vlc/disable")
    async def disable(request: Request):
        if request.query_params or await request.body():
            raise PlaybackError("invalid_request", 422)
        await run_in_threadpool(connection.disable)
        return {"status": "disabled"}

    if isinstance(connection, AutomaticVlc):

        @app.post("/api/v1/connectors/vlc/automatic/setup")
        async def setup(request: Request, body: VlcConfiguration):
            if request.query_params:
                raise PlaybackError("invalid_query", 422)
            await run_in_threadpool(connection.setup, body.port, body.password.get_secret_value())
            return JSONResponse({"status": "connecting"}, status_code=202)

        @app.post("/api/v1/connectors/vlc/automatic/start")
        async def start(request: Request):
            if request.query_params or await request.body():
                raise PlaybackError("invalid_request", 422)
            await run_in_threadpool(connection.start_automatic)
            return JSONResponse({"status": "connecting"}, status_code=202)

        @app.post("/api/v1/connectors/vlc/automatic/forget")
        async def forget(request: Request):
            if request.query_params or await request.body():
                raise PlaybackError("invalid_request", 422)
            await run_in_threadpool(connection.forget)
            return {"status": "disabled"}
