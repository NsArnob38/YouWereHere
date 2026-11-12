import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

from mediamark.connectors.simulation import simulate
from mediamark.core.service import LocalService
from mediamark.db.database import Database
from mediamark.ingestion.service import IntakeService

ROOT = Path(__file__).resolve().parents[3]


def test_simulation_cli_restarts_and_retries(tmp_path):
    command = [sys.executable, "-m", "mediamark.connectors.simulation", "--data-dir", str(tmp_path)]
    for expected_accepted, expected_duplicates in [(8, 0), (0, 8)]:
        result = subprocess.run(
            command, cwd=ROOT / "backend", capture_output=True, text=True, timeout=30, check=True
        )
        row = json.loads(result.stdout)
        assert row == {
            "events_submitted": 8,
            "accepted": expected_accepted,
            "duplicates": expected_duplicates,
            "position_ms": 754000,
            "active_time_ms": 4000,
            "state": "stopped",
        }


def test_refuse_unmarked_existing_data(tmp_path):
    with Database(tmp_path):
        pass
    original = (tmp_path / "mediamark.sqlite3").read_bytes()
    with pytest.raises(ValueError, match="empty_or_marked"):
        simulate(tmp_path)
    assert original == (tmp_path / "mediamark.sqlite3").read_bytes()


def test_playback_process_death_recovered_before_listener(tmp_path):
    env = os.environ.copy()
    env["PYTHONPATH"] = str(ROOT / "backend")
    code = "from mediamark.connectors.simulation import simulate; from pathlib import Path; import os,sys; simulate(Path(sys.argv[1]), interrupt_after=3); os._exit(0)"
    subprocess.run(
        [sys.executable, "-c", code, str(tmp_path)],
        env=env,
        check=True,
        timeout=30,
        capture_output=True,
    )
    with LocalService("a" * 64, "http://tauri.localhost", tmp_path):
        pass
    with Database(tmp_path) as db:
        intake = IntakeService(db.uow, lambda: "unused", lambda: "unused")
        row = intake.page("sessions", None, 50)["items"][0]
        assert (row["state"], row["position_ms"], row["active_time_ms"]) == (
            "interrupted",
            3000,
            3000,
        )
    # A new observation epoch works after recovery; no downtime is credited.
    row = simulate(tmp_path, run_id="after-restart")
    assert row["position_ms"] == 754000 and row["active_time_ms"] == 4000
