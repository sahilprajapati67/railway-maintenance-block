"""Read-only reports and safe schedule CSV exports."""

import csv
import io
import uuid
from collections import Counter
from datetime import datetime, timezone
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import StreamingResponse
from sqlalchemy import select
from sqlalchemy.orm import Session, joinedload

from app.core.auth import get_current_user, require_role
from app.core.config import settings
from app.core.database import get_db
from app.models.entities import (
    Asset,
    Department,
    MaintenanceBlock,
    MaintenanceTask,
    PriorityResult,
    RailwaySection,
    Resource,
    ScheduleAssignment,
    ScheduleRun,
    SchedulingConflict,
    SimulationScenario,
    User,
)
from app.services.scheduling_service import SchedulingService

router = APIRouter()
KOLKATA = ZoneInfo("Asia/Kolkata")
CSV_DISCLAIMER = "SIMULATED — demo schedule, requires authorised operational review"


@router.get("/reports/summary")
def report_summary(
    db: Session = Depends(get_db),
    _actor: User = Depends(get_current_user),
):
    scenario = db.execute(
        select(SimulationScenario)
        .where(SimulationScenario.is_active.is_(True))
        .order_by(SimulationScenario.created_at.desc())
        .limit(1)
    ).scalar_one_or_none()
    latest_run = db.execute(
        select(ScheduleRun)
        .where(
            ScheduleRun.status.in_(("OPTIMAL", "FEASIBLE")),
            ScheduleRun.validation_status == "VALID",
        )
        .order_by(ScheduleRun.created_at.desc())
        .limit(1)
    ).scalar_one_or_none()
    simulation_date = (
        scenario.simulation_start_at
        if scenario is not None
        else latest_run.planning_start_at
        if latest_run is not None
        else None
    )
    task_rows = db.execute(
        select(
            MaintenanceTask.id,
            Department.code,
            MaintenanceTask.status,
            MaintenanceTask.due_at,
        ).join(Department, MaintenanceTask.department_id == Department.id)
    ).all()
    latest_priorities: dict[uuid.UUID, str] = {}
    priority_rows = db.execute(
        select(PriorityResult.task_id, PriorityResult.priority_band).order_by(
            PriorityResult.created_at.desc(), PriorityResult.id
        )
    ).all()
    for task_id, band in priority_rows:
        latest_priorities.setdefault(task_id, band)
    task_groups: Counter[tuple[str, str]] = Counter()
    completed = 0
    overdue = 0
    for task_id, department_code, task_status, due_at in task_rows:
        task_groups[(department_code, latest_priorities.get(task_id, "UNSCORED"))] += 1
        if task_status == "COMPLETED":
            completed += 1
        elif (
            task_status not in {"CANCELLED"}
            and due_at is not None
            and simulation_date is not None
            and due_at <= simulation_date
        ):
            overdue += 1
    tasks_by_department_priority = [
        {
            "department": department,
            "priority_band": priority_band,
            "count": count,
        }
        for (department, priority_band), count in sorted(task_groups.items())
    ]

    latest_metrics = (
        SchedulingService(db).get_metrics(latest_run.id)["metrics"]
        if latest_run is not None
        else None
    )
    conflict_counts = Counter(
        category or "UNCATEGORIZED"
        for category in (
            db.execute(
                select(SchedulingConflict.category).where(
                    SchedulingConflict.schedule_run_id == latest_run.id
                )
            ).scalars()
            if latest_run is not None
            else []
        )
    )
    pair = _latest_baseline_pair(db)
    baseline_metrics = (
        SchedulingService(db).get_metrics(pair[0].id)["metrics"]
        if pair is not None
        else None
    )
    optimised_metrics = (
        SchedulingService(db).get_metrics(pair[1].id)["metrics"]
        if pair is not None
        else None
    )
    asset_health_rows = db.execute(
        select(Asset.id, Asset.condition_score, RailwaySection.status).join(
            RailwaySection, Asset.section_id == RailwaySection.id
        )
    ).all()
    asset_health_null_substitutions = [
        str(asset_id)
        for asset_id, condition_score, _status in asset_health_rows
        if condition_score is None
    ]
    healthy_assets = sum(
        status not in {"MAINTENANCE", "RESTRICTED"}
        and float(condition_score if condition_score is not None else 50)
        >= settings.asset_health_threshold
        for _asset_id, condition_score, status in asset_health_rows
    )
    asset_health = (
        round(100 * healthy_assets / len(asset_health_rows), 2)
        if asset_health_rows
        else 0.0
    )

    return {
        "tasks_by_department_and_priority": tasks_by_department_priority,
        "completed_task_count": completed,
        "overdue_task_count": overdue,
        "block_utilisation_by_section": (
            latest_metrics["block_utilisation_by_section"]
            if latest_metrics is not None
            else {}
        ),
        "scheduled_count": (
            latest_metrics["scheduled_count"] if latest_metrics is not None else 0
        ),
        "unassigned_count": (
            latest_metrics["unassigned_count"] if latest_metrics is not None else 0
        ),
        "conflicts_by_category": dict(sorted(conflict_counts.items())),
        "train_disruption_proxy_pair": (
            {
                "baseline_run_id": pair[0].id,
                "baseline_minutes": baseline_metrics["train_disruption_proxy_minutes"],
                "optimised_run_id": pair[1].id,
                "optimised_minutes": optimised_metrics[
                    "train_disruption_proxy_minutes"
                ],
            }
            if (
                pair is not None
                and baseline_metrics is not None
                and optimised_metrics is not None
            )
            else None
        ),
        "asset_availability_pct": (
            latest_metrics["asset_availability_pct"]
            if latest_metrics is not None
            else None
        ),
        "asset_health_pct": asset_health,
        "asset_health_threshold": settings.asset_health_threshold,
        "asset_health_null_substitutions": asset_health_null_substitutions,
        "simulation_date": simulation_date,
        "data_status": "DERIVED",
    }


