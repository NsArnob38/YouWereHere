"""Opt-in source-development rehearsal. Never auto-run or expose as an HTTP route."""

import argparse
import json
from datetime import UTC, datetime
from pathlib import Path
from uuid import NAMESPACE_URL, uuid4, uuid5

from mediamark.db.database import Database, local_directory
from mediamark.ingestion.events import PlaybackEventV1
from mediamark.ingestion.service import IntakeService

MARKER = "MediaMark synthetic simulation only\n"


def simulate(root: Path, run_id: str = "reference", interrupt_after: int | None = None) -> dict:
    if not root.is_absolute() or root.is_symlink():
        raise ValueError("simulation_root_invalid")
    root = local_directory(root)
    if interrupt_after is not None and not 1 <= interrupt_after <= 8:
        raise ValueError("invalid_simulation_prefix")
    root.mkdir(parents=True, exist_ok=True)
    marker = root / "simulation-only.txt"
    if marker.is_symlink():
        raise ValueError("simulation_root_invalid")
    if not marker.exists():
        if any(root.iterdir()):
            raise ValueError("simulation_requires_empty_or_marked_root")
        with marker.open("x", encoding="utf-8", newline="\n") as handle:
            handle.write(MARKER)
    if marker.read_text("utf-8") != MARKER:
        raise ValueError("simulation_root_invalid")
    fixtures = (
        Path(__file__).resolve().parents[3]
        / "packages/event-contracts/fixtures/valid-sequence.json"
    )
    events = json.loads(fixtures.read_text("utf-8"))
    with Database(root) as database:
        intake = IntakeService(
            database.uow,
            lambda: datetime.now(UTC).isoformat(timespec="milliseconds").replace("+00:00", "Z"),
            lambda: str(uuid4()),
        )
        intake.recover()
        intake.provision(events[0]["device_id"], events[0]["connector_instance_id"], "simulation")
        results = []
        for event in events[:interrupt_after]:
            event |= {
                "session_id": str(uuid5(NAMESPACE_URL, f"mediamark:simulation:{run_id}:session")),
                "event_id": str(
                    uuid5(NAMESPACE_URL, f"mediamark:simulation:{run_id}:{event['sequence']}")
                ),
            }
            results.append(
                intake.accept(
                    PlaybackEventV1.model_validate(event),
                    event["device_id"],
                    event["connector_instance_id"],
                )
            )
        sessions = intake.page("sessions", None, 200)["items"]
        selected = next(
            row
            for row in sessions
            if row["id"] == str(uuid5(NAMESPACE_URL, f"mediamark:simulation:{run_id}:session"))
        )
        return {
            "events_submitted": len(results),
            "accepted": sum(r["status"] == "accepted" for r in results),
            "duplicates": sum(r["status"] == "duplicate" for r in results),
            "position_ms": selected["position_ms"],
            "active_time_ms": selected["active_time_ms"],
            "state": selected["state"],
        }


def main():
    parser = argparse.ArgumentParser(
        description="Seed synthetic playback in an isolated developer database."
    )
    parser.add_argument("--data-dir", type=Path, required=True)
    parser.add_argument("--run-id", default="reference")
    parser.add_argument("--interrupt-after", type=int, choices=range(1, 9))
    arguments = parser.parse_args()
    print(json.dumps(simulate(arguments.data_dir, arguments.run_id, arguments.interrupt_after)))


if __name__ == "__main__":
    main()
