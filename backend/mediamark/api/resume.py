"""Scoped user action; only saved session identity crosses the HTTP boundary."""

from typing import Protocol
from uuid import UUID

from fastapi import FastAPI, Request
from starlette.concurrency import run_in_threadpool

from mediamark.domain.playback import PlaybackError
from mediamark.ingestion.ports import ResumeTarget
from mediamark.ingestion.service import IntakeService


class ResumePort(Protocol):
    def resume(self, target: ResumeTarget) -> dict: ...


def register_resume(app: FastAPI, intake: IntakeService, connection: ResumePort):
    def execute(session: str):
        with intake.uow() as work:
            target = work.playback.resume_target(session)
        # No repository/connection survives the read Unit of Work.
        return connection.resume(target)

    @app.post("/api/v1/sessions/{session}/resume")
    async def resume(session: str, request: Request):
        if request.query_params or await request.body():
            raise PlaybackError("invalid_request", 422)
        try:
            if str(UUID(session)) != session:
                raise ValueError()
        except ValueError:
            raise PlaybackError("invalid_session", 422) from None
        return await run_in_threadpool(execute, session)
