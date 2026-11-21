"""
Repositories for Core Reference Entities:
- CorridorRepository
- StationRepository
- RailwaySectionRepository
- TrainRepository
"""

import uuid
from typing import Sequence

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.entities import Corridor, RailwaySection, Station, Train
from app.repositories.base import BaseRepository


class CorridorRepository(BaseRepository[Corridor]):
    def __init__(self, db: Session) -> None:
        super().__init__(Corridor, db)

    def get_by_code(self, code: str) -> Corridor | None:
        stmt = select(Corridor).where(Corridor.code == code)
        return self.db.execute(stmt).scalars().first()


class StationRepository(BaseRepository[Station]):
    def __init__(self, db: Session) -> None:
        super().__init__(Station, db)

    def get_by_code(self, code: str) -> Station | None:
        stmt = select(Station).where(Station.code == code)
        return self.db.execute(stmt).scalars().first()


class RailwaySectionRepository(BaseRepository[RailwaySection]):
    def __init__(self, db: Session) -> None:
        super().__init__(RailwaySection, db)

    def list_by_corridor(self, corridor_id: uuid.UUID) -> Sequence[RailwaySection]:
        stmt = select(RailwaySection).where(RailwaySection.corridor_id == corridor_id)
        return self.db.execute(stmt).scalars().all()


class TrainRepository(BaseRepository[Train]):
    def __init__(self, db: Session) -> None:
        super().__init__(Train, db)

    def get_by_number(self, train_number: str) -> Train | None:
        stmt = select(Train).where(Train.train_number == train_number)
        return self.db.execute(stmt).scalars().first()
