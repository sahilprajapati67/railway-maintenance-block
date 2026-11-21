"""
Shared base mixins and common field definitions for SQLAlchemy models.
Includes UUID primary key and standard provenance tracking fields.
"""

import uuid
from datetime import datetime, timezone

from sqlalchemy import CheckConstraint, DateTime, String
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column


def utc_now() -> datetime:
    """Return timezone-aware current UTC time."""
    return datetime.now(timezone.utc)


class UUIDPrimaryKeyMixin:
    """Provides a UUID v4 primary key column."""

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
    )


class TimestampMixin:
    """Provides created_at and updated_at with UTC timestamps."""

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=utc_now,
        nullable=False,
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=utc_now,
        onupdate=utc_now,
        nullable=False,
    )


class ProvenanceMixin:
    """
    Standard provenance tracking attributes.
    Every entity imported or generated must disclose its origin per 05_DATABASE_SCHEMA.
    """

    __table_args__ = (
        CheckConstraint(
            "data_source_type IN ('PUBLIC_REFERENCE', 'SIMULATED', 'MANUAL_DEMO', 'DERIVED')",
            name="chk_provenance_data_source_type",
        ),
    )

    data_source_type: Mapped[str] = mapped_column(
        String(30),
        default="SIMULATED",
        nullable=False,
    )  # PUBLIC_REFERENCE, SIMULATED, MANUAL_DEMO, DERIVED
    source_name: Mapped[str | None] = mapped_column(String(120), nullable=True)
    source_url: Mapped[str | None] = mapped_column(String(255), nullable=True)
    source_retrieved_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    dataset_version: Mapped[str | None] = mapped_column(String(50), nullable=True)
