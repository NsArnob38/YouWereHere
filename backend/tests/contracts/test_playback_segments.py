"""Owned on-demand fragments: no whole-file work, unsafe paths or history mutation."""

import asyncio
import struct
import threading
from uuid import uuid4

import httpx
import pytest
from test_audio_compatibility import mkv

from mediamark.api.app import create_app
from mediamark.api.security import Credential, SecurityPolicy
from mediamark.db.database import Database
from mediamark.domain.playback import PlaybackError
from mediamark.ingestion.service import IntakeService
from mediamark.local_media.compatibility import AudioCompatibility
from mediamark.local_media.contracts import ImportFiles
from mediamark.local_media.segments import MARKER, MAX_CACHE, PlaybackSegments, valid_transport
from mediamark.local_media.service import LocalMediaService


def transport():
    def packet(pid, table):
        value = b"\x47" + bytes([0x40 | (pid >> 8), pid & 255, 0x10, 0]) + table
        return value.ljust(188, b"\xff")

    pat = b"\x00\xb0\x0d\x00\x01\xc1\x00\x00\x00\x01\xe1\x00" + b"\0" * 4
    pmt = (
        b"\x02\xb0\x17\x00\x01\xc1\x00\x00\xe1\x01\xf0\x00"
        + b"\x1b\xe1\x01\xf0\x00\x0f\xe1\x02\xf0\x00"
        + b"\0" * 4
    )
    return packet(0, pat) + packet(256, pmt) + packet(8191, b"")


@pytest.fixture
def fixture(tmp_path):
    source = tmp_path / "Synthetic.mkv"
    source.write_bytes(mkv().replace(struct.pack(">d", 3000), struct.pack(">d", 300000)))
    calls = []

    def converter(original, output, start, length, stopped):
        calls.append((start, length))
        output.write_bytes(transport())

    manager = PlaybackSegments(tmp_path, converter)
    try:
        yield source, manager, calls
    finally:
        manager.close()


def test_begin_and_manifest_do_not_convert_or_copy_original_and_seek_only_encodes_target(fixture):
    source, manager, calls = fixture
    original = source.read_bytes()
    plan = manager.begin(source)
    identity = plan["stream_id"]
    text = manager.manifest(source, identity)
    assert plan["duration_ms"] == 300000 and "#EXT-X-ENDLIST" in text
    assert text.count("#EXTINF:") == 150 and "segment/120.ts" in text
    assert not calls and not list(manager.root.glob("*.ts"))
    assert manager.segment(source, identity, 120) == transport()
    assert manager.segment(source, identity, 120) == transport()
    assert calls == [(240, 2)] and source.read_bytes() == original
    manager.cancel(source, identity)
    with pytest.raises(PlaybackError, match="stream_closed"):
        manager.segment(source, identity, 0)


def test_changed_or_wrong_source_cannot_reuse_or_cancel_another_stream(fixture, tmp_path):
    source, manager, _ = fixture
    identity = manager.begin(source)["stream_id"]
    other = tmp_path / "Different.mkv"
    other.write_bytes(source.read_bytes())
    for action in [
        lambda: manager.manifest(other, identity),
        lambda: manager.cancel(other, identity),
    ]:
        with pytest.raises(PlaybackError, match="stream_closed"):
            action()
    source.write_bytes(source.read_bytes() + b"changed")
    with pytest.raises(PlaybackError, match="stream_closed"):
        manager.segment(source, identity, 0)


@pytest.mark.parametrize("index", [-1, True, "1", 150, 43200])
def test_invalid_or_out_of_duration_indices_do_no_work(fixture, index):
    source, manager, calls = fixture
    identity = manager.begin(source)["stream_id"]
    with pytest.raises(PlaybackError, match="invalid_stream_segment"):
        manager.segment(source, identity, index)
    assert not calls


def test_bad_fragment_is_not_published_and_same_profile_can_retry(fixture):
    source, manager, _ = fixture
    identity = manager.begin(source)["stream_id"]

    def bad(_source, output, *_args):
        output.write_bytes(b"incomplete")

    original = manager.converter
    manager.converter = bad
    with pytest.raises(PlaybackError, match="invalid_stream_fragment"):
        manager.segment(source, identity, 0)
    assert not list(manager.root.glob("*.ts")) and not list(manager.root.glob("*.partial"))
    manager.converter = original
    assert manager.segment(source, identity, 0) == transport()


