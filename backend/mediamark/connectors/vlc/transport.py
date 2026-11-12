"""Bounded read-only HTTP and provider parsing, isolated from the domain."""

import json
import logging
import math
import ntpath
import re
import time
import unicodedata
from collections.abc import Callable
from dataclasses import dataclass, field
from urllib.parse import unquote, urlencode, urlsplit

import httpx

from mediamark.connectors.local_files import file_key
from mediamark.connectors.vlc.listener import VlcError, verify_listener


class _PrivateHttpLog(logging.Filter):
    def filter(self, record):
        # Control URLs contain private media paths. Never emit HTTPX's URL arguments.
        record.msg, record.args, record.exc_info = "http_activity_details_omitted", (), None
        return True


logging.getLogger("httpx").addFilter(_PrivateHttpLog())


@dataclass(frozen=True)
class Observation:
    state: str
    key: str | None = field(default=None, repr=False)
    input_id: str | None = None
    position_ms: int | None = None
    duration_ms: int | None = None
    rate: float = 1.0
    process_id: int = 0
    display_label: str | None = field(default=None, repr=False)
    file_path: str | None = field(default=None, repr=False)


def display_label(uri: str) -> str | None:
    """Use only the filename as an observed label, never the containing path."""
    filename = ntpath.basename(unquote(urlsplit(uri).path, encoding="utf-8", errors="strict"))
    cleaned = "".join(char for char in filename if unicodedata.category(char) not in {"Cc", "Cf"})
    return cleaned.strip()[:256].strip() or None


def local_file_path(uri: object) -> str:
    if not isinstance(uri, str) or len(uri) > 32768:
        raise VlcError("local_file_required")
    try:
        parts = urlsplit(uri)
        if (
            parts.scheme != "file"
            or parts.netloc.lower() not in {"", "localhost"}
            or parts.query
            or parts.fragment
        ):
            raise ValueError()
        path = unquote(parts.path, encoding="utf-8", errors="strict")
        if not re.match(r"^/[A-Za-z]:/", path) or any(ord(char) < 32 for char in path):
            raise ValueError()
        return ntpath.normpath(path[1:])
    except (ValueError, UnicodeError):
        raise VlcError("local_file_required") from None


def asset_key(uri: object) -> str:
    return file_key(local_file_path(uri))


def _identifier(value: object) -> str | None:
    if type(value) is int and 0 <= value <= 2147483647:
        return str(value)
    if isinstance(value, str) and re.fullmatch(r"[0-9]{1,10}", value) and int(value) <= 2147483647:
        return str(int(value))
    return None


def _milliseconds(value: object, positive=False) -> int | None:
    if value is None:
        return None
    if type(value) not in {int, float}:
        raise VlcError("unsupported_response")
    if positive and value in (0, -1):
        return None
    if (
        type(value) not in {int, float}
        or not 0 <= value <= 9007199254740
        or not math.isfinite(value)
    ):
        raise VlcError("unsupported_response")
    return int(value * 1000)


def parse_observation(status: dict, playlist: dict, pid: int) -> Observation:
    if (
        status.get("version") != "3.0.23 Vetinari"
        or type(status.get("apiversion")) is not int
        or status["apiversion"] != 3
    ):
        raise VlcError("unsupported_version")
    state = status.get("state")
    if not isinstance(state, str) or state not in {"playing", "paused", "stopped"}:
        raise VlcError("unsupported_response")
    # VLC resets time to zero after losing its input. Do not overwrite saved progress.
    if state == "stopped":
        return Observation(state, process_id=pid)
    rate = status.get("rate")
    if type(rate) not in {int, float} or not 0 < rate <= 16 or not math.isfinite(rate):
        raise VlcError("unsupported_response")
    identity = _identifier(status.get("currentplid"))
    if identity is None:
        raise VlcError("current_item_unavailable")
    matches = []
    stack = [(playlist, 0)]
    count = 0
    while stack:
        node, depth = stack.pop()
        count += 1
        if depth > 20 or count > 10000 or not isinstance(node, dict):
            raise VlcError("unsupported_response")
        children = node.get("children", [])
        if not isinstance(children, list):
            raise VlcError("unsupported_response")
        if _identifier(node.get("id")) == identity and "uri" in node:
            matches.append(node)
        stack.extend((child, depth + 1) for child in children)
    if len(matches) != 1:
        raise VlcError("current_item_unavailable")
    return Observation(
        state,
        asset_key(matches[0]["uri"]),
        identity,
        _milliseconds(status.get("time")),
        _milliseconds(status.get("length"), positive=True),
        float(rate),
        pid,
        display_label(matches[0]["uri"]),
        local_file_path(matches[0]["uri"]),
    )


