"""Store optional observed YouTube labels alongside each source asset."""

from pathlib import Path

from alembic import op

revision = "0002"
down_revision = "0001"
branch_labels = None
depends_on = None


def upgrade():
    for statement in Path(__file__).with_suffix(".sql").read_text(encoding="utf-8").splitlines():
        op.get_bind().exec_driver_sql(statement)


def downgrade():
    raise RuntimeError("Destructive downgrade disabled; restore a verified backup into a new database")
