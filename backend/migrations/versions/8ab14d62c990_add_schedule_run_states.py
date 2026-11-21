"""Add scheduling run state and structured conflict classifications.

Revision ID: 8ab14d62c990
Revises: f4a1b2c3d4e5
Create Date: 2026-11-22
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "8ab14d62c990"
down_revision: Union[str, Sequence[str], None] = "f4a1b2c3d4e5"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "schedule_runs",
        sa.Column(
            "validation_status",
            sa.String(length=20),
            server_default="NOT_RUN",
            nullable=False,
        ),
    )
    op.add_column(
        "schedule_runs",
        sa.Column(
            "review_status",
            sa.String(length=30),
            server_default="NONE",
            nullable=False,
        ),
    )
    op.create_check_constraint(
        "chk_schedule_run_validation_status_valid",
        "schedule_runs",
        "validation_status IN ('NOT_RUN', 'VALID', 'INVALID')",
    )
    op.create_check_constraint(
        "chk_schedule_run_review_status_valid",
        "schedule_runs",
        "review_status IN ('NONE', 'DRAFT', 'SUBMITTED', 'APPROVED', "
        "'REJECTED', 'CHANGES_REQUESTED')",
    )
    op.add_column(
        "scheduling_conflicts",
        sa.Column("reason_code", sa.String(length=50), nullable=True),
    )
    op.add_column(
        "scheduling_conflicts",
        sa.Column("category", sa.String(length=80), nullable=True),
    )


def downgrade() -> None:
    op.drop_column("scheduling_conflicts", "category")
    op.drop_column("scheduling_conflicts", "reason_code")
    op.drop_constraint(
        "chk_schedule_run_review_status_valid",
        "schedule_runs",
        type_="check",
    )
    op.drop_constraint(
        "chk_schedule_run_validation_status_valid",
        "schedule_runs",
        type_="check",
    )
    op.drop_column("schedule_runs", "review_status")
    op.drop_column("schedule_runs", "validation_status")
