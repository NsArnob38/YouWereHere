"""Isolated imports, immutable player samples, two-source bookmarks and API authority."""

import asyncio
from uuid import uuid4

import httpx
import pytest
from sqlalchemy import func, select

from mediamark.api.app import create_app
from mediamark.api.security import Credential, SecurityPolicy
from mediamark.catalog.contracts import PlayableCommand
from mediamark.catalog.service import CatalogService
from mediamark.connectors.local_files import file_key
from mediamark.connectors.vlc.normalizer import VlcNormalizer
from mediamark.connectors.vlc.transport import Observation
from mediamark.db.database import Database
from mediamark.db.errors import StorageError
from mediamark.db.models import PlayableItemsRow, PlaybackEventsRow, PlaybackSessionsRow
from mediamark.domain.playback import PlaybackError
from mediamark.ingestion.service import IntakeService
from mediamark.local_media.contracts import ImportFiles, ObservationBody
from mediamark.local_media.service import LocalMediaService

NOW = "2026-10-30T00:00:00.000Z"


@pytest.fixture
def setup(tmp_path):
    file = tmp_path / "Synthetic episode & + \u00e9.mp4"
    file.write_bytes(b"synthetic metadata fixture, never decoded")
    with Database(tmp_path / "db") as db:
        intake = IntakeService(db.uow, lambda: NOW, lambda: str(uuid4()))
        yield db, intake, LocalMediaService(intake, db.uow), file


def command(file, **values):
    return ImportFiles.model_validate(
        {"files": [{"path": str(file), "title": "My local movie"}], "kind": "movie", **values}
    )


def sample(sequence=0, position=0, state="paused", kind="pause", elapsed=None):
    return ObservationBody(
        event_id=str(uuid4()),
        sequence=sequence,
        elapsed_ms=sequence * 1000 if elapsed is None else elapsed,
        kind=kind,
        state=state,
        position_ms=position,
        duration_ms=120000,
        rate=1.0,
    )


def test_import_is_idempotent_no_history_until_observation_and_seek_not_maximum(setup):
    db, intake, service, file = setup
    asset = service.import_files(command(file))["items"][0]["id"]
    assert service.import_files(command(file))["items"][0] == {"id": asset, "existing": True}
    assert intake.page("progress", None, 50)["items"] == []
    player = service.start(asset)
    service.observe(player["session_id"], sample(position=40000))
    first = intake.page("sessions", None, 1, history="local")["items"][0]
    service.observe(player["session_id"], sample(1, 10000, kind="seek"))
    items = intake.page("sessions", None, 50, history="local")["items"]
    assert len(items) == 1
    assert items[0]["history_key"] == first["history_key"]
    assert items[0]["position_ms"] == 10000
    assert service.list_files(None, 50)["items"][0]["position_ms"] == 10000
    service.close()
    intake.replay()
    assert service.list_files(None, 50)["items"][0]["position_ms"] == 10000
    with db.engine.connect() as connection:
        assert connection.scalar(select(func.count()).select_from(PlayableItemsRow)) == 1
        for event in connection.execute(select(PlaybackEventsRow)).all():
            assert "Synthetic" not in event.payload_json and str(file) not in event.payload_json


def test_series_numbering_and_atomic_duplicate_episode_rollback(setup, tmp_path):
    _, _, service, file = setup
    second = tmp_path / "Second.mp4"
    second.write_bytes(b"synthetic")
    result = service.import_files(
        command(file, kind="episode", series_title="Synthetic series", season=2, first_episode=3)
    )
    row = service.list_files(None, 50)["items"][0]
    assert row["kind"] == "episode" and row["season_number"] == 2 and row["episode_number"] == 3
    series = None
    with service.uow() as work:
        series = work.catalog.page("media-items", "", None, 50)["items"][0]["id"]
    with pytest.raises(PlaybackError, match="import_conflict"):
        service.import_files(
            command(second, kind="episode", series_id=series, season=2, first_episode=3)
        )
    assert service.list_files(None, 50)["items"][0]["id"] == result["items"][0]["id"]
    assert len(service.list_files(None, 50)["items"]) == 1


