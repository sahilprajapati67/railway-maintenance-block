"""Maintenance task, asset, import, and audit business logic."""

from __future__ import annotations

import re
import uuid
from datetime import datetime, timezone
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.connectors.simulated.smms_sim import SimulatedSmmsAdapter
from app.models.entities import (
    Asset,
    AuditLog,
    Department,
    MaintenanceTask,
    RailwaySection,
    Resource,
    User,
)


KNOWN_SKILLS = {
    "TRACK_INSPECTION",
    "TRACK_MAINTENANCE",
    "TRACK_TAMPING",
    "RAIL_WELDING",
    "BALLAST_TAMPING",
    "OHE_MAINTENANCE",
    "OHE_ISOLATION",
    "CANTILEVER_ADJUST",
    "SIGNAL_MAINTENANCE",
    "POINT_MACHINE_OVERHAUL",
    "AXLE_COUNTER_TEST",
    "BRIDGE_MAINTENANCE",
    "TRACK_CIRCUIT_MAINTENANCE",
    "STANDARD_TOOLKIT",
}

KNOWN_EQUIPMENT = {
    "STANDARD_TOOLKIT",
    "INSPECTION_KIT",
    "BALLAST_TAMPING_MACHINE",
    "TAMPING_MACHINE",
    "WELDING_KIT",
    "OHE_TOWER_WAGON",
    "INSULATOR_POWER_WASHER",
    "TEST_INSTRUMENT",
}

SEVERITIES = {"LOW", "MEDIUM", "HIGH", "CRITICAL"}
URGencies = {"ROUTINE", "SOON", "URGENT", "IMMEDIATE"}


class MaintenanceError(Exception):
    status_code = 400
    code = "VALIDATION_ERROR"
    message = "Maintenance request is invalid"

    def __init__(self, message: str | None = None, status_code: int | None = None, code: str | None = None):
        super().__init__(message or self.message)
        if message:
            self.message = message
        if status_code:
            self.status_code = status_code
        if code:
            self.code = code


def task_dict(task: MaintenanceTask) -> dict[str, Any]:
    return {
        "id": str(task.id),
        "task_code": task.task_code,
        "title": task.title,
        "description": task.description,
        "department_id": str(task.department_id),
        "asset_id": str(task.asset_id),
        "section_id": str(task.section_id),
        "defect_category": task.defect_category,
        "severity": task.severity,
        "urgency": task.urgency,
        "status": task.status,
        "estimated_duration_minutes": task.estimated_duration_minutes,
        "due_at": task.due_at.isoformat() if task.due_at else None,
        "reported_at": task.reported_at.isoformat() if task.reported_at else None,
        "required_skills": task.required_skills,
        "required_equipment": task.required_equipment,
        "compatible_group_key": task.compatible_group_key,
        "earliest_start_at": task.earliest_start_at.isoformat() if task.earliest_start_at else None,
        "latest_finish_at": task.latest_finish_at.isoformat() if task.latest_finish_at else None,
        "data_source_type": task.data_source_type,
        "external_reference": task.external_reference,
    }