@router.get("/reports/schedule/{run_id}.csv")
def export_schedule_csv(
    run_id: uuid.UUID,
    db: Session = Depends(get_db),
    _actor: User = Depends(require_role(["PLANNER", "ADMIN", "REVIEWER"])),
):
    run = db.get(ScheduleRun, run_id)
    if run is None:
        raise HTTPException(
            status_code=404,
            detail={
                "error": {
                    "code": "NOT_FOUND",
                    "message": "Schedule run not found",
                    "details": [],
                }
            },
        )
    rows = (
        db.execute(
            select(ScheduleAssignment)
            .options(
                joinedload(ScheduleAssignment.task).joinedload(
                    MaintenanceTask.department
                ),
                joinedload(ScheduleAssignment.block).joinedload(
                    MaintenanceBlock.section
                ),
            )
            .where(ScheduleAssignment.schedule_run_id == run.id)
            .order_by(ScheduleAssignment.starts_at, ScheduleAssignment.id)
        )
        .scalars()
        .unique()
        .all()
    )
    resource_ids = {
        uuid.UUID(resource_id)
        for row in rows
        for resource_id in (row.assigned_resource_ids or [])
    }
    resource_codes = (
        {
            str(resource.id): resource.resource_code
            for resource in db.execute(
                select(Resource).where(Resource.id.in_(resource_ids))
            ).scalars()
        }
        if resource_ids
        else {}
    )
    valid_plan = run.status in {"OPTIMAL", "FEASIBLE"} and (
        run.validation_status == "VALID"
    )
    output = io.StringIO(newline="")
    writer = csv.writer(output)
    writer.writerow(
        [
            "task_code",
            "section",
            "department",
            "start_utc",
            "end_utc",
            "start_asia_kolkata",
            "end_asia_kolkata",
            "resources",
            "status",
            "run_status",
            "validation_status",
            "disclaimer",
        ]
    )
    if not rows:
        writer.writerow(
            _safe_csv_row(
                [
                    "",
                    "",
                    "",
                    "",
                    "",
                    "",
                    "",
                    "",
                    "NO_ASSIGNMENTS",
                    run.status,
                    run.validation_status,
                    CSV_DISCLAIMER,
                ]
            )
        )
    for row in rows:
        starts_at = _as_utc(row.starts_at)
        ends_at = _as_utc(row.ends_at)
        assignment_status = row.validation_status if valid_plan else "NOT_VALID"
        writer.writerow(
            _safe_csv_row(
                [
                    row.task.task_code,
                    row.block.section.section_code,
                    row.task.department.code,
                    starts_at.isoformat(),
                    ends_at.isoformat(),
                    starts_at.astimezone(KOLKATA).isoformat(),
                    ends_at.astimezone(KOLKATA).isoformat(),
                    ";".join(
                        sorted(
                            resource_codes.get(resource_id, resource_id)
                            for resource_id in (row.assigned_resource_ids or [])
                        )
                    ),
                    assignment_status,
                    run.status,
                    run.validation_status,
                    CSV_DISCLAIMER,
                ]
            )
        )
    output.seek(0)
    return StreamingResponse(
        iter([output.getvalue()]),
        media_type="text/csv; charset=utf-8",
        headers={
            "Content-Disposition": f'attachment; filename="schedule-{run.id}.csv"'
        },
    )


def _latest_baseline_pair(db: Session) -> tuple[ScheduleRun, ScheduleRun] | None:
    baselines = (
        db.execute(
            select(ScheduleRun)
            .where(ScheduleRun.solver_name == "MANUAL_BASELINE_GREEDY")
            .order_by(ScheduleRun.created_at.desc())
        )
        .scalars()
        .all()
    )
    for baseline in baselines:
        optimised = db.execute(
            select(ScheduleRun)
            .where(
                ScheduleRun.solver_name == "CP-SAT",
                ScheduleRun.parent_run_id.is_(None),
                ScheduleRun.corridor_id == baseline.corridor_id,
                ScheduleRun.planning_start_at == baseline.planning_start_at,
                ScheduleRun.planning_end_at == baseline.planning_end_at,
                ScheduleRun.status.in_(("OPTIMAL", "FEASIBLE")),
                ScheduleRun.validation_status == "VALID",
            )
            .order_by(ScheduleRun.created_at.desc())
            .limit(1)
        ).scalar_one_or_none()
        if optimised is not None:
            return baseline, optimised
    return None


def _safe_csv_row(values: list[object]) -> list[str]:
    result = []
    for value in values:
        text = str(value)
        if text.lstrip().startswith(("=", "+", "-", "@")):
            text = "'" + text
        result.append(text)
    return result


def _as_utc(value: datetime) -> datetime:
    if value.tzinfo is None or value.utcoffset() is None:
        return value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc)
