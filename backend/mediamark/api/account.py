from typing import Literal

from fastapi import FastAPI, Request
from pydantic import BaseModel, ConfigDict, Field
from starlette.concurrency import run_in_threadpool

from mediamark.core.supabase_auth import SupabaseAuth
from mediamark.domain.playback import PlaybackError


class AccountLogin(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid")
    email: str = Field(min_length=3, max_length=254, pattern=r"^[^\s@]+@[^\s@]+$", repr=False)
    password: str = Field(min_length=1, max_length=256, repr=False)


def register_account(app: FastAPI, account: SupabaseAuth) -> None:
    base = "/api/v1/account"

    def no_query(request: Request) -> None:
        if request.query_params:
            raise PlaybackError("invalid_query", 422)

    @app.get(base)
    def status(request: Request):
        no_query(request)
        return account.status()

    @app.get(base + "/google-status")
    def google_status(request: Request):
        no_query(request)
        return account.google_status()

    @app.post(base + "/{action}")
    async def change(
        action: Literal["sign-in", "sign-up", "refresh", "sign-out", "google-start", "google-cancel"], request: Request
    ):
        no_query(request)
        if action in ("sign-in", "sign-up"):
            if (
                request.headers.get("content-type", "").split(";", 1)[0].strip().lower()
                != "application/json"
            ):
                raise PlaybackError("unsupported_content_type", 415)
            try:
                body = AccountLogin.model_validate_json(await request.body())
            except ValueError:
                raise PlaybackError("invalid_request", 422) from None
            return await run_in_threadpool(
                account.authenticate, body.email, body.password, signup=action == "sign-up"
            )
        if await request.body():
            raise PlaybackError("invalid_request", 422)
        operations = {"refresh": account.refresh, "sign-out": account.sign_out,
                      "google-start": account.start_google, "google-cancel": account.cancel_google}
        return await run_in_threadpool(operations[action])
