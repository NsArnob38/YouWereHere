"""Validate Phase 1 design artifacts; does not implement playback behavior.

Requires jsonschema with format checking. Uses a disposable in-memory SQLite DB.
Run from any directory: python scripts/validate_phase1.py
"""

from __future__ import annotations

import json
import re
import sqlite3
from datetime import datetime
from pathlib import Path
from urllib.parse import unquote

from jsonschema import Draft202012Validator, FormatChecker

ROOT = Path(__file__).resolve().parents[1]
CHECKS = 0


def check(condition: bool, message: str) -> None:
    global CHECKS
    if not condition:
        raise AssertionError(message)
    CHECKS += 1


def validate_contract() -> None:
    base = ROOT / "packages/event-contracts"
    schema = json.loads((base / "playback-event.v1.schema.json").read_text("utf-8"))
    Draft202012Validator.check_schema(schema)
    formats = FormatChecker()

    @formats.checks("date-time", raises=ValueError)
    def real_utc_date(value: object) -> bool:
        # jsonschema's optional RFC3339 dependency may be absent; never skip dates.
        if not isinstance(value, str):
            return True  # type validation handles nonstrings
        datetime.strptime(value, "%Y-%m-%dT%H:%M:%S.%fZ")
        return True

    validator = Draft202012Validator(schema, format_checker=formats)
    valid = json.loads((base / "fixtures/valid-sequence.json").read_text("utf-8"))
    invalid = json.loads((base / "fixtures/invalid-events.json").read_text("utf-8"))
    check(len(valid) == 8, "Expected eight reference observations")
    for event in valid:
        check(not list(validator.iter_errors(event)), f"Invalid reference event {event['sequence']}")
    for case in invalid:
        check(bool(list(validator.iter_errors(case["event"]))), f"Accepted invalid case {case['name']}")
    terminal = valid[-1] | {
        "event_type": "end", "reason": "natural_end", "end_evidence": "player_signal"
    }
    check(not list(validator.iter_errors(terminal)), "Explicit end should validate")
    unknown = valid[0] | {"position_ms": None, "duration_ms": None}
    check(not list(validator.iter_errors(unknown)), "Unknown position/duration should validate")
    print(f"Contract: schema valid; {len(valid)} reference, {len(invalid)} invalid, 2 edge cases checked")


