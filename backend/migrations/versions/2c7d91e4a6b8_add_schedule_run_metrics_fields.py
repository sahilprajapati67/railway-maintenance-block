"""Add run total timing and provenance fields."""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "2c7d91e4a6b8"
down_revision: Union[str, Sequence[str], None] = "8ab14d62c990"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "schedule_runs",
        sa.Column("total_time_ms", sa.Integer(), nullable=True),
    )
    op.add_column(
        "schedule_runs",
        sa.Column(
            "data_source_type",
            sa.String(length=30),
            server_default="MIXED",
            nullable=False,
        ),
    )
    op.create_check_constraint(
        "chk_schedule_run_data_source_valid",
        "schedule_runs",
        "data_source_type IN ('SIMULATED', 'MANUAL_DEMO', 'DERIVED', 'MIXED')",
    )


def downgrade() -> None:
    op.drop_constraint(
        "chk_schedule_run_data_source_valid",
        "schedule_runs",
        type_="check",
    )
    op.drop_column("schedule_runs", "data_source_type")
    op.drop_column("schedule_runs", "total_time_ms")