def test_detected_numbers_reuse_series_across_batches_and_paginate_numerically(setup, tmp_path):
    _, intake, service, _ = setup
    for season, numbers in [(2, [1]), (1, [10, 2]), (1, [1])]:
        files = []
        for episode in numbers:
            path = tmp_path / f"Synthetic S{season}E{episode}.mkv"
            path.write_bytes(b"synthetic")
            files.append(
                {
                    "path": str(path),
                    "title": f"Synthetic S{season}E{episode}",
                    "episode_number": episode,
                }
            )
        service.import_files(
            ImportFiles.model_validate(
                {
                    "files": files,
                    "kind": "episode",
                    "series_title": "Synthetic",
                    "season": season,
                }
            )
        )
    first = service.list_files(None, 2)
    second = service.list_files(first["next_cursor"], 2)
    rows = first["items"] + second["items"]
    assert [(row["season_number"], row["episode_number"]) for row in rows] == [
        (1, 1),
        (1, 2),
        (1, 10),
        (2, 1),
    ]
    assert second["next_cursor"] is None
    with service.uow() as work:
        assert len(work.catalog.page("media-items", "", None, 50)["items"]) == 1
    assert intake.page("progress", None, 50)["items"] == []
    with pytest.raises(PlaybackError, match="invalid_cursor"):
        service.list_files(str(uuid4()), 2)


def test_detected_duplicate_numbers_rollback_batch(setup, tmp_path):
    _, _, service, first = setup
    second = tmp_path / "Second.mkv"
    second.write_bytes(b"synthetic")
    with pytest.raises(PlaybackError, match="import_conflict"):
        service.import_files(
            ImportFiles.model_validate(
                {
                    "files": [
                        {"path": str(path), "title": "Episode", "episode_number": 1}
                        for path in [first, second]
                    ],
                    "kind": "episode",
                    "series_title": "Synthetic",
                }
            )
        )
    assert service.list_files(None, 50)["items"] == []


def test_grouped_library_numeric_seasons_pagination_and_neighbors(setup, tmp_path):
    _, _, service, movie = setup
    service.import_files(command(movie))
    for season, numbers in [(2, [1]), (1, [10, 2, 1])]:
        files = []
        for number in numbers:
            path = tmp_path / f"Show S{season}E{number}.mkv"
            path.write_bytes(b"synthetic")
            files.append(
                {"path": str(path), "title": f"Episode {number}", "episode_number": number}
            )
        service.import_files(
            ImportFiles.model_validate(
                {
                    "kind": "episode",
                    "series_title": "Synthetic show",
                    "season": season,
                    "files": files,
                }
            )
        )
    first = service.groups("", None, None, 1)
    second = service.groups("", None, first["next_cursor"], 1)
    assert len(first["items"] + second["items"]) == 2
    show = service.groups("Synthetic", "series", None, 1)["items"][0]
    assert show["playable_count"] == 4
    page = service.group_items(show["id"], 1, None, 2)
    assert page["seasons"] == [1, 2]
    assert [row["episode_number"] for row in page["items"]] == [1, 2]
    remaining = service.group_items(show["id"], 1, page["next_cursor"], 2)
    assert [row["episode_number"] for row in remaining["items"]] == [10]
    adjacent = service.neighbors(remaining["items"][0]["id"])
    assert adjacent["previous"]["episode_number"] == 2
    assert adjacent["next"]["season_number"] == 2
    assert service.groups("%", None, None, 10)["items"] == []


def test_vlc_and_native_share_identity_device_and_latest_activation(setup):
    _, intake, service, file = setup
    asset = service.import_files(command(file))["items"][0]["id"]
    first = service.start(asset)
    service.observe(first["session_id"], sample(position=30000))
    with service.uow() as work:
        device, connector = work.playback.local_connector("vlc", "127.0.0.1:8080", str(uuid4()))
        work.commit()
    normalizer = VlcNormalizer(device, connector, lambda: str(uuid4()))
    for event in normalizer.observe(
        Observation("paused", file_key(str(file)), "1", 42000, 120000, process_id=42), 0, NOW
    ):
        intake.accept(event, device, connector, source_path=str(file))
    assert len(intake.page("progress", None, 50)["items"]) == 1
    assert service.list_files(None, 50)["items"][0]["position_ms"] == 42000
    next_player = service.start(asset)
    assert next_player["position_ms"] == 42000
    service.observe(next_player["session_id"], sample(position=40000))
    with service.uow() as work:
        assert work.playback.local_owner(file_key(str(file)), device) == "mediamark"
    assert len(intake.page("progress", None, 50)["items"]) == 1
    assert intake.page("progress", None, 50)["items"][0]["position_ms"] == 40000