class MaintenanceService:
    def __init__(self, db: Session) -> None:
        self.db = db

    def _audit(self, actor: User, action: str, entity_id: uuid.UUID, before: dict | None, after: dict | None) -> None:
        self.db.add(AuditLog(
            actor_user_id=actor.id,
            action=action,
            entity_type="MaintenanceTask",
            entity_id=entity_id,
            before_data=before,
            after_data=after,
        ))

    def _require_department(self, department_id: uuid.UUID) -> Department:
        department = self.db.get(Department, department_id)
        if department is None:
            raise MaintenanceError("Department not found", 404, "NOT_FOUND")
        return department

    def _require_asset_section(self, asset_id: uuid.UUID, section_id: uuid.UUID) -> Asset:
        asset = self.db.get(Asset, asset_id)
        if asset is None:
            raise MaintenanceError("Asset not found", 404, "NOT_FOUND")
        section = self.db.get(RailwaySection, section_id)
        if section is None:
            raise MaintenanceError("Section not found", 404, "NOT_FOUND")
        if asset.section_id != section_id:
            raise MaintenanceError("Asset does not belong to the given section")
        return asset

    def _authorize_department(self, actor: User, department_id: uuid.UUID) -> None:
        if actor.role in {"PLANNER", "ADMIN"}:
            return
        if actor.role == "DEPARTMENT_COORDINATOR":
            if actor.department_id != department_id:
                raise MaintenanceError(
                    "Department coordinator cannot access another department",
                    403,
                    "FORBIDDEN",
                )
            return
        raise MaintenanceError("Reviewer is read-only", 403, "FORBIDDEN")

    def _validate_values(
        self,
        *,
        duration: int,
        severity: str,
        urgency: str,
        reported_at: datetime,
        due_at: datetime | None,
        earliest: datetime | None,
        latest: datetime | None,
        skills: list[str] | None,
        equipment: list[str] | None,
    ) -> None:
        def comparable(value: datetime | None) -> datetime | None:
            if value is None:
                return None
            if value.tzinfo is None:
                return value.replace(tzinfo=timezone.utc)
            return value

        reported_at = comparable(reported_at)
        due_at = comparable(due_at)
        earliest = comparable(earliest)
        latest = comparable(latest)
        if duration <= 0 or duration > 1440:
            raise MaintenanceError("estimated_duration_minutes must be between 1 and 1440")
        if severity not in SEVERITIES:
            raise MaintenanceError("Invalid severity")
        if urgency not in URGencies:
            raise MaintenanceError("Invalid urgency")
        if due_at is not None and due_at <= reported_at:
            raise MaintenanceError("due_at must be after reported_at")
        if earliest is not None and latest is not None and earliest >= latest:
            raise MaintenanceError("earliest_start_at must be before latest_finish_at")
        if skills is not None and any(not isinstance(item, str) or item not in KNOWN_SKILLS for item in skills):
            raise MaintenanceError("required_skills contains an unknown value")
        if equipment is not None and any(not isinstance(item, str) or item not in KNOWN_EQUIPMENT for item in equipment):
            raise MaintenanceError("required_equipment contains an unknown value")

    def _next_task_code(self) -> str:
        codes = self.db.scalars(
            select(MaintenanceTask.task_code).where(MaintenanceTask.task_code.like("MT-%"))
        ).all()
        numbers = [
            int(match.group(1))
            for code in codes
            if (match := re.fullmatch(r"MT-(\d{6})", code))
        ]
        number = max(numbers, default=25) + 1
        while self.db.scalar(select(MaintenanceTask).where(MaintenanceTask.task_code == f"MT-{number:06d}")):
            number += 1
        return f"MT-{number:06d}"

    def list_tasks(self, **filters):
        from app.repositories.entities import MaintenanceTaskRepository
        repository = MaintenanceTaskRepository(self.db)
        page = filters.pop("page")
        page_size = filters.pop("page_size")
        sort = filters.pop("sort")
        items, total = repository.list_filtered(
            **filters,
            sort=sort,
            skip=(page - 1) * page_size,
            limit=page_size,
        )
        return items, total

    def create_task(self, actor: User, payload) -> MaintenanceTask:
        data = payload.model_dump()
        department_id = data["department_id"]
        self._authorize_department(actor, department_id)
        self._require_department(department_id)
        self._require_asset_section(data["asset_id"], data["section_id"])
        reported_at = data["reported_at"] or datetime.now(timezone.utc)
        self._validate_values(
            duration=data["estimated_duration_minutes"],
            severity=data["severity"],
            urgency=data["urgency"],
            reported_at=reported_at,
            due_at=data["due_at"],
            earliest=data["earliest_start_at"],
            latest=data["latest_finish_at"],
            skills=data["required_skills"],
            equipment=data["required_equipment"],
        )

        task = MaintenanceTask(
            task_code=self._next_task_code(),
            title=data["title"],
            description=data["description"],
            department_id=department_id,
            asset_id=data["asset_id"],
            section_id=data["section_id"],
            defect_category=data["defect_category"],
            severity=data["severity"],
            urgency=data["urgency"],
            status="OPEN",
            estimated_duration_minutes=data["estimated_duration_minutes"],
            due_at=data["due_at"],
            reported_at=reported_at,
            required_skills=data["required_skills"],
            required_equipment=data["required_equipment"],
            compatible_group_key=data["compatible_group_key"],
            earliest_start_at=data["earliest_start_at"],
            latest_finish_at=data["latest_finish_at"],
            data_source_type="MANUAL_DEMO",
        )
        self.db.add(task)
        self.db.flush()
        self._audit(actor, "MAINTENANCE_TASK_CREATED", task.id, None, task_dict(task))
        self.db.commit()
        self.db.refresh(task)
        return task

    def get_task(self, task_id: uuid.UUID) -> MaintenanceTask:
        task = self.db.get(MaintenanceTask, task_id)
        if task is None:
            raise MaintenanceError("Maintenance task not found", 404, "NOT_FOUND")
        return task

    def update_task(self, actor: User, task_id: uuid.UUID, payload) -> MaintenanceTask:
        task = self.get_task(task_id)
        self._authorize_department(actor, task.department_id)
        before = task_dict(task)
        data = payload.model_dump(exclude_unset=True)

        department_id = data.get("department_id", task.department_id)
        asset_id = data.get("asset_id", task.asset_id)
        section_id = data.get("section_id", task.section_id)
        self._authorize_department(actor, department_id)
        self._require_department(department_id)
        self._require_asset_section(asset_id, section_id)

        duration = data.get("estimated_duration_minutes", task.estimated_duration_minutes)
        severity = data.get("severity", task.severity)
        urgency = data.get("urgency", task.urgency)
        reported_at = data.get("reported_at", task.reported_at)
        due_at = data.get("due_at", task.due_at)
        earliest = data.get("earliest_start_at", task.earliest_start_at)
        latest = data.get("latest_finish_at", task.latest_finish_at)
        skills = data.get("required_skills", task.required_skills)
        equipment = data.get("required_equipment", task.required_equipment)
        self._validate_values(
            duration=duration,
            severity=severity,
            urgency=urgency,
            reported_at=reported_at,
            due_at=due_at,
            earliest=earliest,
            latest=latest,
            skills=skills,
            equipment=equipment,
        )

        for field, value in data.items():
            setattr(task, field, value)
        self.db.flush()
        after = task_dict(task)
        self._audit(actor, "MAINTENANCE_TASK_UPDATED", task.id, before, after)
        self.db.commit()
        self.db.refresh(task)
        return task

    def change_status(self, actor: User, task_id: uuid.UUID, new_status: str) -> MaintenanceTask:
        task = self.get_task(task_id)
        self._authorize_department(actor, task.department_id)

        allowed = {
            "OPEN": {"ASSESSED", "CANCELLED"},
            "ASSESSED": {"IN_PROGRESS", "CANCELLED"},
            "IN_PROGRESS": {"COMPLETED", "CANCELLED"},
            "COMPLETED": set(),
            "CANCELLED": set(),
            "SCHEDULED": set(),
        }
        if new_status not in allowed.get(task.status, set()):
            raise MaintenanceError(
                f"Invalid status transition {task.status} -> {new_status}",
                409,
                "CONFLICT",
            )
        before = task_dict(task)
        task.status = new_status
        self.db.flush()
        after = task_dict(task)
        self._audit(actor, "MAINTENANCE_TASK_STATUS_CHANGED", task.id, before, after)
        self.db.commit()
        self.db.refresh(task)
        return task

    def create_asset(self, actor: User, payload) -> Asset:
        if actor.role not in {"PLANNER", "ADMIN"}:
            raise MaintenanceError("Only planner or admin may create assets", 403, "FORBIDDEN")
        data = payload.model_dump()
        section = self.db.get(RailwaySection, data["section_id"])
        if section is None:
            raise MaintenanceError("Section not found", 404, "NOT_FOUND")
        if data["asset_type"] not in {
            "TRACK",
            "BRIDGE",
            "OHE",
            "SIGNAL",
            "TRACK_CIRCUIT",
            "COMMUNICATION",
        }:
            raise MaintenanceError("Invalid asset type")
        if data["criticality"] not in {"LOW", "MEDIUM", "HIGH", "CRITICAL"}:
            raise MaintenanceError("Invalid asset criticality")
        if data["condition_score"] is not None and not 0 <= data["condition_score"] <= 100:
            raise MaintenanceError("condition_score must be between 0 and 100")
        if self.db.scalar(select(Asset).where(Asset.asset_code == data["asset_code"])):
            raise MaintenanceError("Asset code already exists", 409, "CONFLICT")
        asset = Asset(
            asset_code=data["asset_code"],
            asset_type=data["asset_type"],
            name=data["name"],
            section_id=data["section_id"],
            station_id=data["station_id"],
            criticality=data["criticality"],
            condition_score=data["condition_score"],
            last_inspected_at=data["last_inspected_at"],
            data_source_type="MANUAL_DEMO",
        )
        self.db.add(asset)
        self.db.flush()
        self.db.add(AuditLog(
            actor_user_id=actor.id,
            action="ASSET_CREATED",
            entity_type="Asset",
            entity_id=asset.id,
            before_data=None,
            after_data={
                "asset_code": asset.asset_code,
                "asset_type": asset.asset_type,
                "name": asset.name,
                "section_id": str(asset.section_id),
                "data_source_type": asset.data_source_type,
            },
        ))
        self.db.commit()
        self.db.refresh(asset)
        return asset

    def import_smms(self, actor: User, corridor_id: uuid.UUID | None) -> dict[str, int]:
        if actor.role not in {"PLANNER", "ADMIN"}:
            raise MaintenanceError("Only planner or admin may import SMMS records", 403, "FORBIDDEN")
        if corridor_id is None:
            from app.models.entities import Corridor
            corridor = self.db.query(Corridor).filter(Corridor.code == "DEMO-CORRIDOR-01").first()
            if corridor is None:
                raise MaintenanceError("No demo corridor found", 404, "NOT_FOUND")
            corridor_id = corridor.id

        defects = SimulatedSmmsAdapter(db=self.db).fetch_maintenance_defects(str(corridor_id))
        created = 0
        skipped = 0
        for defect in defects:
            external_reference = f"SMMS-{defect.defect_id}"
            existing = self.db.scalar(
                select(MaintenanceTask).where(
                    MaintenanceTask.external_reference == external_reference
                )
            )
            if existing:
                skipped += 1
                continue

            source = self.db.get(MaintenanceTask, uuid.UUID(defect.defect_id))
            if source is None:
                skipped += 1
                continue
            task = MaintenanceTask(
                task_code=self._next_task_code(),
                title=source.title,
                description=source.description,
                department_id=source.department_id,
                asset_id=uuid.UUID(defect.asset_id),
                section_id=uuid.UUID(defect.section_id),
                defect_category=source.defect_category,
                severity=defect.severity,
                urgency=source.urgency,
                status="OPEN",
                estimated_duration_minutes=source.estimated_duration_minutes,
                due_at=source.due_at,
                reported_at=defect.reported_at,
                required_skills=source.required_skills,
                required_equipment=source.required_equipment,
                compatible_group_key=source.compatible_group_key,
                earliest_start_at=source.earliest_start_at,
                latest_finish_at=source.latest_finish_at,
                data_source_type="SIMULATED",
                external_reference=external_reference,
            )
            self.db.add(task)
            self.db.flush()
            self._audit(
                actor,
                "SMMS_IMPORT_CREATED",
                task.id,
                None,
                task_dict(task),
            )
            created += 1
        self.db.commit()
        return {"created": created, "skipped": skipped}

    def list_audit_logs(self, entity_type: str | None, entity_id: uuid.UUID | None, page: int, page_size: int):
        stmt = select(AuditLog)
        if entity_type:
            stmt = stmt.where(AuditLog.entity_type == entity_type)
        if entity_id:
            stmt = stmt.where(AuditLog.entity_id == entity_id)
        total = self.db.scalar(select(func.count()).select_from(stmt.subquery())) or 0
        stmt = stmt.order_by(AuditLog.created_at.desc()).offset((page - 1) * page_size).limit(page_size)
        return list(self.db.execute(stmt).scalars().all()), total
