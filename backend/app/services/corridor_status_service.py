"""Corridor live status derivation from simulation clock and schedule proposal."""

from __future__ import annotations

import uuid
from datetime import datetime

from sqlalchemy import select
from sqlalchemy.orm import Session, joinedload

from app.models.entities import (
    Corridor,
    MaintenanceBlock,
    MaintenanceTask,
    PriorityResult,
    RailwaySection,
    Route,
    ScheduleAssignment,
    ScheduleRun,
    TrainRun,
)
from app.schemas.schemas import (
    CorridorLiveStatusResponse,
    SectionLiveStatus,
    WorksiteMarkerResponse,
)
from app.simulation.engine import get_simulation_engine


def _section_midpoint(geometry: dict | None) -> list[float]:
    """Return [lat, lon] midpoint from a GeoJSON LineString."""
    if not geometry or geometry.get("type") != "LineString":
        return [23.1, 77.9]
    coordinates = geometry.get("coordinates", [])
    if not coordinates:
        return [23.1, 77.9]
    mid_idx = len(coordinates) // 2
    lon, lat = coordinates[mid_idx]
    return [float(lat), float(lon)]


def derive_corridor_status(
    db: Session,
    corridor_id: uuid.UUID,
    at: datetime,
    run_id: uuid.UUID | None = None,
) -> CorridorLiveStatusResponse:
    corridor = db.get(Corridor, corridor_id)
    if not corridor:
        raise ValueError("Corridor not found")

    sections = (
        db.execute(
            select(RailwaySection)
            .where(RailwaySection.corridor_id == corridor_id)
            .order_by(RailwaySection.section_code)
        )
        .scalars()
        .all()
    )

    # 1. Locate the applicable schedule run (APPROVED preferred, then latest VALID)
    schedule_run: ScheduleRun | None = None
    if run_id:
        schedule_run = db.get(ScheduleRun, run_id)
        if schedule_run is not None and schedule_run.corridor_id != corridor_id:
            raise ValueError("Schedule run not found for corridor")
    else:
        schedule_run = (
            db.execute(
                select(ScheduleRun)
                .where(
                    ScheduleRun.corridor_id == corridor_id,
                    ScheduleRun.review_status == "APPROVED",
                )
                .order_by(ScheduleRun.created_at.desc())
            )
            .scalars()
            .first()
        )
        if not schedule_run:
            schedule_run = (
                db.execute(
                    select(ScheduleRun)
                    .where(
                        ScheduleRun.corridor_id == corridor_id,
                        ScheduleRun.validation_status == "VALID",
                        ScheduleRun.status.in_(["OPTIMAL", "FEASIBLE"]),
                    )
                    .order_by(ScheduleRun.created_at.desc())
                )
                .scalars()
                .first()
            )

    # 2. Gather active and planned maintenance blocks and assignments
    active_blocks_by_section: dict[uuid.UUID, list[uuid.UUID]] = {
        s.id: [] for s in sections
    }
    planned_blocks_by_section: dict[uuid.UUID, list[uuid.UUID]] = {
        s.id: [] for s in sections
    }
    worksites: list[WorksiteMarkerResponse] = []

    if schedule_run:
        assignments = (
            db.execute(
                select(ScheduleAssignment)
                .options(
                    joinedload(ScheduleAssignment.block),
                    joinedload(ScheduleAssignment.task).joinedload(
                        MaintenanceTask.department
                    ),
                    joinedload(ScheduleAssignment.task).joinedload(
                        MaintenanceTask.asset
                    ),
                )
                .where(ScheduleAssignment.schedule_run_id == schedule_run.id)
            )
            .scalars()
            .all()
        )

        section_map = {s.id: s for s in sections}
        task_ids = [assign.task_id for assign in assignments if assign.task_id]
        priority_rows = (
            db.execute(
                select(PriorityResult)
                .where(PriorityResult.task_id.in_(task_ids))
                .order_by(PriorityResult.created_at.desc(), PriorityResult.id.desc())
            )
            .scalars()
            .all()
            if task_ids
            else []
        )
        latest_priority: dict[uuid.UUID, PriorityResult] = {}
        for priority in priority_rows:
            latest_priority.setdefault(priority.task_id, priority)

        for assign in assignments:
            block: MaintenanceBlock = assign.block
            task: MaintenanceTask = assign.task
            if not block or not task or block.section_id not in section_map:
                continue

            sec = section_map[block.section_id]
            is_active = block.starts_at <= at <= block.ends_at
            is_planned = at < block.starts_at

            if is_active:
                active_blocks_by_section[block.section_id].append(block.id)
            elif is_planned:
                planned_blocks_by_section[block.section_id].append(block.id)

            coords = _section_midpoint(sec.geometry)
            dept_code = task.department.code if task.department else "ENG"
            priority = latest_priority.get(task.id)
            if priority is not None:
                priority_band = priority.priority_band
                priority_score = float(priority.score)
            else:
                severity_fallback = {
                    "LOW": ("LOW", 25.0),
                    "MEDIUM": ("MEDIUM", 50.0),
                    "HIGH": ("HIGH", 75.0),
                    "CRITICAL": ("CRITICAL", 90.0),
                }
                priority_band, priority_score = severity_fallback.get(
                    task.severity,
                    ("MEDIUM", 50.0),
                )
            worksites.append(
                WorksiteMarkerResponse(
                    task_id=task.id,
                    task_code=task.task_code,
                    task_title=task.title,
                    section_id=sec.id,
                    section_code=sec.section_code,
                    asset_id=task.asset_id,
                    asset_name=task.asset.name if task.asset else None,
                    department_code=dept_code,
                    priority_band=priority_band,
                    priority_score=priority_score,
                    block_id=block.id,
                    window_starts_at=block.starts_at,
                    window_ends_at=block.ends_at,
                    is_active=is_active,
                    coordinates=coords,
                )
            )

    # 3. Derive train occupancies from simulation engine
    engine = get_simulation_engine()
    train_runs = (
        db.execute(
            select(TrainRun)
            .join(Route, TrainRun.route_id == Route.id)
            .where(Route.corridor_id == corridor_id)
        )
        .scalars()
        .all()
    )

    trains_by_section: dict[uuid.UUID, list[str]] = {s.id: [] for s in sections}
    for tr in train_runs:
        if not tr.route:
            continue
        try:
            snapshot = engine.snapshot_at(db, tr, at)
            if snapshot.speed_kmph > 0 or (
                snapshot.progress_m > 0
                and tr.scheduled_start_at <= at <= tr.scheduled_end_at
            ):
                edge = engine._edge_for_distance(db, tr.route, snapshot.progress_m)
                if edge and getattr(edge, "section_id", None) in trains_by_section:
                    train_num = (
                        str(tr.train.train_number) if tr.train and tr.train.train_number else str(tr.id)[:8]
                    )
                    trains_by_section[edge.section_id].append(train_num)
        except Exception:
            pass

    # 4. Resolve section status according to precedence rules:
    # ACTIVE_MAINTENANCE > OCCUPIED > PLANNED_MAINTENANCE > RESTRICTED > NORMAL
    section_statuses: list[SectionLiveStatus] = []
    for sec in sections:
        sec_active_blocks = active_blocks_by_section.get(sec.id, [])
        sec_planned_blocks = planned_blocks_by_section.get(sec.id, [])
        sec_trains = trains_by_section.get(sec.id, [])

        if sec_active_blocks:
            computed_status = "ACTIVE_MAINTENANCE"
        elif sec_trains:
            computed_status = "OCCUPIED"
        elif sec_planned_blocks:
            computed_status = "PLANNED_MAINTENANCE"
        elif sec.status == "RESTRICTED":
            computed_status = "RESTRICTED"
        else:
            computed_status = "NORMAL"

        section_statuses.append(
            SectionLiveStatus(
                section_id=sec.id,
                section_code=sec.section_code,
                status=computed_status,
                train_ids=sec_trains,
                active_block_ids=sec_active_blocks,
                planned_block_ids=sec_planned_blocks,
            )
        )

    return CorridorLiveStatusResponse(
        corridor_id=corridor_id,
        at=at,
        source_schedule_run_id=schedule_run.id if schedule_run else None,
        source_schedule_run_name=schedule_run.name if schedule_run else None,
        data_status="DERIVED",
        provenance_note="DERIVED from simulation and the latest proposal",
        sections=section_statuses,
        maintenance_worksites=worksites,
    )
