"""Real isolated VLC with generated H264/EAC3, no user's media/preferences/history."""

import subprocess
import sys
import time

import pytest

from mediamark.local_media.compatibility import (
    MARKER,
    AudioCompatibility,
    VlcAudioConverter,
    vlc_executable,
)
from mediamark.local_media.formats import mkv_metadata, mp4_metadata


def synthetic_source(root, seconds=4):
    # Dev-only pinned FFmpeg generates valid timestamped media; no copyrighted fixtures.
    from imageio_ffmpeg import get_ffmpeg_exe

    output = root / "Generated S01E01.mkv"
    arguments = [
        get_ffmpeg_exe(),
        "-hide_banner",
        "-loglevel",
        "error",
        "-y",
        "-f",
        "lavfi",
        "-i",
        f"color=c=blue:s=160x90:r=25:d={seconds}",
        "-f",
        "lavfi",
        "-i",
        f"sine=frequency=440:sample_rate=48000:duration={seconds}",
        "-map",
        "0:v",
        "-map",
        "1:a",
        "-c:v",
        "libx264",
        "-preset",
        "ultrafast",
        "-c:a",
        "eac3",
        "-ac",
        "2",
        "-b:a",
        "192k",
        "-shortest",
        str(output),
    ]
    result = subprocess.run(
        arguments,
        stdin=subprocess.DEVNULL,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        creationflags=subprocess.CREATE_NO_WINDOW,
        timeout=30,
    )
    assert result.returncode == 0
    return output


@pytest.mark.skipif(sys.platform != "win32", reason="Windows VLC conversion integration")
def test_real_vlc_audio_conversion_and_unchanged_source(tmp_path):
    try:
        vlc_executable()
    except Exception:
        pytest.skip("Installed VLC required")
    source = synthetic_source(tmp_path)
    original = source.read_bytes()
    assert {"A_EAC3", "V_MPEG4/ISO/AVC"} <= mkv_metadata(source)[0]
    evidence = []

    def convert(source, output, stopped):
        VlcAudioConverter()(source, output, stopped)
        evidence.append(mp4_metadata(output))

    for legacy_windows in [False, True]:
        if legacy_windows:
            (tmp_path / "audio-cache-v1/.mediamark-cache").write_bytes(
                MARKER.replace("\n", "\r\n").encode("utf-8")
            )
        service = AudioCompatibility(tmp_path, convert)
        try:
            service.prepare(source)
            deadline = time.monotonic() + 30
            while service.status(source)["state"] == "preparing" and time.monotonic() < deadline:
                time.sleep(0.05)
            assert service.status(source) == {"state": "ready", "converted": True}, evidence
            converted = service.playback_file(source)
            codecs, duration = mp4_metadata(converted)
            assert {b"avc1", b"mp4a"} <= codecs
            assert all(abs(length - 4) < 0.2 for length in duration)
            assert source.read_bytes() == original
        finally:
            service.close()
        assert not converted.exists()
