"""Thin maintenance REST routers."""

import uuid
from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.auth import get_current_user
from app.core.database import get_db
from app.models.entities import Asset, AuditLog, Department, Resource, User
from app.schemas.schemas import (
    AssetCreate,
    AssetResponse,
    AuditLogResponse,
    DepartmentResponse,
    MaintenanceStatusUpdate,
    MaintenanceTaskCreate,
    MaintenanceTaskResponse,
    MaintenanceTaskUpdate,
    PaginatedResponse,
    ResourceResponse,
)
from app.services.maintenance_service import MaintenanceError, MaintenanceService

router = APIRouter()


def _raise(service_error: MaintenanceError) -> None:
    raise HTTPException(
        status_code=service_error.status_code,
        detail={
            "error": {
                "code": service_error.code,
                "message": str(service_error),
                "details": [],
            }
        },
    )


@router.get("/maintenance/tasks", response_model=PaginatedResponse[MaintenanceTaskResponse])
def list_tasks(
    department_id: uuid.UUID | None = None,
    status: str | None = None,
    severity: str | None = None,
    section_id: uuid.UUID | None = None,
    asset_id: uuid.UUID | None = None,
    due_before: datetime | None = None,
    due_after: datetime | None = None,
    search: str | None = None,
    sort: str = "due_at",
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    db: Session = Depends(get_db),
    _user: User = Depends(get_current_user),
):
    if sort not in {"due_at", "severity", "reported_at"}:
        raise HTTPException(
            status_code=422,
            detail={"error": {"code": "VALIDATION_ERROR", "message": "Invalid sort field", "details": []}},
        )
    service = MaintenanceService(db)
    items, total = service.list_tasks(
        department_id=department_id,
        status=status,
        severity=severity,
        section_id=section_id,
        asset_id=asset_id,
        due_before=due_before,
        due_after=due_after,
        search=search,
        sort=sort,
        page=page,
        page_size=page_size,
    )
    return PaginatedResponse(
        items=[MaintenanceTaskResponse.model_validate(item) for item in items],
        page=page,
        page_size=page_size,
        total=total,
    )


@router.post("/maintenance/tasks", response_model=MaintenanceTaskResponse, status_code=201)
def create_task(
    payload: MaintenanceTaskCreate,
    db: Session = Depends(get_db),
    actor: User = Depends(get_current_user),
):
    try:
        return MaintenanceTaskResponse.model_validate(
            MaintenanceService(db).create_task(actor, payload)
        )
    except MaintenanceError as exc:
        _raise(exc)


@router.get("/maintenance/tasks/{task_id}", response_model=MaintenanceTaskResponse)
def get_task(
    task_id: uuid.UUID,
    db: Session = Depends(get_db),
    _user: User = Depends(get_current_user),
):
    try:
        return MaintenanceTaskResponse.model_validate(MaintenanceService(db).get_task(task_id))
    except MaintenanceError as exc:
        _raise(exc)


@router.patch("/maintenance/tasks/{task_id}", response_model=MaintenanceTaskResponse)
def update_task(
    task_id: uuid.UUID,
    payload: MaintenanceTaskUpdate,
    db: Session = Depends(get_db),
    actor: User = Depends(get_current_user),
):
    try:
        return MaintenanceTaskResponse.model_validate(
            MaintenanceService(db).update_task(actor, task_id, payload)
        )
    except MaintenanceError as exc:
        _raise(exc)


@router.post("/maintenance/tasks/{task_id}/status", response_model=MaintenanceTaskResponse)
def change_task_status(
    task_id: uuid.UUID,
    payload: MaintenanceStatusUpdate,
    db: Session = Depends(get_db),
    actor: User = Depends(get_current_user),
):
    try:
        return MaintenanceTaskResponse.model_validate(
            MaintenanceService(db).change_status(actor, task_id, payload.status)
        )
    except MaintenanceError as exc:
        _raise(exc)


