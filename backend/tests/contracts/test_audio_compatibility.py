"""Generated container metadata and isolated converter lifecycle/identity evidence."""

import struct
import threading
import time

import pytest

from mediamark.domain.playback import PlaybackError
from mediamark.local_media.compatibility import MARKER, AudioCompatibility
from mediamark.local_media.formats import mkv_metadata, mp4_metadata


def ebml(tag, value):
    length = len(value)
    size = bytes([0x80 | length]) if length < 127 else (0x4000 | length).to_bytes(2, "big")
    return bytes.fromhex(tag) + size + value


def mkv():
    info = ebml("1549a966", ebml("4489", struct.pack(">d", 3000)))
    tracks = ebml(
        "1654ae6b", ebml("ae", ebml("86", b"A_EAC3")) + ebml("ae", ebml("86", b"V_MPEG4/ISO/AVC"))
    )
    return ebml("1a45dfa3", b"") + ebml("18538067", info + tracks)


def box(tag, value):
    return struct.pack(">I", len(value) + 8) + tag + value


def mp4(duration=3000):
    def track(codec):
        header = box(b"mdhd", b"\0" * 12 + struct.pack(">II", 1000, duration))
        table = box(b"stsd", b"\0" * 4 + struct.pack(">I", 1) + box(codec, b""))
        return box(b"trak", box(b"mdia", header + box(b"minf", box(b"stbl", table))))

    return box(b"ftyp", b"isom") + box(b"moov", track(b"avc1") + track(b"mp4a"))


def wait(service, source):
    deadline = time.monotonic() + 5
    while service.status(source)["state"] == "preparing" and time.monotonic() < deadline:
        time.sleep(0.01)
    return service.status(source)


def test_actual_container_fields_not_filename_or_payload_strings(tmp_path):
    source = tmp_path / "AAC named file.mkv"
    source.write_bytes(mkv())
    assert mkv_metadata(source) == ({"A_EAC3", "V_MPEG4/ISO/AVC"}, 3.0)
    output = tmp_path / "out.mp4"
    output.write_bytes(mp4())
    assert mp4_metadata(output) == ({b"avc1", b"mp4a"}, [3.0, 3.0])
    source.write_bytes(ebml("1a45dfa3", b"") + ebml("18538067", ebml("1f43b675", b"A_EAC3")))
    assert mkv_metadata(source)[0] == set()


def test_preparation_is_idempotent_preserves_source_and_cleans_owned_outputs(tmp_path):
    source = tmp_path / "Source & quote's.mkv"
    source.write_bytes(mkv())
    calls = []

    def convert(original, output, stopped):
        calls.append(original)
        output.write_bytes(mp4())

    service = AudioCompatibility(tmp_path, convert, check_converter=lambda: None)
    try:
        service.prepare(source)
        assert wait(service, source) == {"state": "ready", "converted": True}
        prepared = service.playback_file(source)
        assert prepared != source and prepared.read_bytes() == mp4()
        service.prepare(source)
        assert calls == [source]
        assert source.read_bytes() == mkv()
    finally:
        service.close()
    assert not prepared.exists() and source.exists()


def test_failed_duration_validation_never_publishes_partial_and_can_retry(tmp_path):
    source = tmp_path / "Source.mkv"
    source.write_bytes(mkv())
    outputs = [mp4(30000), mp4()]

    def convert(original, output, stopped):
        output.write_bytes(outputs.pop(0))

    service = AudioCompatibility(tmp_path, convert, check_converter=lambda: None)
    try:
        service.prepare(source)
        assert wait(service, source)["state"] == "failed"
        with pytest.raises(PlaybackError, match="audio_not_ready"):
            service.playback_file(source)
        service.prepare(source)
        assert wait(service, source)["state"] == "ready"
    finally:
        service.close()


def test_shutdown_cancels_owned_work_without_original_or_unrelated_deletion(tmp_path):
    source = tmp_path / "Source.mkv"
    source.write_bytes(mkv())
    began = threading.Event()

    def convert(original, output, stopped):
        output.write_bytes(b"incomplete")
        began.set()
        stopped.wait(5)
        raise RuntimeError("cancelled")

    service = AudioCompatibility(tmp_path, convert, check_converter=lambda: None)
    unrelated = service.root / "keep-user-file.txt"
    unrelated.write_bytes(b"keep")
    service.prepare(source)
    assert began.wait(2)
    service.close()
    assert unrelated.read_bytes() == b"keep" and source.read_bytes() == mkv()
    assert not list(service.root.glob("*.partial"))


def test_unknown_cache_contents_are_preserved_without_breaking_normal_playback(tmp_path):
    root = tmp_path / "audio-cache-v1"
    root.mkdir()
    unrelated = root / "original.txt"
    unrelated.write_bytes(b"preserve")
    source = tmp_path / "Source.mkv"
    source.write_bytes(mkv())
    service = AudioCompatibility(tmp_path, check_converter=lambda: None)
    try:
        with pytest.raises(PlaybackError, match="audio_cache_unavailable"):
            service.prepare(source)
        normal = tmp_path / "Normal.mp4"
        normal.write_bytes(mp4())
        assert service.prepare(normal) == {"state": "ready", "converted": False}
        assert service.playback_file(normal) == normal
    finally:
        service.close()
    assert unrelated.read_bytes() == b"preserve"


@pytest.mark.parametrize("legacy_windows", [False, True])
def test_cache_marker_survives_restart_and_accepts_exact_legacy_windows_bytes(
    tmp_path, legacy_windows
):
    source = tmp_path / "Synthetic.mkv"
    source.write_bytes(mkv())

    def convert(original, output, stopped):
        output.write_bytes(mp4())

    first = AudioCompatibility(tmp_path, convert, check_converter=lambda: None)
    marker = first.root / ".mediamark-cache"
    first.close()
    if legacy_windows:
        marker.write_bytes(MARKER.replace("\n", "\r\n").encode("utf-8"))
    else:
        assert marker.read_bytes() == MARKER.encode("utf-8")
    original_marker = marker.read_bytes()
    leftover = first.root / ("a" * 64 + ".partial")
    leftover.write_bytes(b"interrupted generated output")
    unrelated = first.root / "keep.txt"
    unrelated.write_bytes(b"unrelated")
    second = AudioCompatibility(tmp_path, convert, check_converter=lambda: None)
    try:
        assert second.available
        assert not leftover.exists()
        assert unrelated.read_bytes() == b"unrelated"
        assert marker.read_bytes() == original_marker
        second.prepare(source)
        assert wait(second, source) == {"state": "ready", "converted": True}
        assert source.read_bytes() == mkv()
    finally:
        second.close()


@pytest.mark.parametrize(
    "content", [b"", b"unknown", MARKER.encode() + b"\n", MARKER.encode().replace(b"v1", b"v2")]
)
def test_unrecognized_marker_bytes_disable_cache_without_deleting_files(tmp_path, content):
    root = tmp_path / "audio-cache-v1"
    root.mkdir()
    marker = root / ".mediamark-cache"
    marker.write_bytes(content)
    generated_name = root / ("a" * 64 + ".partial")
    generated_name.write_bytes(b"preserve without recognized ownership")
    service = AudioCompatibility(tmp_path)
    try:
        assert not service.available
        assert marker.read_bytes() == content
        assert generated_name.exists()
    finally:
        service.close()
