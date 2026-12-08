"""Synthetic command, filesystem, authorization and control-cancellation boundaries."""

import asyncio
import logging
import threading
from dataclasses import replace
from uuid import uuid4

import httpx
import pytest

from mediamark.api.app import create_app
from mediamark.api.security import Credential, SecurityPolicy
from mediamark.connectors.vlc.listener import VlcError
from mediamark.connectors.vlc.resume import VlcResume, launch_vlc, local_uri
from mediamark.connectors.vlc.transport import Observation, VlcTransport, asset_key
from mediamark.db.database import Database
from mediamark.domain.playback import PlaybackError
from mediamark.ingestion.events import PlaybackEventV1
from mediamark.ingestion.ports import ResumeTarget
from mediamark.ingestion.service import IntakeService


class Player:
    def __init__(self, key="other"):
        self.key, self.state, self.position, self.pid = key, "playing", 0, 42
        self.commands = []
        self.seek_works = True

    def read(self):
        return Observation(self.state, self.key, "1", self.position, 120000, process_id=self.pid)

    def command(self, name, pid, **parameters):
        assert pid == self.pid
        self.commands.append((name, parameters))
        if name == "in_play":
            self.key = asset_key(parameters["input"])
        elif name == "pl_forcepause":
            self.state = "paused"
        elif name == "seek" and self.seek_works:
            self.position = int(parameters["val"]) * 1000
        elif name == "pl_forceresume":
            self.state = "playing"


@pytest.fixture
def target(tmp_path):
    file = tmp_path / "Synthetic & space + \u00e9.wav"
    file.write_bytes(b"synthetic")
    return ResumeTarget("device", "vlc", asset_key(file.as_uri()), str(file), 23001)


def test_local_path_missing_directory_identity_and_no_network(target, tmp_path):
    uri = local_uri(target)
    assert "%26" in uri and "%2B" in uri and "%C3%A9" in uri
    with pytest.raises(PlaybackError, match="resume_path_unavailable"):
        local_uri(replace(target, source_key="wrong"))
    for path in [
        r"\\server\share\file.mkv",
        r"C:\media\file:stream",
        r"C:\media\CON.mkv",
        "relative.mkv",
    ]:
        with pytest.raises(PlaybackError, match="resume_path_unavailable"):
            local_uri(replace(target, file_path=path))
    missing = tmp_path / "missing.wav"
    with pytest.raises(PlaybackError, match="resume_file_missing"):
        local_uri(replace(target, file_path=str(missing), source_key=asset_key(missing.as_uri())))
    with pytest.raises(PlaybackError, match="resume_file_missing"):
        local_uri(replace(target, file_path=str(tmp_path), source_key=asset_key(tmp_path.as_uri())))


def test_open_seek_verify_then_play_without_millisecond_unit_bug(target):
    player = Player()
    result = VlcResume().run(player, target, local_uri(target), threading.Event())
    assert result == {"status": "resumed", "verified_position_ms": 23000}
    assert [name for name, _ in player.commands] == [
        "in_play",
        "pl_forcepause",
        "seek",
        "pl_forceresume",
    ]
    assert player.commands[2][1] == {"val": "23"}


def test_same_file_is_not_reenqueued_and_failure_never_claims_resume(target):
    player = Player(target.source_key)
    player.seek_works = False
    with pytest.raises(VlcError, match="resume_unverified"):
        VlcResume(timeout=0.02, interval=0.001).run(
            player, target, local_uri(target), threading.Event()
        )
    assert "in_play" not in [name for name, _ in player.commands]
    assert "pl_forceresume" not in [name for name, _ in player.commands]


def test_resume_rejects_position_reset_after_playback_restarts(target):
    player = Player(target.source_key)
    original = player.command

    def command(name, pid, **parameters):
        original(name, pid, **parameters)
        if name == "pl_forceresume":
            player.position = 0

    player.command = command
    with pytest.raises(VlcError, match="resume_unverified"):
        VlcResume(timeout=0.02, interval=0.001).run(
            player, target, local_uri(target), threading.Event()
        )


def test_disabled_control_cancellation_never_sends_commands(target):
    stopped = threading.Event()
    stopped.set()
    player = Player()
    with pytest.raises(VlcError, match="resume_cancelled"):
        VlcResume().run(player, target, local_uri(target), stopped)
    assert not player.commands


def test_cancellation_during_seek_does_not_force_play(target):
    stopped = threading.Event()
    player = Player(target.source_key)
    original = player.command

    def command(name, pid, **parameters):
        original(name, pid, **parameters)
        if name == "seek":
            stopped.set()

    player.command = command
    with pytest.raises(VlcError, match="resume_cancelled"):
        VlcResume().run(player, target, local_uri(target), stopped)
    assert "pl_forceresume" not in [name for name, _ in player.commands]


