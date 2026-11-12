import json
import warnings
from types import SimpleNamespace

import httpx
import pytest

from mediamark.connectors import vlc_probe
from mediamark.connectors.vlc_probe import ProbeError, probe, validate_listeners


@pytest.mark.parametrize(
    "entries",
    [
        [],
        [{"LocalAddress": "0.0.0.0", "ProcessName": "vlc", "OwningProcess": 1}],
        [{"LocalAddress": "::", "ProcessName": "vlc", "OwningProcess": 1}],
        [{"LocalAddress": "127.0.0.1", "ProcessName": "other", "OwningProcess": 1}],
        [
            {"LocalAddress": "127.0.0.1", "ProcessName": "vlc", "OwningProcess": 1},
            {"LocalAddress": "::1", "ProcessName": "vlc", "OwningProcess": 2},
        ],
    ],
)
def test_refuse_unsafe_or_ambiguous_listeners(entries):
    with pytest.raises(ProbeError):
        validate_listeners(entries)


def test_probe_only_reads_bounded_local_endpoints_and_redacts_media():
    validate_listeners([{"LocalAddress": "127.0.0.1", "ProcessName": "vlc", "OwningProcess": 1}])
    paths = []

    def respond(request):
        assert request.url.host == "127.0.0.1" and request.method == "GET" and not request.url.query
        assert "authorization" in request.headers
        paths.append(request.url.path)
        return httpx.Response(
            200,
            json={
                "version": "3.0.23 Vetinari",
                "apiversion": 3,
                "state": "playing",
                "time": 2,
                "length": 10,
                "currentplid": 4,
                "private_title": "private-title",
            }
            if request.url.path.endswith("status.json")
            else {
                "children": [
                    {"id": 4, "uri": "file:///synthetic-private.mkv", "name": "private-title"}
                ]
            },
        )

    result = probe(8080, "synthetic-password", transport=httpx.MockTransport(respond))
    assert paths == ["/requests/status.json", "/requests/playlist.json"]
    assert result["current_is_local_file"] and result["target_version_matches"]
    assert "private" not in json.dumps(result) and "password" not in json.dumps(result)


@pytest.mark.parametrize(
    "status,content",
    [
        (401, b"private"),
        (302, b"private"),
        (200, b"bad-json"),
        (200, b"[]"),
        (200, b"x" * (256 * 1024 + 1)),
    ],
    ids=["unauthorized", "redirect", "malformed", "not-object", "oversized"],
)
def test_response_failures_are_sanitized(status, content):
    with pytest.raises(ProbeError) as error:
        probe(
            8080,
            "synthetic-password",
            transport=httpx.MockTransport(lambda _: httpx.Response(status, content=content)),
        )
    assert "private" not in str(error.value) and "password" not in str(error.value)


def test_cli_refuses_noninteractive_password_input(monkeypatch, capsys):
    monkeypatch.setattr(vlc_probe.sys, "argv", ["vlc_probe"])
    monkeypatch.setattr(vlc_probe.sys, "stdin", SimpleNamespace(isatty=lambda: False))

    def unexpected(_port):
        raise AssertionError("No listener or password operation expected")

    monkeypatch.setattr(vlc_probe, "verify_windows_listener", unexpected)
    assert vlc_probe.main() == 2
    assert json.loads(capsys.readouterr().out)["status"] == "probe_failed"


def test_cli_refuses_echoing_password_fallback(monkeypatch, capsys):
    monkeypatch.setattr(vlc_probe.sys, "argv", ["vlc_probe"])
    monkeypatch.setattr(vlc_probe.sys, "stdin", SimpleNamespace(isatty=lambda: True))
    monkeypatch.setattr(vlc_probe, "verify_windows_listener", lambda _port: None)

    def unsafe(_prompt):
        warnings.warn("private fallback detail", vlc_probe.getpass.GetPassWarning, stacklevel=2)
        return "must-not-read-secret"

    monkeypatch.setattr(vlc_probe.getpass, "getpass", unsafe)
    assert vlc_probe.main() == 2
    captured = capsys.readouterr()
    assert "private" not in captured.out + captured.err
