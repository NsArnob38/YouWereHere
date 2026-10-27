"""Private bootstrap for the authenticated local API. No playback collection yet."""

from __future__ import annotations

import hmac
import json
import os
import sys
from collections.abc import Callable
from contextlib import AbstractContextManager
from typing import BinaryIO, Literal, Protocol, TextIO

from pydantic import BaseModel, ConfigDict, Field, ValidationError

from mediamark.core.service import LocalService

MAX_FRAME_BYTES = 4096


class ApiEndpoint(Protocol):
    port: int


class Bootstrap(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    protocol_version: int = Field(strict=True, ge=2, le=2)
    type: Literal["bootstrap"]
    token: str = Field(pattern=r"^[0-9a-f]{64}$", min_length=64, max_length=64, repr=False)
    nonce: str = Field(pattern=r"^[0-9a-f]{64}$", min_length=64, max_length=64)
    origin: Literal["http://127.0.0.1:1420", "http://tauri.localhost"]


class Shutdown(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    protocol_version: int = Field(strict=True, ge=2, le=2)
    type: Literal["shutdown"]
    nonce: str = Field(pattern=r"^[0-9a-f]{64}$", min_length=64, max_length=64)


def read_frame(stream: BinaryIO) -> bytes:
    frame = stream.readline(MAX_FRAME_BYTES + 1)
    if frame and (len(frame) > MAX_FRAME_BYTES or not frame.endswith(b"\n")):
        raise ValueError("invalid_frame")
    return frame


def serve(
    stdin: BinaryIO,
    stdout: TextIO,
    *,
    service_factory: Callable[[str, str], AbstractContextManager[ApiEndpoint]] = LocalService,
) -> int:
    """Emit readiness only after a valid private bootstrap; EOF relinquishes ownership."""
    try:
        bootstrap = Bootstrap.model_validate_json(read_frame(stdin))
        with service_factory(bootstrap.token, bootstrap.origin) as service:
            ready = {
                "protocol_version": 2,
                "type": "ready",
                "nonce": bootstrap.nonce,
                "process_id": os.getpid(),
                "frozen": bool(getattr(sys, "frozen", False)),
                "port": service.port,
            }
            stdout.write(json.dumps(ready, separators=(",", ":")) + "\n")
            stdout.flush()
            frame = read_frame(stdin)
            if not frame:
                return 0
            shutdown = Shutdown.model_validate_json(frame)
            return 0 if hmac.compare_digest(shutdown.nonce, bootstrap.nonce) else 2
    except (ValidationError, ValueError, OSError, RuntimeError):
        # Never echo validation details: they can contain the runtime token.
        return 2


def main() -> int:
    if len(sys.argv) != 1:
        return 2  # No CLI credential or arbitrary command surface.
    return serve(sys.stdin.buffer, sys.stdout)


if __name__ == "__main__":
    raise SystemExit(main())
