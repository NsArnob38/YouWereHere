import io
import json
from contextlib import contextmanager
from pathlib import Path
from types import SimpleNamespace

import pytest

from mediamark.sidecar import serve as serve_sidecar


@contextmanager
def stub_service(_token, _origin, _directory):
    yield SimpleNamespace(port=43123)


def serve(stdin, stdout):
    return serve_sidecar(stdin, stdout, service_factory=stub_service)


def bootstrap(**changes):
    return {
        "protocol_version": 3,
        "type": "bootstrap",
        "token": "a" * 64,
        "nonce": "b" * 64,
        "origin": "http://tauri.localhost",
        "data_dir": str(Path.cwd() / "runtime/test-data"),
    } | changes


def frame(value):
    return json.dumps(value).encode() + b"\n"


def test_readiness_excludes_token_and_shutdown_matches_nonce():
    output = io.StringIO()
    data = frame(bootstrap()) + frame(
        {
            "protocol_version": 3,
            "type": "shutdown",
            "nonce": "b" * 64,
        }
    )
    assert serve(io.BytesIO(data), output) == 0
    ready = json.loads(output.getvalue())
    assert ready["type"] == "ready"
    assert ready["nonce"] == "b" * 64
    assert ready["process_id"] > 0
    assert "a" * 64 not in output.getvalue()
    assert "token" not in ready


@pytest.mark.parametrize(
    "data",
    [
        b"",
        b"{}\n",
        b"not json\n",
        b"x" * 4097 + b"\n",
        frame(bootstrap(protocol_version=1)),
        frame(bootstrap(protocol_version=True)),
        frame(bootstrap(protocol_version=3.0)),
        frame(bootstrap(token="short")),
        frame(bootstrap(extra="unexpected")),
        frame(bootstrap(origin="null")),
        frame(bootstrap())[:-1],
    ],
)
def test_invalid_bootstrap_emits_no_readiness_or_secret(data):
    output = io.StringIO()
    assert serve(io.BytesIO(data), output) == 2
    assert output.getvalue() == ""


def test_owner_pipe_eof_stops_cleanly():
    assert serve(io.BytesIO(frame(bootstrap())), io.StringIO()) == 0


def test_wrong_shutdown_nonce_is_rejected_without_echo():
    output = io.StringIO()
    data = frame(bootstrap()) + frame(
        {
            "protocol_version": 3,
            "type": "shutdown",
            "nonce": "c" * 64,
        }
    )
    assert serve(io.BytesIO(data), output) == 2
    assert "c" * 64 not in output.getvalue()


def test_failed_http_startup_never_announces_readiness():
    def fail(*_args):
        raise RuntimeError("private-startup-detail")

    output = io.StringIO()
    assert serve_sidecar(io.BytesIO(frame(bootstrap())), output, service_factory=fail) == 2
    assert output.getvalue() == ""
