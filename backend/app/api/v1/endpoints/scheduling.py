"""SIMPLIFIED DEMO scheduling endpoints; not operational railway authority."""

import uuid
from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.core.auth import get_current_user, require_role
from app.core.database import get_db
from app.models.entities import User
from app.scheduling.baseline_planner import GreedyBaselinePlanner
from app.schemas.schemas import (
    ConflictStatusUpdate,
    ScheduleRunRequest,
    ScheduleTimelineResponse,
    WhatIfRequest,
)
from app.services.scheduling_service import (
    SchedulingService,
    SchedulingServiceError,
)

router = APIRouter()


def _service_error(error: SchedulingServiceError) -> HTTPException:
    return HTTPException(
        status_code=error.status_code,
        detail={
            "error": {
                "code": error.code,
                "message": error.message,
                "details": error.details,
            }
        },
    )


@router.post("/scheduling/runs", status_code=status.HTTP_201_CREATED)
def create_schedule_run(
    payload: ScheduleRunRequest,
    db: Session = Depends(get_db),
    actor: User = Depends(require_role(["PLANNER", "ADMIN"])),
):
    try:
        return SchedulingService(db).create_run(payload, actor.id)
    except SchedulingServiceError as error:
        raise _service_error(error) from error


@router.post("/scheduling/runs/baseline", status_code=status.HTTP_201_CREATED)
def create_naive_baseline(
    payload: ScheduleRunRequest,
    db: Session = Depends(get_db),
    actor: User = Depends(require_role(["PLANNER", "ADMIN"])),
):
    try:
        return SchedulingService(db, GreedyBaselinePlanner()).create_run(
            payload,
            actor.id,
            run_name="naive baseline",
            solver_name="MANUAL_BASELINE_GREEDY",
            data_source_type="DERIVED",
            audit_action="SCHEDULE_BASELINE_CREATED",
        )
    except SchedulingServiceError as error:
        raise _service_error(error) from error


@router.get("/scheduling/runs")
def list_schedule_runs(
    corridor_id: uuid.UUID | None = None,
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    db: Session = Depends(get_db),
    _actor: User = Depends(get_current_user),
):
    return SchedulingService(db).list_runs(page, page_size, corridor_id)


@router.get("/scheduling/runs/{run_id}")
def get_schedule_run(
    run_id: uuid.UUID,
    db: Session = Depends(get_db),
    _actor: User = Depends(get_current_user),
):
    try:
        return SchedulingService(db).get_run(run_id)
    except SchedulingServiceError as error:
        raise _service_error(error) from error


@router.get(
    "/scheduling/runs/{run_id}/timeline",
    response_model=ScheduleTimelineResponse,
)
def get_schedule_timeline(
    run_id: uuid.UUID,
    from_at: datetime | None = Query(default=None, alias="from"),
    to_at: datetime | None = Query(default=None, alias="to"),
    db: Session = Depends(get_db),
    _actor: User = Depends(get_current_user),
):
    try:
        return SchedulingService(db).get_timeline(run_id, from_at, to_at)
    except SchedulingServiceError as error:
        raise _service_error(error) from error


@router.post("/scheduling/runs/{run_id}/what-if", status_code=status.HTTP_201_CREATED)
def create_schedule_what_if(
    run_id: uuid.UUID,
    payload: WhatIfRequest,
    db: Session = Depends(get_db),
    actor: User = Depends(require_role(["PLANNER", "ADMIN"])),
):
    try:
        return SchedulingService(db).create_what_if(run_id, payload, actor.id)
    except SchedulingServiceError as error:
        raise _service_error(error) from error


@router.get("/scheduling/runs/{run_id}/compare/{other_id}")
def compare_schedule_runs(
    run_id: uuid.UUID,
    other_id: uuid.UUID,
    db: Session = Depends(get_db),
    _actor: User = Depends(get_current_user),
):
    try:
        return SchedulingService(db).compare_runs(run_id, other_id)
    except SchedulingServiceError as error:
        raise _service_error(error) from error


@router.get("/scheduling/runs/{run_id}/metrics")
def schedule_run_metrics(
    run_id: uuid.UUID,
    db: Session = Depends(get_db),
    _actor: User = Depends(get_current_user),
):
    try:
        return SchedulingService(db).get_metrics(run_id)
    except SchedulingServiceError as error:
        raise _service_error(error) from error


@router.get("/scheduling/runs/{run_id}/assignments")
def list_schedule_assignments(
    run_id: uuid.UUID,
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    db: Session = Depends(get_db),
    _actor: User = Depends(get_current_user),
):
    try:
        return SchedulingService(db).list_assignments(run_id, page, page_size)
    except SchedulingServiceError as error:
        raise _service_error(error) from error


@router.get("/scheduling/runs/{run_id}/conflicts")
def list_schedule_conflicts(
    run_id: uuid.UUID,
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    category: str | None = None,
    severity: str | None = None,
    status_filter: str | None = Query(default=None, alias="status"),
    db: Session = Depends(get_db),
    _actor: User = Depends(get_current_user),
):
    try:
        return SchedulingService(db).list_conflicts(
            run_id,
            page,
            page_size,
            category=category,
            severity=severity,
            status=status_filter,
        )
    except SchedulingServiceError as error:
        raise _service_error(error) from error


@router.patch("/scheduling/conflicts/{conflict_id}")
def update_schedule_conflict_status(
    conflict_id: uuid.UUID,
    payload: ConflictStatusUpdate,
    db: Session = Depends(get_db),
    actor: User = Depends(require_role(["PLANNER", "ADMIN"])),
):
    try:
        return SchedulingService(db).update_conflict_status(
            conflict_id,
            payload.status,
            payload.comment,
            actor.id,
        )
    except SchedulingServiceError as error:
        raise _service_error(error) from error


@router.get("/scheduling/runs/{run_id}/unassigned")
def list_unassigned_tasks(
    run_id: uuid.UUID,
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    db: Session = Depends(get_db),
    _actor: User = Depends(get_current_user),
):
    try:
        return SchedulingService(db).list_conflicts(
            run_id,
            page,
            page_size,
            unassigned_only=True,
        )
    except SchedulingServiceError as error:
        raise _service_error(error) from error


@router.post("/scheduling/runs/{run_id}/validate")
def validate_schedule_run(
    run_id: uuid.UUID,
    db: Session = Depends(get_db),
    actor: User = Depends(require_role(["PLANNER", "ADMIN"])),
):
    try:
        return SchedulingService(db).validate_run(run_id, actor.id)
    except SchedulingServiceError as error:
        raise _service_error(error) from error


@router.post("/scheduling/runs/{run_id}/save-draft")
def save_schedule_draft(
    run_id: uuid.UUID,
    db: Session = Depends(get_db),
    actor: User = Depends(require_role(["PLANNER", "ADMIN"])),
):
    try:
        return SchedulingService(db).save_draft(run_id, actor.id)
    except SchedulingServiceError as error:
        raise _service_error(error) from error
