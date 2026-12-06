"""Exercise the developer probe, real process deaths and root isolation at small scale."""

import json
import runpy
import subprocess
import sys
from pathlib import Path

import pytest

SCRIPTS = Path(__file__).resolve().parents[3] / "scripts"


@pytest.fixture
def probe(monkeypatch):
    monkeypatch.syspath_prepend(str(SCRIPTS))
    return runpy.run_path(str(SCRIPTS / "reliability_playback.py"))


def test_real_concurrent_probe_and_all_crash_stages_preserve_isolation(
    probe, tmp_path, monkeypatch
):
    untouched = tmp_path / "normal-app-data"
    untouched.mkdir()
    sentinel = untouched / "mediamark.sqlite3"
    sentinel.write_bytes(b"not a test database: never open or change")
    monkeypatch.setenv("MEDIAMARK_DATA_DIR", str(untouched))
    before = sentinel.read_bytes()
    result = probe["run"](100, (20,), 2.2, 20)
    assert sentinel.read_bytes() == before
    assert list(untouched.iterdir()) == [sentinel]
    profile = result["profiles"][0]
    assert profile["final_events"] == 100 + profile["workers"]["write"]["total_operations"]
    assert profile["duplicate_retries"] >= 1
    assert profile["full_replay_all_pages_equal"]
    assert profile["immutable_evidence_unchanged"]
    assert profile["integrity_and_foreign_keys_ok"]
    for name, metric in profile["workers"].items():
        assert metric["samples"] > 0 and metric["achieved_hz"] > 0
        assert metric["warmups"] == (0 if name == "retry_attempt" else 5)
    assert [row["stage"] for row in result["crashes"]] == list(probe["STAGES"])
    for row in result["crashes"]:
        assert row["warm_cache_at_termination"] and row["lease_released_after_kill"]
        assert row["bookmark_and_observed_time_preserved"] and row["full_replay_all_pages_equal"]
        assert row["retry"] == (
            "duplicate"
            if row["stage"] == "after_commit_before_ack"
            else "session_closed_requires_new_epoch"
        )
    # Evidence is intentionally aggregate-only; no temporary paths or event bodies.
    encoded = json.dumps(result)
    assert str(tmp_path) not in encoded and '"source_item_key"' not in encoded


@pytest.mark.parametrize(
    "change",
    [
        {"seconds": 0},
        {"seconds": 601},
        {"seconds": float("nan")},
        {"events": True},
        {"events": 1000001},
        {"session_sizes": ()},
        {"session_sizes": (200, 300, 400)},
        {"session_sizes": (1,)},
        {"crash_events": 50001},
    ],
)
def test_invalid_dimensions_rejected_before_fixture_creation(probe, change):
    with pytest.raises(ValueError, match="invalid_bounded_reliability_dimensions"):
        probe["run"](**change)


def test_private_crash_worker_rejects_unmarked_root_without_creating_database(tmp_path):
    result = subprocess.run(
        [sys.executable, str(SCRIPTS / "reliability_playback.py"), "--crash-worker"],
        input=json.dumps({"root": str(tmp_path), "nonce": "0" * 32, "stage": "after_flush"}),
        text=True,
        capture_output=True,
        timeout=15,
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
    )
    assert result.returncode != 0
    assert "unowned_fixture" in result.stderr
    assert not list(tmp_path.iterdir())
