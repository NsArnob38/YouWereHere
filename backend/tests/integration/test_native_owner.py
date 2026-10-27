"""Process-level native smoke; no UI automation or visual assertions."""

import ctypes
import json
import os
import subprocess
import time
from ctypes import wintypes
from pathlib import Path

import httpx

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


def test_relocated_native_owner_starts_frozen_child_and_abrupt_exit_cleans_it(tmp_path):
    assert PORTABLE.exists(), "Build release and run scripts/Stage-Portable.ps1 first"
    windows_directory = ctypes.create_unicode_buffer(32768)
    assert ctypes.windll.kernel32.GetWindowsDirectoryW(windows_directory, 32768) > 0
    system32 = Path(windows_directory.value) / "System32"
    env = os.environ.copy()
    env["SystemRoot"] = windows_directory.value
    env["PATH"] = str(system32)
    env.pop("PYTHONHOME", None)
    env.pop("PYTHONPATH", None)
    startup = subprocess.STARTUPINFO()
    startup.dwFlags |= subprocess.STARTF_USESHOWWINDOW
    startup.wShowWindow = 0  # Keep the process smoke test hidden.
    native = subprocess.Popen(
        [str(PORTABLE)],
        env=env,
        cwd=tmp_path,
        startupinfo=startup,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    child_pid = None
    try:
        deadline = time.monotonic() + 15
        while time.monotonic() < deadline:
            assert native.poll() is None, "Native shell exited during startup"
            # Read-only process inventory; the interpolated PID comes from Popen, never user input.
            inventory = subprocess.run(
                [
                    str(system32 / "WindowsPowerShell/v1.0/powershell.exe"),
                    "-NoProfile",
                    "-Command",
                    f"Get-CimInstance Win32_Process -Filter 'ParentProcessId={native.pid}' | "
                    "Select-Object ProcessId,Name | ConvertTo-Json -Compress",
                ],
                capture_output=True,
                text=True,
                timeout=10,
                check=True,
            )
            entries = json.loads(inventory.stdout) if inventory.stdout.strip() else []
            if isinstance(entries, dict):
                entries = [entries]
            matches = [entry for entry in entries if entry["Name"] == "mediamark-sidecar.exe"]
            if matches:
                assert len(matches) == 1
                child_pid = matches[0]["ProcessId"]
                break
            time.sleep(0.1)
        assert child_pid is not None, "Native shell did not start packaged sidecar"
        time.sleep(0.5)
        assert is_alive(child_pid)
        listeners = []
        deadline = time.monotonic() + 15
        while not listeners and time.monotonic() < deadline:
            inventory = subprocess.run(
                [
                    str(system32 / "WindowsPowerShell/v1.0/powershell.exe"),
                    "-NoProfile",
                    "-Command",
                    f"Get-NetTCPConnection -OwningProcess {child_pid} -State Listen -ErrorAction SilentlyContinue | "
                    "Select-Object LocalAddress,LocalPort | ConvertTo-Json -Compress",
                ],
                capture_output=True,
                text=True,
                timeout=10,
                check=False,
            )
            listeners = json.loads(inventory.stdout) if inventory.stdout.strip() else []
            if isinstance(listeners, dict):
                listeners = [listeners]
        assert len(listeners) == 1
        assert listeners[0]["LocalAddress"] == "127.0.0.1"
        with httpx.Client(
            base_url=f"http://127.0.0.1:{listeners[0]['LocalPort']}", timeout=2, trust_env=False
        ) as client:
            health = client.get("/health", headers={"Origin": "http://tauri.localhost"})
            assert health.status_code == 200
            assert health.headers["access-control-allow-origin"] == "http://tauri.localhost"
            assert client.get("/api/v1/ready").status_code == 401
            assert (
                client.get("/health", headers={"Origin": "http://127.0.0.1:1420"}).status_code
                == 403
            )
    finally:
        if native.poll() is None:
            native.kill()
        native.wait(timeout=5)
    deadline = time.monotonic() + 5
    while child_pid and is_alive(child_pid) and time.monotonic() < deadline:
        time.sleep(0.02)
    assert not is_alive(child_pid), "Packaged sidecar survived its native owner"