def test_preexisting_partial_is_preserved_and_never_passed_to_converter(fixture):
    source, manager, calls = fixture
    identity = manager.begin(source)["stream_id"]
    partial = manager.root / f"{identity.replace('-', '')}-00000.partial"
    partial.write_bytes(b"unrecognized existing content")
    with pytest.raises(PlaybackError, match="stream_cache_unavailable"):
        manager.segment(source, identity, 0)
    assert not calls and partial.read_bytes() == b"unrecognized existing content"


def test_fragment_budget_includes_completed_fallback_copies(fixture):
    source, manager, calls = fixture
    identity = manager.begin(source)["stream_id"]
    manager.cache_extra = lambda: MAX_CACHE
    with pytest.raises(PlaybackError, match="stream_cache_limit"):
        manager.segment(source, identity, 0)
    assert not calls and not list(manager.root.glob("*.ts"))


def test_cancel_waits_for_owned_conversion_and_preserves_unrelated_files(fixture):
    source, manager, _ = fixture
    identity = manager.begin(source)["stream_id"]
    began = threading.Event()
    errors = []

    def blocked(_source, output, _start, _length, stopped):
        output.write_bytes(b"partial")
        began.set()
        assert stopped.wait(4)
        raise PlaybackError("stream_cancelled", 409)

    manager.converter = blocked

    def run():
        try:
            manager.segment(source, identity, 0)
        except PlaybackError as error:
            errors.append(str(error))

    worker = threading.Thread(target=run)
    worker.start()
    assert began.wait(2)
    unrelated = manager.root / "keep.txt"
    unrelated.write_bytes(b"preserve")
    manager.cancel(source, identity)
    worker.join(2)
    assert not worker.is_alive() and errors == ["stream_cancelled"]
    assert unrelated.read_bytes() == b"preserve" and not list(manager.root.glob("*.partial"))


def test_deleted_original_does_not_prevent_cancelling_its_issued_stream(fixture):
    source, manager, _ = fixture
    identity = manager.begin(source)["stream_id"]
    source.unlink()
    manager.cancel(source, identity)
    assert manager.profiles[identity][2].is_set()


def test_abandoned_request_stops_work_without_closing_stream_or_publishing_output(fixture):
    from mediamark.api.local_media import requested_fragment

    source, manager, calls = fixture
    identity = manager.begin(source)["stream_id"]
    began, released = threading.Event(), threading.Event()
    original = manager.converter

    def blocked(_source, output, _start, _length, stopped):
        output.write_bytes(b"incomplete")
        began.set()
        assert stopped.wait(2)
        released.set()
        raise PlaybackError("stream_cancelled", 409)

    class Request:
        async def is_disconnected(self):
            return began.is_set()

    manager.converter = blocked
    with pytest.raises(PlaybackError, match="stream_cancelled"):
        asyncio.run(requested_fragment(Request(), manager.segment, source, identity, 30))
    assert released.is_set() and not manager.profiles[identity][2].is_set()
    assert not list(manager.root.glob("*.ts")) and not list(manager.root.glob("*.partial"))
    manager.converter = original
    assert manager.segment(source, identity, 120) == transport()
    assert calls == [(240, 2)]


def test_abandoned_waiter_does_not_take_worker_or_convert(fixture):
    source, manager, calls = fixture
    identity = manager.begin(source)["stream_id"]
    cancelled = threading.Event()
    cancelled.set()
    manager.worker.acquire()
    try:
        with pytest.raises(PlaybackError, match="stream_cancelled"):
            manager.segment(source, identity, 120, cancelled)
        assert manager.worker.locked() and not calls
    finally:
        manager.worker.release()


