"""
Repositories for:
- RouteRepository & RouteEdgeRepository
- DepartmentRepository
- ResourceRepository & ResourceAvailabilityRepository
- MaintenanceTaskRepository
- AssetRepository
- UserRepository
"""

import uuid
from typing import Sequence

from sqlalchemy import select
from sqlalchemy.orm import Session, joinedload

from app.models.entities import (
    Asset,
    Department,
    MaintenanceTask,
    Resource,
    ResourceAvailability,
    Route,
    RouteEdge,
    User,
)
from app.repositories.base import BaseRepository


class RouteRepository(BaseRepository[Route]):
    def __init__(self, db: Session) -> None:
        super().__init__(Route, db)

    def get_by_code(self, code: str) -> Route | None:
        stmt = select(Route).where(Route.code == code)
        return self.db.execute(stmt).scalars().first()

    def get_with_stops_and_edges(self, route_id: uuid.UUID) -> Route | None:
        stmt = (
            select(Route)
            .options(joinedload(Route.stops), joinedload(Route.edges))
            .where(Route.id == route_id)
        )
        return self.db.execute(stmt).scalars().unique().first()


class RouteEdgeRepository(BaseRepository[RouteEdge]):
    def __init__(self, db: Session) -> None:
        super().__init__(RouteEdge, db)

    def list_by_route(self, route_id: uuid.UUID) -> Sequence[RouteEdge]:
        stmt = (
            select(RouteEdge)
            .where(RouteEdge.route_id == route_id)
            .order_by(RouteEdge.sequence_no)
        )
        return self.db.execute(stmt).scalars().all()


class DepartmentRepository(BaseRepository[Department]):
    def __init__(self, db: Session) -> None:
        super().__init__(Department, db)

    def get_by_code(self, code: str) -> Department | None:
        stmt = select(Department).where(Department.code == code)
        return self.db.execute(stmt).scalars().first()


class ResourceRepository(BaseRepository[Resource]):
    def __init__(self, db: Session) -> None:
        super().__init__(Resource, db)

    def get_by_code(self, resource_code: str) -> Resource | None:
        stmt = select(Resource).where(Resource.resource_code == resource_code)
        return self.db.execute(stmt).scalars().first()

    def list_by_department(self, department_id: uuid.UUID) -> Sequence[Resource]:
        stmt = select(Resource).where(Resource.department_id == department_id)
        return self.db.execute(stmt).scalars().all()


class ResourceAvailabilityRepository(BaseRepository[ResourceAvailability]):
    def __init__(self, db: Session) -> None:
        super().__init__(ResourceAvailability, db)

    def list_by_resource(self, resource_id: uuid.UUID) -> Sequence[ResourceAvailability]:
        stmt = (
            select(ResourceAvailability)
            .where(ResourceAvailability.resource_id == resource_id)
            .order_by(ResourceAvailability.available_from)
        )
        return self.db.execute(stmt).scalars().all()


class MaintenanceTaskRepository(BaseRepository[MaintenanceTask]):
    def __init__(self, db: Session) -> None:
        super().__init__(MaintenanceTask, db)

    def get_by_code(self, task_code: str) -> MaintenanceTask | None:
        stmt = select(MaintenanceTask).where(MaintenanceTask.task_code == task_code)
        return self.db.execute(stmt).scalars().first()

    def list_filtered(
        self,
        department_id: uuid.UUID | None = None,
        section_id: uuid.UUID | None = None,
        status: str | None = None,
        skip: int = 0,
        limit: int = 50,
    ) -> Sequence[MaintenanceTask]:
        stmt = select(MaintenanceTask)
        if department_id:
            stmt = stmt.where(MaintenanceTask.department_id == department_id)
        if section_id:
            stmt = stmt.where(MaintenanceTask.section_id == section_id)
        if status:
            stmt = stmt.where(MaintenanceTask.status == status)
        stmt = stmt.offset(skip).limit(limit)
        return self.db.execute(stmt).scalars().all()


class AssetRepository(BaseRepository[Asset]):
    def __init__(self, db: Session) -> None:
        super().__init__(Asset, db)

    def get_by_code(self, asset_code: str) -> Asset | None:
        stmt = select(Asset).where(Asset.asset_code == asset_code)
        return self.db.execute(stmt).scalars().first()

    def list_by_section(self, section_id: uuid.UUID) -> Sequence[Asset]:
        stmt = select(Asset).where(Asset.section_id == section_id)
        return self.db.execute(stmt).scalars().all()


class UserRepository(BaseRepository[User]):
    def __init__(self, db: Session) -> None:
        super().__init__(User, db)

    def get_by_email(self, email: str) -> User | None:
        stmt = select(User).where(User.email == email)
        return self.db.execute(stmt).scalars().first()
