"""Versioned service-health routes with explicit, sanitized error responses."""

from collections.abc import Callable
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from starlette.exceptions import HTTPException

from mediamark.api.security import SecurityMiddleware, SecurityPolicy, error_response


def create_app(policy: SecurityPolicy, *, clock: Callable[[], float] | None = None) -> FastAPI:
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
        return {"status": "ready", "components": {"api": "ready", "storage": "not_configured"}}

    kwargs = {"clock": clock} if clock is not None else {}
    app.add_middleware(SecurityMiddleware, policy=policy, **kwargs)
    return app
