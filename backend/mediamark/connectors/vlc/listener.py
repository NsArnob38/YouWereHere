"""Read-only Windows listener ownership checks without spawning a shell per poll."""

import ctypes
import os
import socket
import struct
from pathlib import PureWindowsPath


class VlcError(ValueError):
    def __init__(self, code: str):
        self.code = code
        super().__init__(code)


def listeners(family: int) -> list[tuple[str, int, int]]:
    library = ctypes.WinDLL("iphlpapi", use_last_error=True)
    function = library.GetExtendedTcpTable
    function.argtypes = [
        ctypes.c_void_p,
        ctypes.POINTER(ctypes.c_uint32),
        ctypes.c_int,
        ctypes.c_uint32,
        ctypes.c_int,
        ctypes.c_uint32,
    ]
    function.restype = ctypes.c_uint32
    size = ctypes.c_uint32(0)
    result = function(None, ctypes.byref(size), False, family, 3, 0)
    if result not in {0, 122}:
        raise VlcError("listener_unavailable")
    for _ in range(3):
        if not 4 <= size.value <= 8 * 1024 * 1024:
            raise VlcError("listener_unavailable")
        buffer = ctypes.create_string_buffer(size.value)
        result = function(buffer, ctypes.byref(size), False, family, 3, 0)
        if result == 122:
            continue
        if result != 0:
            raise VlcError("listener_unavailable")
        data = buffer.raw
        count = struct.unpack_from("=I", data)[0]
        stride = 24 if family == socket.AF_INET else 56
        if count > (len(data) - 4) // stride:
            raise VlcError("listener_unavailable")
        rows = []
        for index in range(count):
            start = 4 + index * stride
            if family == socket.AF_INET:
                _, address, port, _, _, pid = struct.unpack_from("=6I", data, start)
                host = socket.inet_ntop(family, struct.pack("=I", address))
            else:
                host = socket.inet_ntop(family, data[start : start + 16])
                port = struct.unpack_from("=I", data, start + 20)[0]
                pid = struct.unpack_from("=I", data, start + 52)[0]
            rows.append((host, socket.ntohs(port & 65535), pid))
        return rows
    raise VlcError("listener_unavailable")


def process_name(pid: int) -> str:
    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel.OpenProcess.argtypes = [ctypes.c_uint32, ctypes.c_int, ctypes.c_uint32]
    kernel.OpenProcess.restype = ctypes.c_void_p
    kernel.QueryFullProcessImageNameW.argtypes = [
        ctypes.c_void_p,
        ctypes.c_uint32,
        ctypes.c_wchar_p,
        ctypes.POINTER(ctypes.c_uint32),
    ]
    kernel.CloseHandle.argtypes = [ctypes.c_void_p]
    handle = kernel.OpenProcess(0x1000, False, pid)
    if not handle:
        raise VlcError("listener_unavailable")
    try:
        value = ctypes.create_unicode_buffer(32768)
        length = ctypes.c_uint32(len(value))
        if not kernel.QueryFullProcessImageNameW(handle, 0, value, ctypes.byref(length)):
            raise VlcError("listener_unavailable")
        return PureWindowsPath(value.value).name.lower()
    finally:
        kernel.CloseHandle(handle)


def verify_listener(port: int) -> int:
    if os.name != "nt" or not 1 <= port <= 65535:
        raise VlcError("listener_unavailable")
    rows = [
        row
        for family in (socket.AF_INET, socket.AF_INET6)
        for row in listeners(family)
        if row[1] == port
    ]
    if not rows:
        raise VlcError("vlc_unavailable")
    if any(host not in {"127.0.0.1", "::1"} for host, _, _ in rows):
        raise VlcError("loopback_required")
    owners = {pid for _, _, pid in rows}
    if len(owners) != 1 or not any(host == "127.0.0.1" for host, _, _ in rows):
        raise VlcError("ambiguous_endpoint")
    pid = owners.pop()
    if process_name(pid) != "vlc.exe":
        raise VlcError("wrong_endpoint_owner")
    return pid
