"""Persist approval submitter and deduplicate alerts."""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "e15f6a7b8c9d"
down_revision: Union[str, Sequence[str], None] = "d14c0f1a2b3c"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "schedule_runs",
        sa.Column("submitted_by", postgresql.UUID(as_uuid=True), nullable=True),
    )
    op.add_column(
        "schedule_runs",
        sa.Column("submitted_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.create_foreign_key(
        "fk_schedule_runs_submitted_by_user",
        "schedule_runs",
        "users",
        ["submitted_by"],
        ["id"],
        ondelete="SET NULL",
    )

    op.add_column(
        "alerts",
        sa.Column("message", sa.Text(), nullable=True),
    )
    op.add_column(
        "alerts",
        sa.Column("deduplication_key", sa.String(length=64), nullable=True),
    )
    op.execute(
        "UPDATE alerts SET message = COALESCE(payload->>'message', "
        "'Existing alert; inspect its SIMULATED or DERIVED payload')"
    )
    op.execute(
        "UPDATE alerts SET deduplication_key = "
        "'legacy-' || replace(id::text, '-', '')"
    )
    op.alter_column("alerts", "message", nullable=False)
    op.alter_column("alerts", "deduplication_key", nullable=False)
    op.create_unique_constraint(
        "uq_alerts_deduplication_key", "alerts", ["deduplication_key"]
    )


def downgrade() -> None:
    op.drop_constraint("uq_alerts_deduplication_key", "alerts", type_="unique")
    op.drop_column("alerts", "deduplication_key")
    op.drop_column("alerts", "message")
    op.drop_constraint(
        "fk_schedule_runs_submitted_by_user", "schedule_runs", type_="foreignkey"
    )
    op.drop_column("schedule_runs", "submitted_at")
    op.drop_column("schedule_runs", "submitted_by")