def validate_database() -> None:
    db = sqlite3.connect(":memory:")
    db.executescript((ROOT / "docs/architecture/schema.sql").read_text("utf-8"))
    check(db.execute("PRAGMA foreign_keys").fetchone()[0] == 1, "FK enforcement off")

    def reject(sql: str, args: tuple = ()) -> None:
        try:
            db.execute(sql, args)
        except sqlite3.IntegrityError:
            check(True, "Expected integrity rejection")
        else:
            raise AssertionError(f"Expected integrity rejection: {sql}")

    db.execute("INSERT INTO devices VALUES ('d','Synthetic device','windows',NULL)")
    db.execute("INSERT INTO devices VALUES ('d2','Other synthetic device','windows',NULL)")
    db.execute("INSERT INTO connector_instances VALUES ('c','d','simulation',1)")
    db.execute("INSERT INTO connector_instances VALUES ('c2','d2','simulation',1)")
    now = "2026-10-27T10:00:00.000Z"
    db.execute("INSERT INTO media_items VALUES ('series','series','Synthetic series',NULL,NULL,NULL,?,?)", (now, now))
    db.execute("INSERT INTO media_items VALUES ('movie','movie','Synthetic movie',NULL,NULL,NULL,?,?)", (now, now))
    playable_sql = """INSERT INTO playable_items
        (id,kind,parent_media_id,display_title,season_number,episode_number,identity_status,created_at)
        VALUES (?,?,?,?,?,?,?,?)"""
    db.execute(playable_sql, ("p", "episode", "series", "Episode 1", 1, 1, "confirmed", now))
    reject(playable_sql, ("p2", "episode", "series", "Duplicate", 1, 1, "confirmed", now))
    reject(playable_sql, ("p3", "episode", "movie", "Wrong parent", 1, 2, "confirmed", now))
    reject(playable_sql, ("p4", "episode", None, "Missing parent", 1, 2, "confirmed", now))
    reject(playable_sql, ("p5", "episode", "series", "Missing numbering", None, 2, "confirmed", now))
    reject("UPDATE media_items SET kind='movie' WHERE id='series'")
    reject("UPDATE playable_items SET parent_media_id='movie' WHERE id='p'")
    db.execute("INSERT INTO source_assets VALUES ('a','d','c','simulation','synthetic-001','p',NULL,NULL)")
    reject("INSERT INTO source_assets VALUES ('a2','d','c','simulation','synthetic-001','p',NULL,NULL)")
    reject("INSERT INTO source_assets VALUES ('a3','d','c2','simulation','synthetic-003','p',NULL,NULL)")
    reject("INSERT INTO source_assets VALUES ('a4','d','c','vlc','synthetic-004','p',NULL,NULL)")
    session_sql = """INSERT INTO playback_sessions
        (id,device_id,connector_instance_id,source_asset_id,state,first_ingest_ordinal)
        VALUES (?,?,?,?,?,?)"""
    db.execute(session_sql, ("s", "d", "c", "a", "playing", 1))
    reject(session_sql, ("bad", "d2", "c2", "a", "playing", 2))
    event_sql = """INSERT INTO playback_events
        (event_id,schema_version,session_id,sequence,event_type,occurred_at,received_at,
         observed_monotonic_ms,position_ms,duration_ms,payload_json,canonical_hash)
        VALUES (?,1,'s',?,'snapshot',?,?,0,0,NULL,?,?)"""
    db.execute(event_sql, ("e", 0, now, now, "{}", "a" * 64))
    reject(event_sql, ("e", 1, now, now, "{}", "b" * 64))
    reject(event_sql, ("e2", 0, now, now, "{}", "b" * 64))
    reject(event_sql, ("e3", 1, now, now, "invalid json", "b" * 64))
    reject("UPDATE playback_events SET position_ms=1 WHERE event_id='e'")
    reject("DELETE FROM playback_events WHERE event_id='e'")
    progress_sql = "INSERT INTO media_progress VALUES ('p',?,?,0,0,'s',?,1)"
    db.execute(progress_sql, ("d", 754000, now))
    reject(progress_sql, ("d", 754000, now))
    reject(progress_sql, ("d2", 754000, now))
    reject("UPDATE media_progress SET position_ms=-1")
    reject("INSERT INTO media_progress VALUES ('p',NULL,0,0,0,'s',?,1)", (now,))
    db.commit()
    # Prove transaction rollback preserves immutable accepted rows.
    db.execute("BEGIN")
    db.execute(event_sql, ("rolled-back", 1, now, now, "{}", "c" * 64))
    db.rollback()
    check(db.execute("SELECT COUNT(*) FROM playback_events").fetchone()[0] == 1, "Rollback leaked event")
    check(not db.execute("PRAGMA foreign_key_check").fetchall(), "Foreign-key violations")
    check(db.execute("PRAGMA integrity_check").fetchone()[0] == "ok", "Integrity failure")
    table_count = db.execute("SELECT COUNT(*) FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'").fetchone()[0]
    check(table_count == 12, f"Unexpected table count {table_count}")
    db.close()
    print(f"SQLite {sqlite3.sqlite_version}: {table_count} tables; constraints, immutability, rollback and integrity checked")


def validate_links_and_diagram_inventory() -> None:
    count = 0
    for path in ROOT.rglob("*.md"):
        if any(part in {".git", "node_modules", ".venv", "runtime", "dist", "target"} for part in path.parts):
            continue
        for match in re.finditer(r"\[[^\]]*\]\(([^)]+)\)", path.read_text("utf-8")):
            target = match.group(1).split("#", 1)[0]
            if not target or re.match(r"^[a-z]+:", target):
                continue
            resolved = (path.parent / unquote(target)).resolve()
            check(resolved.exists(), f"Broken link in {path.relative_to(ROOT)}: {target}")
            count += 1
    diagrams = list((ROOT / "docs/architecture/diagrams").glob("*.mmd"))
    check(len(diagrams) == 6, "Expected six Mermaid sources")
    print(f"Documentation: {count} local link targets and {len(diagrams)} diagram files checked (not Mermaid syntax)")


if __name__ == "__main__":
    validate_contract()
    validate_database()
    validate_links_and_diagram_inventory()
    print(f"PASS: {CHECKS} artifact checks. Application behavior is not validated by this script.")
