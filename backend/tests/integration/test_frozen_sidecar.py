"""Local frozen-runtime proof, deliberately not described as a clean-VM test."""

import ctypes
import json
import os
import shutil
import socket
import subprocess
import sys
import threading
import time
from pathlib import Path
from queue import Queue
from uuid import uuid4

import httpx
import pytest

from mediamark.connectors.simulation import simulate
from mediamark.db.database import Database
from mediamark.domain.storage import Device

ROOT = Path(__file__).resolve().parents[3]
STAGED = ROOT / "apps/desktop/src-tauri/binaries"


def test_frozen_reads_real_playback_and_catalog_without_write_authority(frozen, tmp_path):
    data = tmp_path / "synthetic-data"
    simulate(data)
    process = subprocess.Popen(
        [str(frozen)],
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        cwd=tmp_path,
    )
    try:
        process.stdin.write(
            json.dumps(
                {
                    "protocol_version": 3,
                    "type": "bootstrap",
                    "token": "a" * 64,
                    "nonce": "b" * 64,
                    "origin": "http://tauri.localhost",
                    "data_dir": str(data),
                }
            )
            + "\n"
        )
        process.stdin.flush()
        frames = Queue()
        threading.Thread(
            target=lambda: frames.put(process.stdout.readline(4097)), daemon=True
        ).start()
        ready = json.loads(frames.get(timeout=15))
        assert ready["type"] == "ready" and ready["frozen"]
        with httpx.Client(
            base_url=f"http://127.0.0.1:{ready['port']}",
            headers={"Authorization": "Bearer " + "a" * 64},
            timeout=5,
            trust_env=False,
        ) as client:
            progress = client.get("/api/v1/progress").json()["items"][0]
            assert progress["position_ms"] == 754000
            assert client.get("/api/v1/sessions").json()["items"][0]["active_time_ms"] == 4000
            assert client.get("/api/v1/catalog/playable-items").status_code == 200
            assert client.post("/api/v1/playback-events", json={}).status_code == 403
            assert not client.get("/api/v1/connectors").json()["vlc"]["enabled"]
            with socket.socket() as other_owner:
                other_owner.bind(("127.0.0.1", 0))
                other_owner.listen()
                response = client.post(
                    "/api/v1/connectors/vlc/enable",
                    json={"port": other_owner.getsockname()[1], "password": "synthetic-vlc-secret"},
                )
                assert response.status_code == 202
                deadline = time.monotonic() + 5
                while time.monotonic() < deadline:
                    status = client.get("/api/v1/connectors").json()["vlc"]
                    if status["state"] == "failed":
                        break
                    time.sleep(0.05)
                assert status["error_code"] == "wrong_endpoint_owner"
                assert "synthetic-vlc-secret" not in json.dumps(status)
                assert client.post("/api/v1/connectors/vlc/disable").status_code == 200
        process.stdin.close()
        assert process.wait(timeout=5) == 0
        assert process.stderr.read() == ""
    finally:
        if process.poll() is None:
            process.kill()
        process.wait(timeout=5)


@pytest.fixture(scope="module")
def frozen(tmp_path_factory):
    source = STAGED / "mediamark-sidecar-x86_64-pc-windows-msvc.exe"
    assert source.exists(), "Run scripts/Build-Sidecar.ps1 before frozen integration tests"
    target = tmp_path_factory.mktemp("MediaMark path with spaces Ã©") / "portable"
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
        "protocol_version": 3,
        "type": "bootstrap",
        "token": "a" * 64,
        "nonce": "b" * 64,
        "origin": "http://tauri.localhost",
        "data_dir": str(tmp_path / "data"),
    }
    shutdown = {"protocol_version": 3, "type": "shutdown", "nonce": "b" * 64}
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
        "protocol_version": 3,
        "type": "bootstrap",
        "token": "a" * 64,
        "nonce": "b" * 64,
        "origin": "http://tauri.localhost",
        "data_dir": str(tmp_path / "data"),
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
        assert ready["protocol_version"] == 3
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
            assert response.json()["components"] == {"api": "ready", "storage": "ready"}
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
    # Seed through a real transaction, then boot the same source/frozen service again.
    value = Device(uuid4(), "Synthetic persisted device", "windows")
    with Database(tmp_path / "data") as database:
        with database.uow() as work:
            work.devices.add(value)
            work.commit()
    result = subprocess.run(
        command,
        input=json.dumps(bootstrap) + "\n",
        capture_output=True,
        text=True,
        cwd=tmp_path,
        timeout=15,
        check=False,
    )
    assert result.returncode == 0
    assert json.loads(result.stdout)["type"] == "ready"
    with Database(tmp_path / "data") as reopened:
        with reopened.uow() as work:
            assert work.devices.get(value.id) == value


def test_frozen_corrupt_storage_fails_before_listening_and_never_exposes_path(frozen, tmp_path):
    root = tmp_path / "private-data-folder"
    root.mkdir()
    source = root / "mediamark.sqlite3"
    source.write_bytes(b"synthetic corrupt SQLite")
    bootstrap = {
        "protocol_version": 3,
        "type": "bootstrap",
        "token": "a" * 64,
        "nonce": "b" * 64,
        "origin": "http://tauri.localhost",
        "data_dir": str(root),
    }
    result = subprocess.run(
        [str(frozen)],
        input=json.dumps(bootstrap) + "\n",
        text=True,
        capture_output=True,
        timeout=15,
        check=False,
    )
    assert result.returncode == 2
    assert json.loads(result.stdout)["error_code"] == "storage_unavailable"
    assert '"type": "ready"' not in result.stdout
    assert "private-data-folder" not in result.stdout + result.stderr
    assert "a" * 64 not in result.stdout + result.stderr
    assert source.read_bytes() == b"synthetic corrupt SQLite"
