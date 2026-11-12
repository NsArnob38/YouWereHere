"""Observed labels are catalog metadata, never canonical identity or immutable evidence."""

import json
from pathlib import Path
from uuid import uuid4

import pytest
from sqlalchemy import select

from mediamark.catalog.contracts import PlayableCommand
from mediamark.catalog.service import CatalogService
from mediamark.connectors.vlc.transport import asset_key, display_label, local_file_path
from mediamark.db.database import Database
from mediamark.db.models import PlaybackEventsRow
from mediamark.domain.playback import PlaybackError
from mediamark.ingestion.events import PlaybackEventV1
from mediamark.ingestion.service import IntakeService

EVENTS = json.loads(
    (
        Path(__file__).resolve().parents[3]
        / "packages/event-contracts/fixtures/valid-sequence.json"
    ).read_text("utf-8")
)
DEVICE, CONNECTOR = EVENTS[0]["device_id"], EVENTS[0]["connector_instance_id"]
NOW = "2026-10-29T12:00:00.000Z"


@pytest.fixture
def setup(tmp_path):
    with Database(tmp_path) as db:
        intake = IntakeService(db.uow, lambda: NOW, lambda: str(uuid4()))
        intake.provision(DEVICE, CONNECTOR, "simulation")
        yield db, intake, CatalogService(db.uow, intake.clock, intake.new_id)


def accept(intake, index, label=None):
    return intake.accept(
        PlaybackEventV1.model_validate(EVENTS[index]), DEVICE, CONNECTOR, display_label=label
    )


def test_existing_generic_item_gets_filename_without_changing_evidence(setup):
    db, intake, _ = setup
    accept(intake, 0)
    before = intake.page("progress", None, 50)["items"][0]
    with db.engine.connect() as connection:
        raw = connection.execute(select(PlaybackEventsRow)).all()
    assert before["title"] == "Unmatched media"
    accept(intake, 1, "Synthetic episode.mkv")
    after = intake.page("progress", None, 50)["items"][0]
    assert (
        after["title"] == "Synthetic episode.mkv" and after["playable_id"] == before["playable_id"]
    )
    assert after["identity_status"] == "provisional" and after["position_ms"] == 2000
    assert intake.page("sessions", None, 50)["items"][0]["title"] == after["title"]
    with db.engine.connect() as connection:
        rows = connection.execute(select(PlaybackEventsRow)).all()
        assert rows[0] == raw[0]
        assert all("Synthetic episode.mkv" not in row.payload_json for row in rows)
    intake.replay()
    assert intake.page("progress", None, 50)["items"][0] == after


def test_duplicate_does_not_relabel_or_change_ordinal(setup):
    _, intake, _ = setup
    accepted = accept(intake, 0, "First.mkv")
    duplicate = accept(intake, 0, "Other.mkv")
    assert (
        duplicate["status"] == "duplicate"
        and duplicate["ingest_ordinal"] == accepted["ingest_ordinal"]
    )
    assert intake.page("progress", None, 50)["items"][0]["title"] == "First.mkv"


def test_manual_edit_is_authoritative(setup):
    _, intake, catalog = setup
    accept(intake, 0, "Observed.mkv")
    identity = intake.page("progress", None, 50)["items"][0]["playable_id"]
    catalog.put(
        "playable-items",
        PlayableCommand(kind="movie", display_title="My chosen title").model_dump(),
        identity,
    )
    accept(intake, 1, "Observed again.mkv")
    assert intake.page("progress", None, 50)["items"][0]["title"] == "My chosen title"


def test_explicit_match_to_provisional_item_is_not_overwritten(setup):
    _, intake, catalog = setup
    accept(intake, 0, "Observed.mkv")
    asset = catalog.page("source-assets", "", None, 50)["items"][0]
    # A deliberate mapping stays authoritative even if its target is still provisional.
    catalog.match(asset["id"], intake.page("progress", None, 50)["items"][0]["playable_id"], 0)
    accept(intake, 1, "Renamed by provider.mkv")
    assert intake.page("progress", None, 50)["items"][0]["title"] == "Observed.mkv"


def test_failed_projection_rolls_back_label_change(setup):
    db, intake, _ = setup
    accept(intake, 0, "Original.mkv")

    def fail(_events):
        raise RuntimeError("synthetic reducer failure")

    broken = IntakeService(db.uow, intake.clock, intake.new_id, reducer=fail)
    with pytest.raises(RuntimeError):
        accept(broken, 1, "Must not persist.mkv")
    assert intake.page("progress", None, 50)["items"][0]["title"] == "Original.mkv"


def test_file_details_survive_restart_replay_and_manual_title(setup):
    db, intake, catalog = setup
    path = local_file_path("file:///J:/Synthetic%20Media/Episode.mkv")
    assert path == r"J:\Synthetic Media\Episode.mkv"
    assert asset_key("file:///J:/Synthetic%20Media/Episode.mkv") == asset_key(
        "file:///j:/synthetic%20media/episode.mkv"
    )
    event = PlaybackEventV1.model_validate(EVENTS[0])
    intake.accept(event, DEVICE, CONNECTOR, display_label="Episode.mkv", source_path=path)
    row = intake.page("progress", None, 50)["items"][0]
    catalog.put(
        "playable-items",
        PlayableCommand(kind="movie", display_title="My title").model_dump(),
        row["playable_id"],
    )
    intake.accept(
        PlaybackEventV1.model_validate(EVENTS[1]),
        DEVICE,
        CONNECTOR,
        display_label="Untrusted label",
        source_path=path,
    )
    duplicate = intake.accept(event, DEVICE, CONNECTOR, source_path=r"J:\Wrong\different.mkv")
    assert duplicate["status"] == "duplicate"
    for kind in ["sessions", "progress"]:
        result = intake.page(kind, None, 50)["items"][0]
        assert result["title"] == "My title" and result["file_path"] == path
    intake.replay()
    assert intake.page("progress", None, 50)["items"][0]["file_path"] == path
    with db.engine.connect() as connection:
        for stored in connection.execute(select(PlaybackEventsRow)).all():
            assert "Synthetic" not in stored.payload_json and "file_path" not in stored.payload_json


@pytest.mark.parametrize(
    "path",
    [r"relative\file.mkv", r"\\server\share\file.mkv", "J:\\bad\nname", True, "J:\\bad\ud800"],
)
def test_invalid_private_path_rejected(setup, path):
    _, intake, _ = setup
    with pytest.raises(PlaybackError, match="invalid_source_path"):
        intake.accept(
            PlaybackEventV1.model_validate(EVENTS[0]), DEVICE, CONNECTOR, source_path=path
        )
    assert not intake.page("progress", None, 50)["items"]


@pytest.mark.parametrize(
    "label", ["", " ", "x" * 257, "bad\nname", "bad\u202ename", "bad\ud800", True]
)
def test_invalid_label_rejected_without_event_or_title_mutation(setup, label):
    _, intake, _ = setup
    with pytest.raises(PlaybackError, match="invalid_source_label"):
        accept(intake, 0, label)
    assert intake.page("sessions", None, 50)["items"] == []


def test_decoded_basename_only_and_control_characters_removed():
    assert (
        display_label("file:///C:/Private%20Folder/Synthetic%20Episode.mkv")
        == "Synthetic Episode.mkv"
    )
    assert display_label("file:///C:/Private/bad%0A%20name.mkv") == "bad name.mkv"
    assert len(display_label("file:///C:/Private/" + "a" * 300 + ".mkv")) == 256
