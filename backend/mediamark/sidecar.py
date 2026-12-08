"""Private bootstrap for the authenticated local API. No playback collection yet."""

from __future__ import annotations

import hmac
import json
import os
import re
import sys
from collections.abc import Callable
from contextlib import AbstractContextManager
from pathlib import Path
from typing import BinaryIO, Literal, Protocol, TextIO

from pydantic import BaseModel, ConfigDict, Field, ValidationError

from mediamark.connectors.vlc.credentials import WindowsSecrets
from mediamark.core.browser_bridge import extension_origin, native_message
from mediamark.core.service import LocalService
from mediamark.db.errors import StorageError

MAX_FRAME_BYTES = 4096


class ApiEndpoint(Protocol):
    port: int


class Bootstrap(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    protocol_version: int = Field(strict=True, ge=3, le=3)
    type: Literal["bootstrap"]
    token: str = Field(pattern=r"^[0-9a-f]{64}$", min_length=64, max_length=64, repr=False)
    nonce: str = Field(pattern=r"^[0-9a-f]{64}$", min_length=64, max_length=64)
    origin: Literal["http://127.0.0.1:1420", "http://tauri.localhost"]
    data_dir: str = Field(min_length=1, max_length=1024, repr=False)


class Shutdown(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    protocol_version: int = Field(strict=True, ge=3, le=3)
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
    service_factory: Callable[[str, str, Path], AbstractContextManager[ApiEndpoint]] = LocalService,
) -> int:
    """Emit readiness only after a valid private bootstrap; EOF relinquishes ownership."""
    try:
        bootstrap = Bootstrap.model_validate_json(read_frame(stdin))
        with service_factory(
            bootstrap.token, bootstrap.origin, Path(bootstrap.data_dir)
        ) as service:
            ready = {
                "protocol_version": 3,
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
    except StorageError as error:
        # The code is generated internally. Never serialize paths, SQL, or exception details.
        stdout.write(
            json.dumps(
                {
                    "protocol_version": 3,
                    "type": "failed",
                    "nonce": bootstrap.nonce,
                    "process_id": os.getpid(),
                    "frozen": bool(getattr(sys, "frozen", False)),
                    "error_code": "storage_in_use"
                    if str(error) == "storage_in_use"
                    else "storage_unavailable",
                }
            )
            + "\n"
        )
        stdout.flush()
        return 2
    except (ValidationError, ValueError, OSError, RuntimeError):
        # Never echo validation details: they can contain the runtime token.
        return 2


def main() -> int:
    if len(sys.argv) != 1:
        extension_id = extension_origin(sys.argv[1]) if sys.platform == "win32" else None
        if extension_id and (
            len(sys.argv) == 2
            or (len(sys.argv) == 3 and re.fullmatch(r"--parent-window=[0-9]+", sys.argv[2]))
        ):
            import msvcrt

            msvcrt.setmode(sys.stdin.fileno(), os.O_BINARY)
            msvcrt.setmode(sys.stdout.fileno(), os.O_BINARY)
            return native_message(
                extension_id, sys.stdin.buffer, sys.stdout.buffer, WindowsSecrets()
            )
        return 2
    return serve(sys.stdin.buffer, sys.stdout)


if __name__ == "__main__":
    raise SystemExit(main())
