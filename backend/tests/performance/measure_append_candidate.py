"""Explicit in-memory prototype timing; not a database or application benchmark."""

import json
import math
import platform
import time

from append_candidate import AppendCandidate
from test_append_candidate import row

from mediamark.projection.reducer import reduce_session


def measure():
    rows = [
        row(i, "snapshot" if i == 0 else "heartbeat", position=i * 200, monotonic=i * 200)
        for i in range(10000)
    ]
    candidate = AppendCandidate.load(rows)
    full, step = [], []
    for index in range(35):
        current = row(
            10000 + index, position=(10000 + index) * 200, monotonic=(10000 + index) * 200
        )
        started = time.perf_counter_ns()
        updated = candidate.append(current)
        step_ns = time.perf_counter_ns() - started
        observations = rows + [current]
        started = time.perf_counter_ns()
        reference = reduce_session(observations)
        full_ns = time.perf_counter_ns() - started
        assert updated.projection == reference
        rows.append(current)
        candidate = updated
        if index >= 5:
            full.append(full_ns / 1000)
            step.append(step_ns / 1000)

    def summary(values):
        ordered = sorted(values)
        return {
            "samples": len(values),
            "p95_us": round(ordered[math.ceil(0.95 * len(values)) - 1], 3),
            "max_us": round(ordered[-1], 3),
        }

    return {
        "kind": "test-only pure reduction timing",
        "python": platform.python_version(),
        "platform": platform.platform(),
        "initial_observations": 10000,
        "warmups": 5,
        "full_replay": summary(full),
        "candidate_append": summary(step),
        "paired_projections_equal": True,
        "retained_prior_observations": 1,
        "database_runtime_integration": False,
        "nfr_005_application_gate_closed": False,
    }


if __name__ == "__main__":
    print(json.dumps(measure(), indent=2))
