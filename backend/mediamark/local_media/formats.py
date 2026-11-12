"""Bounded container metadata inspection. Never decode or log private media."""

import math
import struct
from pathlib import Path


def _vint(data, offset, identity=False):
    if offset >= len(data) or data[offset] == 0:
        raise ValueError("invalid_container")
    width = 1
    while width <= 8 and not data[offset] & (1 << (8 - width)):
        width += 1
    if offset + width > len(data) or width > 8:
        raise ValueError("invalid_container")
    value = int.from_bytes(data[offset : offset + width], "big")
    return (value if identity else value & ((1 << (7 * width)) - 1)), offset + width


def mkv_metadata(path: Path) -> tuple[set[str], float | None]:
    with path.open("rb") as stream:
        data = stream.read(2 * 1024 * 1024)
    codecs, duration, scale = set(), None, 1_000_000

    def walk(start, end, depth=0):
        nonlocal duration, scale
        if depth > 4:
            return
        while start < end:
            identity, offset = _vint(data, start, True)
            length, content = _vint(data, offset)
            finish = min(content + length, end)
            if identity == 0x1F43B675:  # Stop before encoded cluster contents.
                return
            if identity in {0x18538067, 0x1654AE6B, 0xAE, 0x1549A966}:
                walk(content, finish, depth + 1)
            elif identity == 0x86 and length <= 100:
                codecs.add(data[content:finish].decode("ascii", "strict"))
            elif identity == 0x4489 and length in {4, 8}:
                duration = struct.unpack(">f" if length == 4 else ">d", data[content:finish])[0]
            elif identity == 0x2AD7B1 and length <= 8:
                scale = int.from_bytes(data[content:finish], "big")
            start = content + length

    if not data.startswith(b"\x1a\x45\xdf\xa3"):
        raise ValueError("invalid_container")
    walk(0, len(data))
    seconds = duration * scale / 1_000_000_000 if duration else None
    return codecs, seconds if seconds and math.isfinite(seconds) and seconds > 0 else None


def mp4_metadata(path: Path) -> tuple[set[bytes], list[float]]:
    """Read bounded metadata boxes, skipping (not loading) the media payload."""
    codecs, durations = set(), []
    budget = 50000
    with path.open("rb") as stream:

        def walk(start, end, depth=0):
            nonlocal budget
            if depth > 7:
                raise ValueError("invalid_container")
            while start + 8 <= end:
                budget -= 1
                if budget < 0:
                    raise ValueError("invalid_container")
                stream.seek(start)
                header = stream.read(8)
                length, tag = struct.unpack(">I4s", header)
                head = 8
                if length == 1:
                    length, head = struct.unpack(">Q", stream.read(8))[0], 16
                elif length == 0:
                    length = end - start
                if length < head or start + length > end:
                    raise ValueError("invalid_container")
                if tag in {b"moov", b"trak", b"mdia", b"minf", b"stbl"}:
                    walk(start + head, start + length, depth + 1)
                elif tag == b"stsd" and length < 1024 * 1024:
                    stream.seek(start + head)
                    data = stream.read(length - head)
                    position = 8
                    while position + 8 <= len(data):
                        size, codec = struct.unpack(">I4s", data[position : position + 8])
                        if size < 8 or position + size > len(data):
                            raise ValueError("invalid_container")
                        codecs.add(codec)
                        position += size
                elif tag == b"mdhd" and length <= 128:
                    stream.seek(start + head)
                    data = stream.read(length - head)
                    if data[0] == 0:
                        rate, ticks = struct.unpack(">II", data[12:20])
                    else:
                        rate = struct.unpack(">I", data[20:24])[0]
                        ticks = struct.unpack(">Q", data[24:32])[0]
                    if rate:
                        durations.append(ticks / rate)
                start += length

        walk(0, path.stat().st_size)
    return codecs, durations
