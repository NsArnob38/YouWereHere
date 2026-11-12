"""Initial local schema, including integrity and append-only triggers."""

import sqlite3
from pathlib import Path

from alembic import op

revision = "0001"
down_revision = None
branch_labels = None
depends_on = None


def upgrade():
    # Individual statements preserve the caller's BEGIN IMMEDIATE transaction.
    # sqlite3.executescript would implicitly commit and must not be used here.
    pending = ""
    for line in Path(__file__).with_suffix(".sql").read_text(encoding="utf-8").splitlines(True):
        if line.lstrip().startswith("--"):
            continue
        pending += line
        if sqlite3.complete_statement(pending):
            statement = pending.strip()
            if statement and not statement.upper().startswith("PRAGMA"):
                op.get_bind().exec_driver_sql(statement)
            pending = ""
    if pending.strip():
        raise RuntimeError("Incomplete frozen migration statement")


def downgrade():
    raise RuntimeError(
        "Destructive downgrade disabled; restore a verified backup into a new database"
    )
