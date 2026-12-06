"""Synthetic PES clocks prove original-time mapping without encoder priming drift."""

import pytest

from mediamark.local_media.transport import MODULUS, align_transport, pes, stamped, timestamp


def packet(pid, stream, pts, dts=None):
    values = stamped(0x30 if dts is not None else 0x20, pts)
    if dts is not None:
        values += stamped(0x10, dts)
    header = b"\x00\x00\x01" + bytes(
        [stream, 0, 0, 128, 192 if dts is not None else 128, len(values)]
    )
    return (b"\x47" + bytes([64 | (pid >> 8), pid & 255, 16]) + header + values).ljust(188, b"\xff")


@pytest.mark.parametrize("anchor", [36000, MODULUS - 18000])
def test_aligns_wraparound_preroll_and_tail_to_original_timeline(anchor):
    video = [packet(100, 224, anchor + i * 90000, anchor + i * 90000) for i in range(3)]
    audio = [packet(200, 192, anchor + i) for i in [-1920, 960, 90960, 180960]]
    raw = b"".join([audio[0], video[0], audio[1], video[1], audio[2], video[2], audio[3]])
    original = raw[:]
    result = align_transport(raw, 240, 2)
    assert raw == original and len(result) == 188 * 4
    samples = [pes(result[i : i + 188]) for i in range(0, len(result), 188)]
    assert [item[3] for item in samples] == [
        241 * 90000,
        241 * 90000 + 960,
        242 * 90000,
        242 * 90000 + 960,
    ]
    assert timestamp(result[18:23]) == 241 * 90000  # video DTS


def test_rewrites_pcr_without_changing_extension_or_unrelated_tables():
    anchor = 90000
    # Adaptation-only PCR packet and a PSI-like packet are synthetic, never media.
    clock = ((anchor << 15) | (63 << 9) | 211).to_bytes(6, "big")
    pcr = (b"\x47\x00\x64\x20\x07\x10" + clock).ljust(188, b"\xff")
    table = b"\x47\x40\x00\x10" + b"\0" * 184
    aligned = align_transport(table + pcr + packet(100, 224, anchor), 12, 2)
    assert aligned[:188] == table
    rewritten = int.from_bytes(aligned[194:200], "big")
    assert (
        rewritten >> 15 == 13 * 90000 and rewritten & 32767 == int.from_bytes(clock, "big") & 32767
    )


def test_trims_decode_preroll_from_both_tracks_and_preserves_requested_clock():
    anchor = 90000
    source = b"".join(
        [
            packet(100, 224, anchor),
            packet(200, 192, anchor + 43000),
            packet(100, 224, anchor + 45000),
            packet(100, 224, anchor + 90000),
            packet(100, 224, anchor + 225000),
        ]
    )
    result = align_transport(source, 20, 2, 0.5)
    samples = [pes(result[i : i + 188]) for i in range(0, len(result), 188)]
    assert [item[3] for item in samples] == [21 * 90000, 21 * 90000 + 45000]


@pytest.mark.parametrize("raw", [b"", b"bad", b"\0" * 188, packet(200, 192, 90000)])
def test_rejects_missing_video_and_malformed_transport(raw):
    with pytest.raises(ValueError):
        align_transport(raw, 0, 2)
