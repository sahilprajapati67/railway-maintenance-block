"""Dashboard summary, activity, and simulated alert endpoints."""

import uuid
from datetime import date
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.core.auth import get_current_user, require_role
from app.core.config import settings
from app.core.database import get_db
from app.models.entities import (
    Alert,
    AuditLog,
    MaintenanceTask,
    Route,
    ScheduleRun,
    SchedulingConflict,
    SimulationScenario,
    TrainRun,
    User,
)
from app.schemas.schemas import AlertStatusUpdate, PaginatedResponse
from app.services.alert_service import AlertService, AlertServiceError
from app.services.scheduling_service import SchedulingService
from app.websocket.operations import manager

router = APIRouter()


def _raise(error: AlertServiceError) -> None:
    raise HTTPException(
        status_code=error.status_code,
        detail={
            "error": {
                "code": error.code,
                "message": error.message,
                "details": [],
            }
        },
    )


@router.get("/dashboard/alerts")
def list_alerts(
    corridor_id: uuid.UUID | None = None,
    status_filter: Literal["OPEN", "ACKNOWLEDGED", "RESOLVED"] | None = Query(
        default=None, alias="status"
    ),
    severity: Literal["WARNING", "CRITICAL"] | None = None,
    category: Literal[
        "TRAIN_DELAY_BLOCK_IMPACT",
        "RESOURCE_SHORTAGE",
        "OVERDUE_CRITICAL_TASK",
        "BLOCK_CONFLICT",
        "LOW_UTILISATION",
        "SOLVER_INFEASIBLE",
    ]
    | None = None,
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    db: Session = Depends(get_db),
    _actor: User = Depends(get_current_user),
):
    items, total = AlertService(db).list_alerts(
        corridor_id=corridor_id,
        status_filter=status_filter,
        severity=severity,
        category=category,
        page=page,
        page_size=page_size,
    )
    return PaginatedResponse(items=items, page=page, page_size=page_size, total=total)


@router.patch("/dashboard/alerts/{alert_id}")
def update_alert_status(
    alert_id: uuid.UUID,
    payload: AlertStatusUpdate,
    db: Session = Depends(get_db),
    actor: User = Depends(require_role(["PLANNER", "ADMIN"])),
):
    try:
        updated = AlertService(db).update_status(
            alert_id, payload.status, payload.comment, actor.id
        )
    except AlertServiceError as error:
        _raise(error)
    return updated


@router.post("/dashboard/alerts/evaluate")
def evaluate_alerts(
    corridor_id: uuid.UUID | None = None,
    schedule_run_id: uuid.UUID | None = None,
    db: Session = Depends(get_db),
    _actor: User = Depends(require_role(["PLANNER", "ADMIN"])),
):
    try:
        selected_run_id, created = AlertService(db).evaluate_latest(
            corridor_id, schedule_run_id
        )
    except AlertServiceError as error:
        _raise(error)
    for alert in created:
        manager.publish_alert(alert)
    return {
        "schedule_run_id": selected_run_id,
        "created_count": len(created),
        "alerts": created,
        "data_status": "SIMULATED",
    }


