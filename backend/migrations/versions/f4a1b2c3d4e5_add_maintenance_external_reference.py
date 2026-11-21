"""add maintenance external reference

Revision ID: f4a1b2c3d4e5
Revises: e76fd6f4e5b9
Create Date: 2026-11-21
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "f4a1b2c3d4e5"
down_revision: Union[str, Sequence[str], None] = "e76fd6f4e5b9"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "maintenance_tasks",
        sa.Column("external_reference", sa.String(length=100), nullable=True),
    )
    op.create_unique_constraint(
        "uq_maintenance_tasks_external_reference",
        "maintenance_tasks",
        ["external_reference"],
    )


def downgrade() -> None:
    op.drop_constraint(
        "uq_maintenance_tasks_external_reference",
        "maintenance_tasks",
        type_="unique",
    )
    op.drop_column("maintenance_tasks", "external_reference")
