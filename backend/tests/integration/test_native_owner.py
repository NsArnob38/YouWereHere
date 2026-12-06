"""Process-level native smoke; no UI automation or visual assertions."""

import ctypes
import json
import os
import subprocess
import time
from ctypes import wintypes
from pathlib import Path

import httpx
import pytest

from mediamark.connectors.simulation import simulate
from mediamark.db.database import Database
from mediamark.db.errors import StorageError
from mediamark.ingestion.service import IntakeService

ROOT = Path(__file__).resolve().parents[3]
PORTABLE = ROOT / "runtime/portable/MediaMark Desktop/MediaMark.exe"


def is_alive(pid):
    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
    kernel.OpenProcess.restype = wintypes.HANDLE
    kernel.GetExitCodeProcess.argtypes = [wintypes.HANDLE, ctypes.POINTER(wintypes.DWORD)]
    kernel.CloseHandle.argtypes = [wintypes.HANDLE]
    handle = kernel.OpenProcess(0x1000, False, pid)
    if not handle:
        return False
    try:
        code = wintypes.DWORD()
        return bool(kernel.GetExitCodeProcess(handle, ctypes.byref(code))) and code.value == 259
    finally:
        kernel.CloseHandle(handle)


def inventory(powershell, query):
    result = subprocess.run(
        [str(powershell), "-NoProfile", "-Command", query + " | ConvertTo-Json -Compress"],
        capture_output=True,
        text=True,
        timeout=5,
        creationflags=subprocess.CREATE_NO_WINDOW,
    )
    entries = json.loads(result.stdout) if result.stdout.strip() else []
    return [entries] if isinstance(entries, dict) else entries


def wait_until_listening(native, powershell):
    deadline = time.monotonic() + 15
    children = set()
    while time.monotonic() < deadline:
        assert native.poll() is None, "Native app exited before its sidecar became ready"
        entries = inventory(
            powershell,
            f"Get-CimInstance Win32_Process -Filter 'ParentProcessId={native.pid}' | "
            "Where-Object Name -eq 'mediamark-sidecar.exe' | Select-Object ProcessId",
        )
        if entries:
            assert len(entries) == 1
            pid = entries[0]["ProcessId"]
            children.add(pid)
            listeners = inventory(
                powershell,
                f"Get-NetTCPConnection -OwningProcess {pid} -State Listen -ErrorAction SilentlyContinue | "
                "Select-Object LocalAddress,LocalPort",
            )
            if listeners:
                assert len(children) == 1, "Observed more than one sidecar startup"
                assert len(listeners) == 1 and listeners[0]["LocalAddress"] == "127.0.0.1"
                return pid, listeners[0]["LocalPort"]
        time.sleep(0.02)
    pytest.fail("The first native launch did not reach a loopback listener within 15 seconds")


def terminate(native):
    if native and native.poll() is None:
        native.kill()
    if native:
        native.wait(timeout=5)


def test_relocated_native_owner_restarts_immediately_after_abrupt_exit(tmp_path):
    assert PORTABLE.exists(), "Build release and run scripts/Stage-Portable.ps1 first"
    windows_directory = ctypes.create_unicode_buffer(32768)
    assert ctypes.windll.kernel32.GetWindowsDirectoryW(windows_directory, 32768) > 0
    system32 = Path(windows_directory.value) / "System32"
    powershell = system32 / "WindowsPowerShell/v1.0/powershell.exe"
    owners = inventory(
        powershell,
        "Get-Process -Name MediaMark,mediamark-desktop -ErrorAction SilentlyContinue | Select-Object Id",
    )
    if owners:
        pytest.fail("Close MediaMark normally before running the native single-instance test.")
    data = tmp_path / "data"
    expected = simulate(data)
    assert expected["position_ms"] == 754000
    env = os.environ.copy()
    env["MEDIAMARK_DATA_DIR"] = str(data)
    env["SystemRoot"] = windows_directory.value
    env["PATH"] = str(system32)
    env.pop("PYTHONHOME", None)
    env.pop("PYTHONPATH", None)
    startup = subprocess.STARTUPINFO()
    startup.dwFlags |= subprocess.STARTF_USESHOWWINDOW
    startup.wShowWindow = 0  # Keep the process smoke test hidden.

    def launch():
        return subprocess.Popen(
            [str(PORTABLE)],
            env=env,
            cwd=tmp_path,
            startupinfo=startup,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )

    native, restarted = launch(), None
    try:
        child_pid, port = wait_until_listening(native, powershell)
        with pytest.raises(StorageError, match="storage_in_use"), Database(data):
            pass
        secondary_environment = env | {"MEDIAMARK_DATA_DIR": str(tmp_path / "secondary-unused")}
        secondary = subprocess.run(
            [str(PORTABLE)],
            env=secondary_environment,
            cwd=tmp_path,
            startupinfo=startup,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            timeout=10,
            check=False,
        )
        assert secondary.returncode == 0
        assert native.poll() is None and is_alive(child_pid)
        assert not (tmp_path / "secondary-unused").exists(), "Second launch reached backend startup"
        with httpx.Client(
            base_url=f"http://127.0.0.1:{port}", timeout=2, trust_env=False
        ) as client:
            health = client.get("/health", headers={"Origin": "http://tauri.localhost"})
            assert health.status_code == 200
            assert health.headers["access-control-allow-origin"] == "http://tauri.localhost"
            assert client.get("/api/v1/ready").status_code == 401
            assert (
                client.get("/health", headers={"Origin": "http://127.0.0.1:1420"}).status_code
                == 403
            )
        terminate(native)
        relaunched_at = time.monotonic()
        restarted = launch()
        spawn_ms = (time.monotonic() - relaunched_at) * 1000
        new_pid, new_port = wait_until_listening(restarted, powershell)
        with httpx.Client(
            base_url=f"http://127.0.0.1:{new_port}", timeout=2, trust_env=False
        ) as client:
            assert client.get("/health").status_code == 200
        ready_ms = (time.monotonic() - relaunched_at) * 1000
        assert new_pid != child_pid and not is_alive(child_pid)
        with pytest.raises(StorageError, match="storage_in_use"), Database(data):
            pass
    finally:
        terminate(restarted)
        terminate(native)
    deadline = time.monotonic() + 5
    while is_alive(new_pid) and time.monotonic() < deadline:
        time.sleep(0.02)
    assert not is_alive(new_pid), "Relaunched sidecar survived its native owner"
    # Allow OS cleanup after the second kill only. The relaunch above has no retry.
    deadline = time.monotonic() + 5
    while True:
        try:
            with Database(data) as recovered:
                assert recovered.check_ready()
                intake = IntakeService(recovered.uow, lambda: "", lambda: "")
                progress = intake.page("progress", None, 10)["items"]
                sessions = intake.page("sessions", None, 10)["items"]
                assert len(progress) == len(sessions) == 1
                assert (
                    progress[0]["position_ms"]
                    == sessions[0]["position_ms"]
                    == expected["position_ms"]
                )
                assert sessions[0]["active_time_ms"] == expected["active_time_ms"]
            break
        except StorageError as error:
            if str(error) != "storage_in_use" or time.monotonic() >= deadline:
                raise
            time.sleep(0.02)
    print(
        f"Native relaunch: spawn returned after {spawn_ms:.1f} ms, health observed after {ready_ms:.1f} ms, "
        f"retained position {progress[0]['position_ms']} ms"
    )
