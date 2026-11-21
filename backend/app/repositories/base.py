"""
Generic Base Repository providing standard CRUD patterns for SQLAlchemy models.
"""

import uuid
from typing import Generic, Sequence, TypeVar

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.database import Base

ModelType = TypeVar("ModelType", bound=Base)


class BaseRepository(Generic[ModelType]):
    """Generic base repository for standard database operations."""

    def __init__(self, model: type[ModelType], db: Session) -> None:
        self.model = model
        self.db = db

    def get_by_id(self, id_: uuid.UUID) -> ModelType | None:
        """Fetch a single record by primary key UUID."""
        return self.db.get(self.model, id_)

    def list_all(self, skip: int = 0, limit: int = 100) -> Sequence[ModelType]:
        """Fetch records with pagination."""
        stmt = select(self.model).offset(skip).limit(limit)
        return self.db.execute(stmt).scalars().all()

    def create(self, entity: ModelType) -> ModelType:
        """Add and commit a new entity."""
        self.db.add(entity)
        self.db.commit()
        self.db.refresh(entity)
        return entity

    def update(self, entity: ModelType) -> ModelType:
        """Update and commit an existing entity."""
        self.db.commit()
        self.db.refresh(entity)
        return entity

    def delete(self, entity: ModelType) -> None:
        """Delete an entity from the database."""
        self.db.delete(entity)
        self.db.commit()
