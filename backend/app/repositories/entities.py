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
from datetime import datetime
from typing import Sequence

from sqlalchemy import func, select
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

    def get_by_id(self, task_id: uuid.UUID) -> MaintenanceTask | None:
        return self.db.get(MaintenanceTask, task_id)

    def get_by_external_reference(self, external_reference: str) -> MaintenanceTask | None:
        stmt = select(MaintenanceTask).where(
            MaintenanceTask.external_reference == external_reference
        )
        return self.db.execute(stmt).scalars().first()

    def list_filtered(
        self,
        department_id: uuid.UUID | None = None,
        status: str | None = None,
        severity: str | None = None,
        section_id: uuid.UUID | None = None,
        asset_id: uuid.UUID | None = None,
        due_before: datetime | None = None,
        due_after: datetime | None = None,
        search: str | None = None,
        sort: str = "due_at",
        skip: int = 0,
        limit: int = 20,
    ) -> tuple[list[MaintenanceTask], int]:
        stmt = select(MaintenanceTask)
        if department_id:
            stmt = stmt.where(MaintenanceTask.department_id == department_id)
        if status:
            stmt = stmt.where(MaintenanceTask.status == status)
        if severity:
            stmt = stmt.where(MaintenanceTask.severity == severity)
        if section_id:
            stmt = stmt.where(MaintenanceTask.section_id == section_id)
        if asset_id:
            stmt = stmt.where(MaintenanceTask.asset_id == asset_id)
        if due_before:
            stmt = stmt.where(MaintenanceTask.due_at <= due_before)
        if due_after:
            stmt = stmt.where(MaintenanceTask.due_at >= due_after)
        if search:
            pattern = f"%{search}%"
            stmt = stmt.where(
                MaintenanceTask.task_code.ilike(pattern)
                | MaintenanceTask.title.ilike(pattern)
            )

        total = self.db.scalar(select(func.count()).select_from(stmt.subquery())) or 0
        sort_columns = {
            "due_at": MaintenanceTask.due_at,
            "severity": MaintenanceTask.severity,
            "reported_at": MaintenanceTask.reported_at,
        }
        sort_column = sort_columns.get(sort, MaintenanceTask.due_at)
        stmt = stmt.order_by(sort_column.asc().nulls_last()).offset(skip).limit(limit)
        items = list(self.db.execute(stmt).scalars().all())
        return items, total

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
