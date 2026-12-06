"""Timestamp alignment for bounded, app-owned VLC AVC/AAC transport output."""

MODULUS = 1 << 33


def payload(packet):
    if len(packet) != 188 or packet[0] != 0x47:
        raise ValueError("Invalid transport packet")
    control = (packet[3] >> 4) & 3
    return 4 + (1 + packet[4] if control == 3 else 0) if control in (1, 3) else 188


def timestamp(data):
    if len(data) != 5 or any(not data[i] & 1 for i in (0, 2, 4)):
        raise ValueError("Invalid transport timestamp")
    return (
        ((data[0] & 14) << 29)
        | (data[1] << 22)
        | ((data[2] & 254) << 14)
        | (data[3] << 7)
        | (data[4] >> 1)
    )


def stamped(original, value):
    value %= MODULUS
    return bytes(
        [
            (original & 240) | ((value >> 29) & 14) | 1,
            (value >> 22) & 255,
            ((value >> 14) & 254) | 1,
            (value >> 7) & 255,
            ((value << 1) & 254) | 1,
        ]
    )


def pes(packet):
    at = payload(packet)
    if not packet[1] & 64 or at + 14 > 188 or packet[at : at + 3] != b"\x00\x00\x01":
        return None
    stream = packet[at + 3]
    if not 0xC0 <= stream <= 0xEF:
        return None
    flags, length = packet[at + 7] >> 6, packet[at + 8]
    if flags not in (2, 3) or length < (10 if flags == 3 else 5) or at + 9 + length > 188:
        raise ValueError("Missing owned PES timestamp")
    return at, stream, flags, timestamp(packet[at + 9 : at + 14])


def align_transport(content: bytes, start: float, length: float, preroll: float = 0) -> bytes:
    """Anchor video at original time; trim encoder preroll/tail by complete PES.

    VLC starts each mux clock independently, including wraparound and AAC priming.
    One continuous timestamp space avoids HLS accumulating those per-section gaps.
    Only called after bounded AVC/AAC validation, never on an original file.
    """
    if not content or len(content) % 188 or len(content) > 16 * 1024**2:
        raise ValueError("Invalid owned transport size")
    anchor = None
    for at in range(0, len(content), 188):
        info = pes(content[at : at + 188])
        if info and info[1] >= 0xE0:
            anchor = info[3]
            break
    if anchor is None:
        raise ValueError("Missing owned video timestamp")
    anchor = (anchor + round(preroll * 90000)) % MODULUS
    # A positive base avoids negative priming at the beginning of the rendition.
    offset = round((start + 1) * 90000) - anchor
    limit, keep, output = round(length * 90000), {}, bytearray()
    for at in range(0, len(content), 188):
        packet = bytearray(content[at : at + 188])
        pid = ((packet[1] & 31) << 8) | packet[2]
        info = pes(packet)
        if info:
            head, _stream, flags, pts = info
            relative = (pts - anchor + MODULUS // 2) % MODULUS - MODULUS // 2
            # The converter decodes half a second before the destination so
            # AAC priming is outside this interval. Trim both tracks together.
            keep[pid] = 0 <= relative < limit
            packet[head + 9 : head + 14] = stamped(packet[head + 9], pts + offset)
            if flags == 3:
                dts = timestamp(packet[head + 14 : head + 19])
                packet[head + 14 : head + 19] = stamped(packet[head + 14], dts + offset)
        if keep.get(pid, True):
            if packet[3] & 32 and packet[4] >= 7 and packet[5] & 16:
                pcr = int.from_bytes(packet[6:12], "big")
                base = ((pcr >> 15) + offset) % MODULUS
                packet[6:12] = ((base << 15) | (pcr & 32767)).to_bytes(6, "big")
            output.extend(packet)
    return bytes(output)
