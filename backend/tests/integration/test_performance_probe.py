"""Validate probe isolation and fixture correctness, not wall-clock thresholds."""

import runpy
from pathlib import Path

import pytest

PROBE = runpy.run_path(str(Path(__file__).resolve().parents[3] / "scripts/benchmark_playback.py"))


def test_probe_ignores_normal_data_override_and_checks_synthetic_fixture(tmp_path, monkeypatch):
    untouched = tmp_path / "not-the-benchmark"
    monkeypatch.setenv("MEDIAMARK_DATA_DIR", str(untouched))
    result = PROBE["run"](100, 20, 5, paced=False)
    assert not untouched.exists()
    assert result["seeded_events"] == 100
    assert result["events_per_session"] == 20
    assert result["requested_write_hz"] is None
    assert all(value["samples"] == 5 for value in result["measurements"].values())


def test_probe_rejects_unbounded_work():
    with pytest.raises(ValueError):
        PROBE["run"](1000001, 20, 5, paced=False)
