"""Explicit developer-only read probe; no playback controls, collection or secret storage."""

import argparse
import getpass
import json
import math
import os
import re
import subprocess
import sys
import warnings

import httpx

MAX_RESPONSE_BYTES = 256 * 1024


class ProbeError(ValueError):
    pass


def validate_listeners(entries: list[dict]) -> None:
    if not entries or any(
        row.get("LocalAddress") not in {"127.0.0.1", "::1"} or row.get("ProcessName") != "vlc"
        for row in entries
    ):
        raise ProbeError("vlc_loopback_listener_required")
    if len({row.get("OwningProcess") for row in entries}) != 1:
        raise ProbeError("multiple_vlc_endpoints")


def verify_windows_listener(port: int) -> None:
    if os.name != "nt" or not 1 <= port <= 65535:
        raise ProbeError("windows_local_probe_required")
    # Port is a validated integer, never a shell fragment or user media path.
    code = (
        f"@(Get-NetTCPConnection -LocalPort {port} -State Listen -ErrorAction SilentlyContinue | "
        "ForEach-Object { [pscustomobject]@{ LocalAddress=$_.LocalAddress; OwningProcess=$_.OwningProcess; "
        "ProcessName=(Get-Process -Id $_.OwningProcess -ErrorAction Stop).ProcessName } }) | ConvertTo-Json -Compress"
    )
    try:
        process = subprocess.run(
            ["powershell.exe", "-NoProfile", "-NonInteractive", "-Command", code],
            capture_output=True,
            text=True,
            timeout=8,
            check=True,
            creationflags=subprocess.CREATE_NO_WINDOW,
        )
        entries = json.loads(process.stdout) if process.stdout.strip() else []
        validate_listeners([entries] if isinstance(entries, dict) else entries)
    except (subprocess.SubprocessError, OSError, json.JSONDecodeError, TypeError):
        raise ProbeError("listener_check_failed") from None


def _read(client: httpx.Client, endpoint: str) -> dict:
    try:
        with client.stream("GET", endpoint) as response:
            if response.status_code in {401, 403}:
                raise ProbeError("vlc_authentication_failed")
            if response.status_code != 200:
                raise ProbeError("vlc_response_unavailable")
            chunks = bytearray()
            for chunk in response.iter_bytes():
                if len(chunks) + len(chunk) > MAX_RESPONSE_BYTES:
                    raise ProbeError("vlc_response_too_large")
                chunks.extend(chunk)
            result = json.loads(chunks)
            if not isinstance(result, dict):
                raise ProbeError("vlc_response_invalid")
            return result
    except ProbeError:
        raise
    except (httpx.HTTPError, UnicodeError, ValueError, RecursionError):
        raise ProbeError("vlc_response_invalid_or_unreachable") from None


def probe(port: int, password: str, *, transport: httpx.BaseTransport | None = None) -> dict:
    if not 1 <= port <= 65535 or not password:
        raise ProbeError("probe_configuration_invalid")
    # Only CLI main may call this after verifying the OS listener. Tests inject transport.
    with httpx.Client(
        base_url=f"http://127.0.0.1:{port}",
        auth=httpx.BasicAuth("", password),
        timeout=httpx.Timeout(2),
        follow_redirects=False,
        trust_env=False,
        transport=transport,
    ) as client:
        status = _read(client, "/requests/status.json")
        playlist = _read(client, "/requests/playlist.json")
    version = status.get("version")
    if not isinstance(version, str) or not re.fullmatch(
        r"3\.[0-9]{1,2}\.[0-9]{1,3}(?: Vetinari)?", version
    ):
        raise ProbeError("vlc_version_unrecognized")
    state = status.get("state")
    if not isinstance(state, str) or state not in {"playing", "paused", "stopped"}:
        raise ProbeError("vlc_state_unrecognized")

    def finite_number(value):
        return (
            type(value) in {int, float} and abs(value) <= 9007199254740991 and math.isfinite(value)
        )

    current = status.get("currentplid")
    # Scan bounded tree depth/node count; never return filenames, URIs or titles.
    stack = [(playlist, 0)]
    visited = 0
    uri_available = local_file = False
    while stack:
        node, depth = stack.pop()
        visited += 1
        if depth > 20 or visited > 10000:
            raise ProbeError("vlc_playlist_limit")
        if not isinstance(node, dict):
            raise ProbeError("vlc_response_invalid")
        if current is not None and str(node.get("id")) == str(current):
            uri = node.get("uri")
            uri_available = isinstance(uri, str) and bool(uri)
            local_file = uri_available and uri.startswith("file://")
        children = node.get("children", [])
        if not isinstance(children, list):
            raise ProbeError("vlc_response_invalid")
        stack.extend((child, depth + 1) for child in children)
    return {
        "vlc_version": version,
        "target_version_matches": version.startswith("3.0.23"),
        "api_version": status.get("apiversion") if type(status.get("apiversion")) is int else None,
        "state": state,
        "position_available": finite_number(status.get("time")) and status["time"] >= 0,
        "duration_available": finite_number(status.get("length")) and status["length"] > 0,
        "current_uri_available": uri_available,
        "current_is_local_file": local_file,
    }


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Read-only local VLC diagnostic. Password stays in this process."
    )
    parser.add_argument("--port", type=int, default=8080)
    args = parser.parse_args()
    try:
        if not sys.stdin.isatty():
            raise ProbeError("interactive_terminal_required")
        verify_windows_listener(args.port)
        with warnings.catch_warnings():
            warnings.simplefilter("error", getpass.GetPassWarning)
            password = getpass.getpass("VLC HTTP password (hidden; not saved): ")
        print(json.dumps(probe(args.port, password)))
        return 0
    except (ProbeError, EOFError, KeyboardInterrupt, getpass.GetPassWarning):
        # Never print request/response/exception contents or an authentication header.
        print(
            json.dumps(
                {
                    "status": "probe_failed",
                    "message": "Check VLC's loopback HTTP listener, port and password, then retry.",
                }
            )
        )
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
