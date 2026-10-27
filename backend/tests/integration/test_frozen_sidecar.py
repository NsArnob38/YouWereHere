"""Local frozen-runtime proof, deliberately not described as a clean-VM test."""

import ctypes
import json
import os
import shutil
import socket
import subprocess
import sys
import threading
from pathlib import Path
from queue import Queue

import httpx
import pytest

ROOT = Path(__file__).resolve().parents[3]
STAGED = ROOT / "apps/desktop/src-tauri/binaries"


@pytest.fixture(scope="module")
def frozen(tmp_path_factory):
    source = STAGED / "mediamark-sidecar-x86_64-pc-windows-msvc.exe"
    assert source.exists(), "Run scripts/Build-Sidecar.ps1 before frozen integration tests"
    target = tmp_path_factory.mktemp("MediaMark path with spaces é") / "portable"
    shutil.copytree(STAGED, target)
    return target / source.name


def test_portable_path_with_no_python_on_path_and_no_secret_output(frozen, tmp_path):
    env = os.environ.copy()
    windows_directory = ctypes.create_unicode_buffer(32768)
    assert ctypes.windll.kernel32.GetWindowsDirectoryW(windows_directory, 32768) > 0
    env["SystemRoot"] = windows_directory.value
    env["PATH"] = str(Path(windows_directory.value) / "System32")
    env.pop("PYTHONHOME", None)
    env.pop("PYTHONPATH", None)
    assert shutil.which("python", path=env["PATH"]) is None
    bootstrap = {
        "protocol_version": 2,
        "type": "bootstrap",
        "token": "a" * 64,
        "nonce": "b" * 64,
        "origin": "http://tauri.localhost",
    }
    shutdown = {"protocol_version": 2, "type": "shutdown", "nonce": "b" * 64}
    result = subprocess.run(
        [str(frozen)],
        input=json.dumps(bootstrap) + "\n" + json.dumps(shutdown) + "\n",
        text=True,
        capture_output=True,
        cwd=tmp_path,
        env=env,
        timeout=15,
        check=False,
    )
    assert result.returncode == 0
    ready = json.loads(result.stdout)
    assert ready["frozen"] is True
    assert ready["nonce"] == bootstrap["nonce"]
    assert "a" * 64 not in result.stdout + result.stderr
    assert result.stderr == ""


def test_frozen_rejects_invalid_bootstrap_without_echo(frozen):
    result = subprocess.run(
        [str(frozen)],
        input='{"token":"private-invalid-input"}\n',
        text=True,
        capture_output=True,
        timeout=15,
        check=False,
    )
    assert result.returncode == 2
    assert result.stdout == ""
    assert result.stderr == ""


@pytest.mark.parametrize("runtime", ["source", "frozen"])
def test_live_api_readiness_auth_origin_limits_and_eof_cleanup(frozen, runtime, tmp_path):
    command = [sys.executable, "-m", "mediamark.sidecar"] if runtime == "source" else [str(frozen)]
    process = subprocess.Popen(
        command,
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        cwd=tmp_path,
    )
    bootstrap = {
        "protocol_version": 2,
        "type": "bootstrap",
        "token": "a" * 64,
        "nonce": "b" * 64,
        "origin": "http://tauri.localhost",
    }
    port = None
    try:
        process.stdin.write(json.dumps(bootstrap) + "\n")
        process.stdin.flush()
        frames = Queue()
        threading.Thread(
            target=lambda: frames.put(process.stdout.readline(4097)), daemon=True
        ).start()
        line = frames.get(timeout=15)
        ready = json.loads(line)
        assert ready["protocol_version"] == 2
        assert ready["nonce"] == bootstrap["nonce"]
        assert "a" * 64 not in line
        assert ready["frozen"] is (runtime == "frozen")
        port = ready["port"]
        assert 1 <= port <= 65535
        with httpx.Client(
            base_url=f"http://127.0.0.1:{port}", trust_env=False, timeout=2
        ) as client:
            assert client.get("/health").json() == {"status": "ok"}
            assert client.get("/api/v1/ready").status_code == 401
            headers = {"Authorization": "Bearer " + "a" * 64, "Origin": "http://tauri.localhost"}
            response = client.get("/api/v1/ready", headers=headers)
            assert response.status_code == 200
            assert response.json()["components"] == {"api": "ready", "storage": "not_configured"}
            assert response.headers["access-control-allow-origin"] == "http://tauri.localhost"
            assert (
                client.get("/api/v1/ready", headers={**headers, "Origin": "null"}).status_code
                == 403
            )
            assert (
                client.get("/api/v1/ready", headers={**headers, "Host": "evil.invalid"}).status_code
                == 403
            )
            assert (
                client.request(
                    "GET", "/api/v1/ready", headers=headers, content=b"x" * 16385
                ).status_code
                == 413
            )
        process.stdin.close()
        process.wait(timeout=5)
        assert process.returncode == 0
        assert process.stderr.read() == ""
    finally:
        if process.poll() is None:
            process.kill()
        process.wait(timeout=5)
        for stream in (process.stdin, process.stdout, process.stderr):
            stream.close()
    if port:
        with pytest.raises(OSError), socket.create_connection(("127.0.0.1", port), timeout=1):
            pass