@router.get("/maintenance/tasks/{task_id}/history", response_model=PaginatedResponse[AuditLogResponse])
def task_history(
    task_id: uuid.UUID,
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    db: Session = Depends(get_db),
    _user: User = Depends(get_current_user),
):
    items, total = MaintenanceService(db).list_audit_logs(
        "MaintenanceTask",
        task_id,
        page,
        page_size,
    )
    return PaginatedResponse(
        items=[AuditLogResponse.model_validate(item) for item in items],
        page=page,
        page_size=page_size,
        total=total,
    )


@router.get("/maintenance/assets", response_model=PaginatedResponse[AssetResponse])
def list_assets(
    section_id: uuid.UUID | None = None,
    asset_type: str | None = None,
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    db: Session = Depends(get_db),
    _user: User = Depends(get_current_user),
):
    stmt = select(Asset)
    if section_id:
        stmt = stmt.where(Asset.section_id == section_id)
    if asset_type:
        stmt = stmt.where(Asset.asset_type == asset_type)
    total = db.scalar(select(func.count()).select_from(stmt.subquery())) or 0
    items = list(db.execute(stmt.offset((page - 1) * page_size).limit(page_size)).scalars().all())
    return PaginatedResponse(
        items=[AssetResponse.model_validate(item) for item in items],
        page=page,
        page_size=page_size,
        total=total,
    )


@router.post("/maintenance/assets", response_model=AssetResponse, status_code=201)
def create_asset(
    payload: AssetCreate,
    db: Session = Depends(get_db),
    actor: User = Depends(get_current_user),
):
    try:
        return AssetResponse.model_validate(MaintenanceService(db).create_asset(actor, payload))
    except MaintenanceError as exc:
        _raise(exc)


@router.post("/maintenance/import/smms")
def import_smms(
    corridor_id: uuid.UUID | None = None,
    db: Session = Depends(get_db),
    actor: User = Depends(get_current_user),
):
    try:
        return MaintenanceService(db).import_smms(actor, corridor_id)
    except MaintenanceError as exc:
        _raise(exc)


@router.get("/departments", response_model=PaginatedResponse[DepartmentResponse])
def list_departments(
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    db: Session = Depends(get_db),
    _user: User = Depends(get_current_user),
):
    stmt = select(Department)
    total = db.scalar(select(func.count()).select_from(stmt.subquery())) or 0
    items = list(db.execute(stmt.offset((page - 1) * page_size).limit(page_size)).scalars().all())
    return PaginatedResponse(
        items=[DepartmentResponse.model_validate(item) for item in items],
        page=page,
        page_size=page_size,
        total=total,
    )


@router.get("/resources", response_model=PaginatedResponse[ResourceResponse])
def list_resources(
    department_id: uuid.UUID | None = None,
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    db: Session = Depends(get_db),
    _user: User = Depends(get_current_user),
):
    stmt = select(Resource)
    if department_id:
        stmt = stmt.where(Resource.department_id == department_id)
    total = db.scalar(select(func.count()).select_from(stmt.subquery())) or 0
    items = list(db.execute(stmt.offset((page - 1) * page_size).limit(page_size)).scalars().all())
    return PaginatedResponse(
        items=[ResourceResponse.model_validate(item) for item in items],
        page=page,
        page_size=page_size,
        total=total,
    )


@router.get("/audit-logs", response_model=PaginatedResponse[AuditLogResponse])
def list_audit_logs(
    entity_type: str | None = None,
    entity_id: uuid.UUID | None = None,
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    db: Session = Depends(get_db),
    actor: User = Depends(get_current_user),
):
    if actor.role not in {"ADMIN", "PLANNER"}:
        raise HTTPException(
            status_code=403,
            detail={"error": {"code": "FORBIDDEN", "message": "Only admin and planner may view audit logs", "details": []}},
        )
    items, total = MaintenanceService(db).list_audit_logs(
        entity_type,
        entity_id,
        page,
        page_size,
    )
    return PaginatedResponse(
        items=[AuditLogResponse.model_validate(item) for item in items],
        page=page,
        page_size=page_size,
        total=total,
    )