def test_launcher_uses_only_installed_executable_and_explicit_breakaway(tmp_path, monkeypatch):
    import subprocess

    executable = tmp_path / "VideoLAN/VLC/vlc.exe"
    executable.parent.mkdir(parents=True)
    executable.write_bytes(b"synthetic, never executed")
    monkeypatch.setenv("ProgramFiles", str(tmp_path))
    calls = []
    monkeypatch.setattr(subprocess, "Popen", lambda args, **kwargs: calls.append((args, kwargs)))
    launch_vlc()
    assert calls[0][0] == [str(executable)]
    assert calls[0][1]["creationflags"] & subprocess.CREATE_BREAKAWAY_FROM_JOB


def test_out_of_range_and_owner_failure_do_not_report_success(target):
    player = Player(target.source_key)
    with pytest.raises(VlcError, match="resume_position_out_of_range"):
        VlcResume().run(
            player, replace(target, position_ms=120000), local_uri(target), threading.Event()
        )
    assert "seek" not in [name for name, _ in player.commands]

    def wrong_owner():
        raise VlcError("wrong_endpoint_owner")

    player.read = wrong_owner
    launched = []
    with pytest.raises(VlcError, match="wrong_endpoint_owner"):
        VlcResume().run(
            player, target, local_uri(target), threading.Event(), lambda: launched.append(1)
        )
    assert not launched


def test_control_http_checks_pid_and_redacts_private_query(caplog):
    calls = []
    player = VlcTransport(
        8080,
        "synthetic-secret",
        guard=lambda _: 42,
        transport=httpx.MockTransport(
            lambda request: calls.append(request) or httpx.Response(200, json={})
        ),
    )
    try:
        with pytest.raises(VlcError, match="player_changed"):
            player.command("seek", 99, val="23")
        assert not calls
        with caplog.at_level(logging.INFO, logger="httpx"):
            player.command("in_play", 42, input="file:///C:/Private/synthetic.wav")
        assert "Private" not in caplog.text and "synthetic-secret" not in caplog.text
        assert calls[0].url.params["input"] == "file:///C:/Private/synthetic.wav"
    finally:
        player.close()


def test_resume_http_requires_control_scope_no_paths_and_no_query(tmp_path):
    class Connection:
        calls = []

        def resume(self, target):
            self.calls.append(target)
            return {"status": "resumed", "verified_position_ms": target.position_ms}

        def status(self):
            return {}

    import json
    from pathlib import Path

    event = json.loads(
        (
            Path(__file__).resolve().parents[3]
            / "packages/event-contracts/fixtures/valid-sequence.json"
        ).read_text("utf-8")
    )[0]
    session = event["session_id"]

    async def run():
        with Database(tmp_path) as db:
            intake = IntakeService(db.uow, lambda: "2026-10-30T00:00:00.000Z", lambda: str(uuid4()))
            intake.provision(event["device_id"], event["connector_instance_id"], "simulation")
            intake.accept(
                PlaybackEventV1.model_validate(event),
                event["device_id"],
                event["connector_instance_id"],
            )
            connection = Connection()
            for scopes in [frozenset({"media:read"}), frozenset({"playback:control"})]:
                app = create_app(
                    SecurityPolicy(43123, "http://tauri.localhost", Credential("a" * 64, scopes)),
                    intake=intake,
                    connection=connection,
                )
                async with httpx.AsyncClient(
                    transport=httpx.ASGITransport(app=app, client=("127.0.0.1", 1)),
                    base_url="http://127.0.0.1:43123",
                    headers={"Authorization": "Bearer " + "a" * 64},
                ) as client:
                    path = f"/api/v1/sessions/{session}/resume"
                    result = await client.post(path)
                    assert result.status_code == (200 if "playback:control" in scopes else 403)
                    if "playback:control" in scopes:
                        assert (
                            await client.post(path, json={"path": "private"})
                        ).status_code == 422
                        assert (await client.post(path + "?path=private")).status_code == 422
                        assert (
                            await client.post(f"/api/v1/sessions/{uuid4()}/resume")
                        ).status_code == 404
                        response = await client.options(
                            path,
                            headers={
                                "Origin": "http://tauri.localhost",
                                "Access-Control-Request-Method": "POST",
                                "Access-Control-Request-Headers": "authorization",
                            },
                        )
                        assert response.status_code == 204
            assert len(connection.calls) == 1

    asyncio.run(run())