@router.get("/dashboard/summary")
def dashboard_summary(
    corridor_id: uuid.UUID | None = None,
    selected_date: date | None = Query(default=None, alias="date"),
    db: Session = Depends(get_db),
    _actor: User = Depends(get_current_user),
):
    scenario = db.execute(
        select(SimulationScenario)
        .where(SimulationScenario.is_active.is_(True))
        .order_by(SimulationScenario.created_at.desc())
        .limit(1)
    ).scalar_one_or_none()
    report_date = selected_date or (
        scenario.simulation_start_at.date() if scenario else None
    )

    task_scope = select(MaintenanceTask.id).join(MaintenanceTask.section)
    train_scope = select(TrainRun.id).join(TrainRun.route)
    run_scope = select(ScheduleRun).where(
        ScheduleRun.status.in_(("OPTIMAL", "FEASIBLE")),
        ScheduleRun.validation_status == "VALID",
    )
    if corridor_id is not None:
        task_scope = task_scope.where(
            MaintenanceTask.section.has(corridor_id=corridor_id)
        )
        train_scope = train_scope.where(Route.corridor_id == corridor_id)
        run_scope = run_scope.where(ScheduleRun.corridor_id == corridor_id)
    if report_date is not None:
        train_scope = train_scope.where(TrainRun.service_date == report_date)
        run_scope = run_scope.where(
            func.date(ScheduleRun.planning_start_at) == report_date
        )

    open_tasks = int(
        db.scalar(
            select(func.count()).select_from(
                task_scope.where(
                    MaintenanceTask.status.not_in(("COMPLETED", "CANCELLED"))
                ).subquery()
            )
        )
        or 0
    )
    critical_tasks = int(
        db.scalar(
            select(func.count()).select_from(
                task_scope.where(
                    MaintenanceTask.status.not_in(("COMPLETED", "CANCELLED")),
                    or_(
                        MaintenanceTask.severity == "CRITICAL",
                        MaintenanceTask.urgency == "IMMEDIATE",
                    ),
                ).subquery()
            )
        )
        or 0
    )
    total_trains = int(
        db.scalar(select(func.count()).select_from(train_scope.subquery())) or 0
    )
    running_scope = train_scope.where(TrainRun.status == "RUNNING")
    running_count = int(
        db.scalar(select(func.count()).select_from(running_scope.subquery())) or 0
    )
    on_time_count = int(
        db.scalar(
            select(func.count()).select_from(
                running_scope.where(
                    TrainRun.simulated_delay_minutes
                    <= settings.dashboard_on_time_delay_threshold_minutes
                ).subquery()
            )
        )
        or 0
    )
    latest_run = db.execute(
        run_scope.order_by(ScheduleRun.created_at.desc()).limit(1)
    ).scalar_one_or_none()
    metrics = (
        SchedulingService(db).get_metrics(latest_run.id)["metrics"]
        if latest_run is not None
        else None
    )

    alert_scope = select(Alert.id).where(Alert.status == "OPEN")
    if latest_run is None:
        open_conflicts = 0
    else:
        conflict_scope = (
            select(SchedulingConflict.id)
            .where(
                SchedulingConflict.schedule_run_id == latest_run.id,
                SchedulingConflict.status == "OPEN",
            )
        )
        open_conflicts = int(
            db.scalar(select(func.count()).select_from(conflict_scope.subquery()))
            or 0
        )
    if corridor_id is not None:
        alert_scope = alert_scope.where(Alert.corridor_id == corridor_id)
    open_alerts = int(
        db.scalar(select(func.count()).select_from(alert_scope.subquery())) or 0
    )
    utilisation = (
        [
            float(item["utilisation_pct"])
            for item in metrics["block_utilisation_by_section"].values()
        ]
        if metrics
        else []
    )
    return {
        "corridor_id": corridor_id,
        "date": report_date,
        "trains_in_corridor": total_trains,
        "open_tasks": open_tasks,
        "critical_tasks": critical_tasks,
        "latest_valid_run_id": latest_run.id if latest_run else None,
        "latest_valid_run_status": latest_run.status if latest_run else None,
        "scheduled_count": metrics["scheduled_count"] if metrics else 0,
        "unassigned_count": metrics["unassigned_count"] if metrics else 0,
        "utilisation_pct": (
            round(sum(utilisation) / len(utilisation), 2) if utilisation else None
        ),
        "open_conflicts": open_conflicts,
        "open_alerts": open_alerts,
        "on_time_performance_pct": (
            round(100 * on_time_count / running_count, 2) if running_count else None
        ),
        "on_time_threshold_minutes": settings.dashboard_on_time_delay_threshold_minutes,
        "data_status": {
            "trains": "SIMULATED",
            "tasks": "SIMULATED",
            "schedule_metrics": "DERIVED",
            "conflicts": "DERIVED",
            "alerts": "SIMULATED",
        },
    }


@router.get("/dashboard/activity")
def dashboard_activity(
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    db: Session = Depends(get_db),
    _actor: User = Depends(get_current_user),
):
    total = int(db.scalar(select(func.count()).select_from(AuditLog)) or 0)
    rows = (
        db.execute(
            select(AuditLog)
            .order_by(AuditLog.created_at.desc(), AuditLog.id)
            .offset((page - 1) * page_size)
            .limit(page_size)
        )
        .scalars()
        .all()
    )
    return PaginatedResponse(
        items=[
            {
                "id": item.id,
                "created_at": item.created_at,
                "action": item.action,
                "entity_type": item.entity_type,
                "entity_id": item.entity_id,
                "text": f"{item.action.replace('_', ' ').lower()} — {item.entity_type}",
            }
            for item in rows
        ],
        page=page,
        page_size=page_size,
        total=total,
    )