def test_history_uses_latest_exact_file_bookmark_and_can_open_vlc_only_file(setup, tmp_path):
    db, intake, service, file = setup
    with service.uow() as work:
        device, connector = work.playback.local_connector("vlc", "127.0.0.1:8080", str(uuid4()))
        work.commit()

    def vlc_session(path, position):
        normalizer = VlcNormalizer(device, connector, lambda: str(uuid4()))
        event = normalizer.observe(
            Observation("paused", file_key(str(path)), "1", position, 120000), 0, NOW
        )[0]
        intake.accept(event, device, connector, source_path=str(path))
        return event.session_id

    previous = vlc_session(file, 85000)
    rewatch = vlc_session(file, 11000)
    rows = intake.page("sessions", None, 50, history="local")["items"]
    assert [(row["id"], row["position_ms"]) for row in rows] == [(rewatch, 11000)]
    history_key = rows[0]["history_key"]
    assert service.list_files(None, 50)["items"] == []
    item = service.from_history(previous)
    assert item["position_ms"] == 11000 and "file_path" not in item
    assert service.from_history(previous)["id"] == item["id"]
    assert len(intake.page("sessions", None, 50)["items"]) == 2
    player = service.start(item["id"])
    assert player["position_ms"] == 11000
    service.observe(player["session_id"], sample(position=3000))
    service.close()

    alternate = tmp_path / "Alternate encode.mp4"
    alternate.write_bytes(b"synthetic")
    alternate_session = vlc_session(alternate, 50000)
    with db.engine.connect() as connection:
        alternate_asset = connection.scalar(
            select(PlaybackSessionsRow.source_asset_id).where(
                PlaybackSessionsRow.id == alternate_session
            )
        )
    CatalogService(db.uow, intake.clock, intake.new_id).match(
        alternate_asset, item["playable_id"], 0
    )
    with service.uow() as work:
        assert work.playback.resume_target(previous).position_ms == 3000
        assert work.playback.resume_target(alternate_session).position_ms == 50000
    assert service.start(item["id"])["position_ms"] == 3000
    page = intake.page("sessions", None, 1, history="local")
    assert page["items"][0]["id"] == alternate_session
    older = intake.page("sessions", page["next_cursor"], 1, history="local")
    assert older["next_cursor"] is None
    row = older["items"][0]
    assert row["history_key"] == history_key
    assert (row["id"], row["source"], row["position_ms"]) == (
        player["session_id"],
        "mediamark",
        3000,
    )
    assert row["playable_id"] == page["items"][0]["playable_id"]


def test_import_preserves_existing_confirmed_vlc_title(setup):
    db, intake, service, file = setup
    with service.uow() as work:
        device, connector = work.playback.local_connector("vlc", "127.0.0.1:8080", str(uuid4()))
        work.commit()
    normalizer = VlcNormalizer(device, connector, lambda: str(uuid4()))
    event = normalizer.observe(
        Observation("paused", file_key(str(file)), "1", 12000, 120000), 0, NOW
    )[0]
    intake.accept(event, device, connector)
    row = intake.page("progress", None, 50)["items"][0]
    CatalogService(db.uow, intake.clock, intake.new_id).put(
        "playable-items",
        PlayableCommand(kind="movie", display_title="My manual choice").model_dump(),
        row["playable_id"],
    )
    service.import_files(command(file))
    assert service.list_files(None, 50)["items"][0]["title"] == "My manual choice"
    assert service.list_files(None, 50)["items"][0]["playable_id"] == row["playable_id"]


def test_lost_ack_reuses_canonical_dto_and_close_evidence(setup, monkeypatch):
    db, intake, service, file = setup
    asset = service.import_files(command(file))["items"][0]["id"]
    player = service.start(asset)
    original = intake.accept
    lost = {"snapshot", "disconnect"}

    def accept(dto, *args, **kwargs):
        result = original(dto, *args, **kwargs)
        if dto.event_type in lost:
            lost.remove(dto.event_type)
            raise StorageError("synthetic_lost_ack")
        return result

    monkeypatch.setattr(intake, "accept", accept)
    body = sample(position=12345)
    with pytest.raises(StorageError):
        service.observe(player["session_id"], body)
    service.observe(player["session_id"], body)
    service.observe(player["session_id"], body)
    with pytest.raises(StorageError):
        service.close()
    service.close()
    with db.engine.connect() as connection:
        assert connection.scalar(select(func.count()).select_from(PlaybackEventsRow)) == 2