def _object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise VlcError("unsupported_response")
        result[key] = value
    return result


def _constant(_value):
    raise VlcError("unsupported_response")


class VlcTransport:
    def __init__(
        self,
        port: int,
        password: str,
        *,
        guard: Callable[[int], int] = verify_listener,
        transport: httpx.BaseTransport | None = None,
        monotonic: Callable[[], float] = time.monotonic,
    ):
        if type(port) is not int or not 1 <= port <= 65535 or not password:
            raise VlcError("invalid_configuration")
        self.port, self.guard, self.clock = port, guard, monotonic
        self.client = httpx.Client(
            base_url=f"http://127.0.0.1:{port}",
            auth=httpx.BasicAuth("", password),
            timeout=httpx.Timeout(0.75),
            follow_redirects=False,
            trust_env=False,
            transport=transport,
            headers={"Accept-Encoding": "identity"},
        )

    def _read(self, path: str, deadline: float) -> dict:
        try:
            if self.clock() >= deadline:
                raise VlcError("vlc_unavailable")
            with self.client.stream("GET", path) as response:
                if response.status_code in {401, 403}:
                    raise VlcError("authentication_failed")
                if response.status_code != 200:
                    raise VlcError("vlc_unavailable")
                if (
                    response.headers.get("content-encoding", "identity").strip().lower()
                    != "identity"
                ):
                    raise VlcError("unsupported_response")
                content = bytearray()
                for chunk in response.iter_bytes():
                    if self.clock() >= deadline:
                        raise VlcError("vlc_unavailable")
                    if len(content) + len(chunk) > 256 * 1024:
                        raise VlcError("response_too_large")
                    content.extend(chunk)
                data = json.loads(content, object_pairs_hook=_object, parse_constant=_constant)
                if not isinstance(data, dict):
                    raise VlcError("unsupported_response")
                return data
        except VlcError:
            raise
        except httpx.HTTPError:
            raise VlcError("vlc_unavailable") from None
        except (ValueError, UnicodeError, RecursionError):
            raise VlcError("unsupported_response") from None

    def read(self) -> Observation:
        deadline = self.clock() + 2.0
        pid = self.guard(self.port)  # Before any credential-bearing HTTP request.
        before = self._read("/requests/status.json", deadline)
        if before.get("state") == "stopped":
            return parse_observation(before, {}, pid)
        playlist = self._read("/requests/playlist.json", deadline)
        after = self._read("/requests/status.json", deadline)
        if (before.get("currentplid"), before.get("state")) != (
            after.get("currentplid"),
            after.get("state"),
        ):
            raise VlcError("observation_changed")
        return parse_observation(after, playlist, pid)

    def close(self):
        self.client.close()

    def command(self, command: str, pid: int, **parameters):
        if command not in {"in_play", "pl_forcepause", "seek", "pl_forceresume"}:
            raise VlcError("unsupported_command")
        if self.guard(self.port) != pid:
            raise VlcError("player_changed")
        result = self._read(
            "/requests/status.json?" + urlencode({"command": command, **parameters}),
            self.clock() + 2.0,
        )
        if result.get("error"):
            raise VlcError("player_command_failed")
