"""Add triage status metadata to scheduling conflicts."""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "d14c0f1a2b3c"
down_revision: Union[str, Sequence[str], None] = "2c7d91e4a6b8"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "scheduling_conflicts",
        sa.Column("status_comment", sa.Text(), nullable=True),
    )
    op.add_column(
        "scheduling_conflicts",
        sa.Column("status_updated_by", postgresql.UUID(as_uuid=True), nullable=True),
    )
    op.add_column(
        "scheduling_conflicts",
        sa.Column("status_updated_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.create_foreign_key(
        "fk_conflict_status_updated_by_user",
        "scheduling_conflicts",
        "users",
        ["status_updated_by"],
        ["id"],
        ondelete="SET NULL",
    )
    op.create_check_constraint(
        "chk_conflict_dismissed_comment",
        "scheduling_conflicts",
        "status <> 'DISMISSED' OR "
        "(status_comment IS NOT NULL AND length(btrim(status_comment)) > 0)",
    )


def downgrade() -> None:
    op.drop_constraint(
        "chk_conflict_dismissed_comment",
        "scheduling_conflicts",
        type_="check",
    )
    op.drop_constraint(
        "fk_conflict_status_updated_by_user",
        "scheduling_conflicts",
        type_="foreignkey",
    )
    op.drop_column("scheduling_conflicts", "status_updated_at")
    op.drop_column("scheduling_conflicts", "status_updated_by")
    op.drop_column("scheduling_conflicts", "status_comment")