def test_missing_file_import_and_failed_media_start_do_not_reset_progress(setup):
    _, _, service, file = setup
    asset = service.import_files(command(file))["items"][0]["id"]
    session = service.start(asset)
    service.observe(session["session_id"], sample(position=20000))
    service.close()
    service.start(asset)  # Decoder fails before its first actual observation.
    service.close()
    assert service.list_files(None, 50)["items"][0]["position_ms"] == 20000
    file.unlink()
    with pytest.raises(PlaybackError, match="local_file_missing"):
        service.start(asset)
    assert service.list_files(None, 50)["items"][0]["position_ms"] == 20000


def test_local_api_scopes_sanitization_and_observations(setup):
    _, intake, service, file = setup

    async def run():
        for scopes in [
            frozenset({"media:read"}),
            frozenset({"media:read", "catalog:write", "local:play"}),
        ]:
            app = create_app(
                SecurityPolicy(43123, "http://tauri.localhost", Credential("a" * 64, scopes)),
                intake=intake,
                local_media=service,
            )
            async with httpx.AsyncClient(
                transport=httpx.ASGITransport(app=app, client=("127.0.0.1", 1)),
                base_url="http://127.0.0.1:43123",
                headers={"Authorization": "Bearer " + "a" * 64},
            ) as client:
                result = await client.post(
                    "/api/v1/local-media/import", json=command(file).model_dump()
                )
                assert result.status_code == (200 if "catalog:write" in scopes else 403)
                assert (await client.get("/api/v1/local-library")).status_code == 200
                for query in ["?limit=101", "?kind=episode", "?unknown=1", "?cursor=bad"]:
                    assert (await client.get("/api/v1/local-library" + query)).status_code == 422
                assert (await client.get("/api/v1/local-library/bad")).status_code == 422
                assert (
                    await client.get(f"/api/v1/local-library/{uuid4()}?season=-1")
                ).status_code == 422
                if "local:play" not in scopes:
                    assert (
                        await client.get(f"/api/v1/local-media/{uuid4()}/neighbors")
                    ).status_code == 403
                    assert (
                        await client.get(f"/api/v1/local-media/{uuid4()}/original")
                    ).status_code == 403
                    assert (
                        await client.post(f"/api/v1/local-playback/from-history/{uuid4()}")
                    ).status_code == 403
                if "local:play" in scopes:
                    asset = result.json()["items"][0]["id"]
                    original = f"/api/v1/local-media/{asset}/original"
                    assert (await client.get(original)).json() == {"file_path": str(file)}
                    assert (await client.get(original + "?path=ignored")).status_code == 422
                    body = (await client.post(f"/api/v1/local-media/{asset}/play")).json()
                    assert (
                        await client.post(
                            f"/api/v1/local-playback/{body['session_id']}/observations",
                            json=sample(position=7000).model_dump(),
                        )
                    ).status_code == 200
                    assert (await client.get("/api/v1/local-media")).json()["items"][0][
                        "position_ms"
                    ] == 7000
                    history = f"/api/v1/local-playback/from-history/{body['session_id']}"
                    assert (await client.post(history, json={"path": str(file)})).status_code == 422
                    assert (await client.post(history)).json()["id"] == asset
                    assert (
                        await client.options(
                            history,
                            headers={
                                "Origin": "http://tauri.localhost",
                                "Access-Control-Request-Method": "POST",
                                "Access-Control-Request-Headers": "authorization",
                            },
                        )
                    ).status_code == 204
                    invalid = await client.post(
                        "/api/v1/local-media/import",
                        json={"files": [{"path": str(file), "title": True}], "kind": "movie"},
                    )
                    assert invalid.status_code == 422 and str(file) not in invalid.text
                    assert (
                        await client.options(
                            f"/api/v1/local-media/{asset}/play",
                            headers={
                                "Origin": "http://tauri.localhost",
                                "Access-Control-Request-Method": "POST",
                                "Access-Control-Request-Headers": "authorization",
                            },
                        )
                    ).status_code == 204

    asyncio.run(run())