def test_cancellation_after_converter_returns_cannot_publish_fragment(fixture):
    source, manager, _ = fixture
    identity = manager.begin(source)["stream_id"]
    cancelled = threading.Event()

    def completed(_source, output, *_args):
        output.write_bytes(transport())
        cancelled.set()

    manager.converter = completed
    with pytest.raises(PlaybackError, match="stream_cancelled"):
        manager.segment(source, identity, 120, cancelled)
    assert not list(manager.root.glob("*.ts")) and not list(manager.root.glob("*.partial"))


def test_cleanup_error_cannot_strand_the_shared_processing_lock(fixture, monkeypatch):
    source, manager, _ = fixture
    identity = manager.begin(source)["stream_id"]
    original = type(source).unlink

    def fail_partial(path, *args, **kwargs):
        if path.suffix == ".partial":
            raise OSError("synthetic cleanup failure")
        return original(path, *args, **kwargs)

    def bad(_source, output, *_args):
        output.write_bytes(b"bad")

    manager.converter = bad
    with monkeypatch.context() as patch:
        patch.setattr(type(source), "unlink", fail_partial)
        with pytest.raises(OSError, match="synthetic cleanup failure"):
            manager.segment(source, identity, 0)
        assert manager.worker.acquire(blocking=False)
        manager.worker.release()


def test_unknown_cache_marker_and_unrecognized_files_are_not_deleted(tmp_path):
    root = tmp_path / "playback-fragments-v1"
    root.mkdir()
    (root / ".mediamark-cache").write_bytes(MARKER + b"unknown")
    generated = root / ("a" * 32 + "-00000.ts")
    generated.write_bytes(b"preserve")
    with pytest.raises(PlaybackError, match="stream_cache_unavailable"):
        PlaybackSegments(tmp_path)
    assert generated.read_bytes() == b"preserve"


def test_ts_validation_rejects_wrong_codecs_and_partial_packets(tmp_path):
    output = tmp_path / "fixture.ts"
    for content in [transport()[:-1], transport().replace(b"\x0f\xe1", b"\x03\xe1"), b"\0" * 564]:
        output.write_bytes(content)
        assert not valid_transport(output)
    output.write_bytes(transport())
    assert valid_transport(output)


def test_authenticated_scoped_manifest_and_fragment_api_preserves_no_history_until_play(
    fixture, tmp_path
):
    source, manager, _ = fixture

    async def run():
        with Database(tmp_path / "db") as db:
            intake = IntakeService(db.uow, lambda: "2026-11-26T00:00:00.000Z", lambda: str(uuid4()))
            compatibility = AudioCompatibility(tmp_path)
            compatibility.segments = manager
            local = LocalMediaService(intake, db.uow, compatibility)
            asset = local.import_files(
                ImportFiles(kind="movie", files=[{"path": str(source), "title": "Synthetic"}])
            )["items"][0]["id"]
            policy = SecurityPolicy(
                43210, "http://127.0.0.1:1420", Credential("a" * 64, frozenset({"local:play"}))
            )
            app = create_app(policy, local_media=local)
            headers = {"Origin": policy.origin, "Authorization": "Bearer " + "a" * 64}
            async with httpx.AsyncClient(
                transport=httpx.ASGITransport(app=app),
                base_url="http://127.0.0.1:43210",
                headers=headers,
            ) as client:
                response = await client.post(f"/api/v1/local-media/{asset}/stream")
                assert response.status_code == 200
                identity = response.json()["stream_id"]
                prefix = f"/api/v1/local-media/{asset}/stream/{identity}"
                assert (await client.get(prefix + "/index.m3u8")).status_code == 200
                fragment = await client.get(prefix + "/segment/40.ts")
                assert (
                    fragment.content == transport()
                    and fragment.headers["cache-control"] == "no-store"
                )
                assert (await client.get(prefix + "/segment/-1.ts")).status_code == 422
                assert (
                    await client.get(
                        prefix + "/index.m3u8", headers={"Authorization": "Bearer " + "b" * 64}
                    )
                ).status_code == 401
                assert (await client.post(prefix + "/close")).status_code == 200
                assert (await client.get(prefix + "/segment/0.ts")).status_code == 409
                assert intake.page("sessions", None, 50)["items"] == []
                assert intake.page("progress", None, 50)["items"] == []

    asyncio.run(run())
