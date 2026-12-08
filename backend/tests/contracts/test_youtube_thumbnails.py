import asyncio
from concurrent.futures import ThreadPoolExecutor
from threading import Event
from uuid import uuid4

import httpx

from mediamark.api.app import create_app
from mediamark.api.security import Credential, SecurityPolicy
from mediamark.api.youtube_pairing import YouTubePairing
from mediamark.connectors import youtube_thumbnails as thumbnails
from mediamark.db.database import Database
from mediamark.ingestion.events import PlaybackEventV1
from mediamark.ingestion.service import IntakeService

VIDEO = "Fixture0001"
NOW = "2026-12-07T00:00:00.000Z"
IMAGE = b"\xff\xd8fixture\xff\xd9"


def test_thumbnail_http_requires_observed_video_and_desktop_read_scope(tmp_path):
    seen = []

    def download(video_id):
        seen.append(video_id)
        return IMAGE

    with Database(tmp_path) as database:
        intake = IntakeService(database.uow, lambda: NOW, lambda: str(uuid4()))
        pairing = YouTubePairing(intake)
        writer = pairing.approve("a" * 32)
        event = PlaybackEventV1.model_validate(
            {
                "schema_version": 1,
                "event_id": str(uuid4()),
                "session_id": str(uuid4()),
                "device_id": writer.device_id,
                "connector_instance_id": writer.connector_instance_id,
                "source": "youtube",
                "source_item_key": VIDEO,
                "sequence": 0,
                "event_type": "snapshot",
                "observed_state": "paused",
                "reason": "startup",
                "observed_monotonic_ms": 0,
                "occurred_at": NOW,
                "position_ms": 3000,
                "duration_ms": 10000,
                "playback_rate": 1,
            }
        )
        pairing.accept(event, writer)
        token = "b" * 64
        policy = SecurityPolicy(
            43123, "http://tauri.localhost", Credential(token, frozenset({"media:read"}))
        )
        app = create_app(
            policy,
            intake=intake,
            youtube=pairing,
            youtube_thumbnails=thumbnails.YouTubeThumbnails(tmp_path, download=download),
        )
        path = "/api/v1/youtube/thumbnails/" + VIDEO

        async def verify():
            async with httpx.AsyncClient(
                transport=httpx.ASGITransport(app=app), base_url="http://127.0.0.1:43123"
            ) as client:
                assert (await client.get(path)).status_code == 401
                browser = {
                    "Authorization": f"Bearer {writer.token}",
                    "Origin": "chrome-extension://" + "a" * 32,
                }
                assert (await client.get(path, headers=browser)).status_code == 403
                auth = {"Authorization": f"Bearer {token}"}
                assert (
                    await client.get(path + "?url=https://example.invalid", headers=auth)
                ).status_code == 422
                assert (await client.get(path + "x", headers=auth)).status_code == 422
                assert (
                    await client.get(path.replace(VIDEO, "Fixture0002"), headers=auth)
                ).status_code == 404
                assert seen == []
                for _ in range(2):
                    response = await client.get(path, headers=auth)
                    assert response.status_code == 200 and response.content == IMAGE
                    assert response.headers["Content-Type"] == "image/jpeg"
                    assert response.headers["Cache-Control"] == "no-store"
                assert seen == [VIDEO]

        asyncio.run(verify())


def test_cache_survives_restart_and_evicts_only_owned_images(tmp_path, monkeypatch):
    monkeypatch.setattr(thumbnails, "CACHE_IMAGES", 1)
    cache = thumbnails.YouTubeThumbnails(tmp_path, download=lambda _: IMAGE)
    assert cache.get(VIDEO) == IMAGE
    root = tmp_path / "youtube-thumbnails-v1"
    unrelated = root / "notes.jpg"
    unrelated.write_bytes(b"outside the thumbnail contract")
    offline = thumbnails.YouTubeThumbnails(tmp_path, download=lambda _: None)
    assert offline.get(VIDEO) == IMAGE
    assert cache.get("Fixture0002") == IMAGE
    assert offline.get(VIDEO) is None
    assert unrelated.read_bytes() == b"outside the thumbnail contract"


def test_parallel_cards_share_one_download(tmp_path):
    started, release = Event(), Event()
    seen = []

    def download(video_id):
        seen.append(video_id)
        started.set()
        assert release.wait(3)
        return IMAGE

    cache = thumbnails.YouTubeThumbnails(tmp_path, download=download)
    with ThreadPoolExecutor(2) as workers:
        first = workers.submit(cache.get, VIDEO)
        assert started.wait(3)
        second = workers.submit(cache.get, VIDEO)
        release.set()
        assert first.result(timeout=3) == second.result(timeout=3) == IMAGE
    assert seen == [VIDEO]


def test_failed_download_is_bounded_and_does_not_replace_unowned_data(tmp_path):
    root = tmp_path / "youtube-thumbnails-v1"
    root.mkdir()
    existing = root / f"{VIDEO}.jpg"
    existing.write_bytes(b"unknown jpeg")
    seen = []

    def download(video_id):
        seen.append(video_id)
        return b"\xff\xd8" + bytes(thumbnails.MAX_IMAGE_BYTES) + b"\xff\xd9"

    cache = thumbnails.YouTubeThumbnails(tmp_path, download=download)
    assert cache.get("../escape") is None
    assert cache.get(VIDEO) is None
    assert cache.get(VIDEO) is None
    assert seen == [VIDEO]
    assert existing.read_bytes() == b"unknown jpeg"
