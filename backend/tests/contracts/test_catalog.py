import asyncio
from uuid import uuid4

import httpx
import pytest
from sqlalchemy import select

from mediamark.api.app import create_app
from mediamark.api.security import Credential, SecurityPolicy
from mediamark.catalog.contracts import MediaCommand, PlayableCommand
from mediamark.catalog.service import CatalogService
from mediamark.connectors.simulation import simulate
from mediamark.db.database import Database
from mediamark.db.models import PlaybackEventsRow
from mediamark.domain.playback import PlaybackError
from mediamark.ingestion.service import IntakeService
from mediamark.repositories.playback import SqlAlchemyPlaybackRepository

NOW = "2026-10-28T14:00:00.000Z"


@pytest.fixture
def setup(tmp_path):
    simulate(tmp_path)
    with Database(tmp_path) as db:
        clock, new_id = lambda: NOW, lambda: str(uuid4())
        yield db, CatalogService(db.uow, clock, new_id), IntakeService(db.uow, clock, new_id)


def media(catalog, title="Synthetic series", kind="series"):
    return catalog.put("media-items", MediaCommand(kind=kind, canonical_title=title).model_dump())


def playable(catalog, title="Synthetic episode", **kwargs):
    return catalog.put(
        "playable-items",
        PlayableCommand(kind="episode", display_title=title, **kwargs).model_dump(),
    )


def test_manual_catalog_constraints_search_and_edit(setup):
    _, catalog, intake = setup
    series = media(catalog, "  Synthetic %_ series  ")
    episode = playable(catalog, parent_media_id=series["id"], season_number=0, episode_number=1)
    assert episode["identity_status"] == "confirmed"
    assert (
        catalog.page("media-items", "%_", None, 50)["items"][0]["canonical_title"]
        == "Synthetic %_ series"
    )
    assert catalog.page("media-items", "does not exist", None, 50)["items"] == []
    with pytest.raises(PlaybackError, match="catalog_constraint"):
        playable(catalog)
    with pytest.raises(PlaybackError, match="catalog_constraint"):
        playable(catalog, parent_media_id=series["id"], season_number=0, episode_number=1)
    with pytest.raises(PlaybackError, match="catalog_constraint"):
        catalog.put(
            "media-items",
            MediaCommand(kind="movie", canonical_title="Wrong parent").model_dump(),
            series["id"],
        )
    edited = catalog.put(
        "playable-items",
        PlayableCommand(
            kind="episode",
            display_title="Renamed episode",
            parent_media_id=series["id"],
            season_number=0,
            episode_number=1,
        ).model_dump(),
        episode["id"],
    )
    assert edited["display_title"] == "Renamed episode"
    assert intake.page("progress", None, 50)["items"][0]["position_ms"] == 754000


def test_match_revisions_rebuild_both_groups_without_changing_events(setup):
    db, catalog, intake = setup
    before = intake.page("progress", None, 50)["items"][0]
    asset = catalog.page("source-assets", "", None, 50)["items"][0]
    assert not {"file_path", "source_url", "source_key"} & asset.keys()
    series = media(catalog)
    target = playable(catalog, parent_media_id=series["id"], absolute_number=1)
    with db.engine.connect() as connection:
        original = connection.execute(select(PlaybackEventsRow)).all()
    assert catalog.match(asset["id"], target["id"], 0)["revision"] == 1
    progress = intake.page("progress", None, 50)["items"]
    assert len(progress) == 1 and progress[0]["playable_id"] == target["id"]
    assert progress[0]["position_ms"] == 754000 and progress[0]["identity_status"] == "confirmed"
    intake.replay()
    assert intake.page("progress", None, 50)["items"] == progress
    assert any(
        row["id"] == before["playable_id"]
        for row in catalog.page("playable-items", "", None, 50)["items"]
    )
    with pytest.raises(PlaybackError, match="match_revision_conflict"):
        catalog.match(asset["id"], target["id"], 0)
    with db.engine.connect() as connection:
        assert connection.execute(select(PlaybackEventsRow)).all() == original


def test_match_failure_rolls_back_mapping_revision_and_progress(setup, monkeypatch):
    _, catalog, intake = setup
    asset = catalog.page("source-assets", "", None, 50)["items"][0]
    target = catalog.put(
        "playable-items",
        PlayableCommand(kind="movie", display_title="Synthetic movie").model_dump(),
    )
    before = intake.page("progress", None, 50)
    original = SqlAlchemyPlaybackRepository.rebuild_playable
    calls = []

    def fail(self, playable_id, device):
        calls.append(playable_id)
        if len(calls) == 2:
            raise RuntimeError("synthetic second rebuild failure")
        original(self, playable_id, device)

    monkeypatch.setattr(SqlAlchemyPlaybackRepository, "rebuild_playable", fail)
    with pytest.raises(RuntimeError):
        catalog.match(asset["id"], target["id"], 0)
    assert intake.page("progress", None, 50) == before
    assert catalog.page("source-assets", "", None, 50)["items"][0] == asset


def test_catalog_cursor_and_missing_identity(setup):
    _, catalog, _ = setup
    for title in ("First", "Second"):
        media(catalog, title)
    first = catalog.page("media-items", "", None, 1)
    second = catalog.page("media-items", "", first["next_cursor"], 1)
    assert first["items"][0]["id"] != second["items"][0]["id"] and second["next_cursor"] is None
    with pytest.raises(PlaybackError, match="catalog_not_found"):
        catalog.put(
            "media-items",
            MediaCommand(kind="movie", canonical_title="Missing").model_dump(),
            str(uuid4()),
        )


def test_offline_catalog_http_scopes_and_validation(setup):
    db, catalog, intake = setup

    async def scenario():
        for scopes, expected in [
            (frozenset({"status:read"}), 403),
            (frozenset({"media:read", "catalog:write"}), 201),
        ]:
            app = create_app(
                SecurityPolicy(43123, "http://tauri.localhost", Credential("a" * 64, scopes)),
                storage_probe=db.check_ready,
                intake=intake,
                catalog=catalog,
            )
            async with httpx.AsyncClient(
                transport=httpx.ASGITransport(app=app, client=("127.0.0.1", 1)),
                base_url="http://127.0.0.1:43123",
                headers={"Authorization": "Bearer " + "a" * 64},
            ) as client:
                response = await client.post(
                    "/api/v1/media-items",
                    json={"kind": "movie", "canonical_title": "Offline title"},
                )
                assert response.status_code == expected
                if expected == 201:
                    identity = response.json()["id"]
                    assert (
                        await client.put(
                            f"/api/v1/media-items/{identity}",
                            json={"kind": "movie", "canonical_title": "Edited"},
                        )
                    ).status_code == 200
                    assert (await client.get("/api/v1/catalog/media-items?q=Edited")).json()[
                        "items"
                    ][0]["id"] == identity
                    invalid = await client.post(
                        "/api/v1/media-items",
                        json={
                            "kind": "movie",
                            "canonical_title": "private-title",
                            "password": "secret",
                        },
                    )
                    assert invalid.status_code == 422 and "private-title" not in invalid.text

    asyncio.run(scenario())
