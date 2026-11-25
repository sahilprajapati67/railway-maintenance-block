"""Milestone 7A PostgreSQL integration tests (SIMULATED data only)."""

from __future__ import annotations

import os
import uuid
from datetime import datetime, timedelta

import pytest
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event, func, select, text
from sqlalchemy.orm import sessionmaker

from app.core.auth import create_access_token, verify_password
from app.core.config import settings
from app.core.database import get_db
from app.main import app
from app.models.entities import (
    Approval,
    AuditLog,
    Corridor,
    Department,
    MaintenanceBlock,
    MaintenanceTask,
    RailwaySection,
    ScheduleAssignment,
    ScheduleRun,
    SchedulingConflict,
    SimulationScenario,
    TrainRun,
    User,
)
from app.services.approval_service import ApprovalService
from app.services.scheduling_service import SchedulingService
from scripts.seed_demo import seed_database


@pytest.fixture(scope="module")
def phase7a_session():
    backend_dir = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
    cfg = Config(os.path.join(backend_dir, "alembic.ini"))
    cfg.set_main_option("sqlalchemy.url", settings.test_database_url)
    cfg.set_main_option("script_location", os.path.join(backend_dir, "migrations"))
    command.upgrade(cfg, "head")
    engine = create_engine(settings.test_database_url)
    session = sessionmaker(autocommit=False, autoflush=False, bind=engine)()
    session.execute(
        text(
            "TRUNCATE TABLE alerts, scheduling_conflicts, schedule_assignments, "
            "schedule_runs, priority_results, maintenance_blocks, maintenance_tasks, "
            "resource_availability, resources, assets, train_position_snapshots, "
            "train_runs, trains, route_stops, route_edges, routes, railway_sections, "
            "stations, corridors, approvals, audit_logs, users, departments, "
            "simulation_scenarios RESTART IDENTITY CASCADE"
        )
    )
    session.commit()
    seed_database(session)
    yield session
    session.rollback()
    session.close()
    engine.dispose()


@pytest.fixture(scope="module")
def phase7a_client(phase7a_session):
    def override_get_db():
        yield phase7a_session

    app.dependency_overrides[get_db] = override_get_db
    with TestClient(app) as client:
        yield client
    app.dependency_overrides.clear()


def _token(session, role: str) -> str:
    user = session.execute(
        select(User).where(User.role == role).order_by(User.id).limit(1)
    ).scalar_one()
    return create_access_token({"sub": str(user.id), "role": role})


def _headers(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


def _snapshot(start: datetime, end: datetime, **overrides) -> dict:
    problem = {
        "planning_start_at": start.isoformat(),
        "planning_end_at": end.isoformat(),
        "tasks": [],
        "candidate_windows": [],
        "occupancies": [],
        "resources": [],
        "resource_availability": [],
        "compatible_department_pairs": [],
        "required_task_ids": [],
        "missing_traffic_section_ids": [],
        "safety_buffer_minutes": 5,
        "objective_weights": {},
        "section_ids": [],
    }
    return {
        "problem": problem,
        "scenario": {"simulation_start_at": start.isoformat()},
        **overrides,
    }


def _make_run(
    session,
    *,
    status="OPTIMAL",
    review_status="DRAFT",
    snapshot=None,
    parent_run_id=None,
    configuration=None,
    with_block=False,
    start_at=None,
):
    scenario = session.execute(
        select(SimulationScenario).where(SimulationScenario.is_active.is_(True))
    ).scalar_one()
    corridor = session.execute(select(Corridor)).scalars().first()
    start = start_at or (
        scenario.simulation_start_at.replace(
            hour=0, minute=0, second=0, microsecond=0
        )
        + timedelta(days=uuid.uuid4().int % 1500)
    )
    end = start + timedelta(days=1)
    run = ScheduleRun(
        name="SIMULATED Phase 7A test run",
        corridor_id=corridor.id,
        parent_run_id=parent_run_id,
        planning_start_at=start,
        planning_end_at=end,
        status=status,
        validation_status="VALID" if status in {"OPTIMAL", "FEASIBLE"} else "NOT_RUN",
        review_status=review_status,
        solver_name="CP-SAT",
        data_source_type="SIMULATED",
        input_snapshot=snapshot or _snapshot(start, end),
        configuration=configuration or {"planning_horizon": "DAY", "seed": 42},
    )
    session.add(run)
    session.flush()
    block = None
    if with_block:
        section = session.execute(
            select(RailwaySection)
            .join(MaintenanceTask, MaintenanceTask.section_id == RailwaySection.id)
            .limit(1)
        ).scalar_one()
        block = MaintenanceBlock(
            block_code=f"SIM-BLOCK-{uuid.uuid4().hex[:12]}",
            section_id=section.id,
            starts_at=start + timedelta(hours=5),
            ends_at=start + timedelta(hours=6),
            block_type="PROPOSED",
            status="PROPOSED",
            source_schedule_run_id=run.id,
            data_source_type="SIMULATED",
        )
        session.add(block)
    session.commit()
    return run, block


def _add_assignment(session, run, block, task, *, duration_minutes=10):
    session.add(
        ScheduleAssignment(
            schedule_run_id=run.id,
            task_id=task.id,
            block_id=block.id,
            starts_at=block.starts_at,
            ends_at=block.starts_at + timedelta(minutes=duration_minutes),
            assigned_resource_ids=[],
            validation_status="VALID",
        )
    )
    session.commit()


def test_dashboard_and_report_counts_match_seed_fixture(
    phase7a_client, phase7a_session
):
    scenario = phase7a_session.execute(
        select(SimulationScenario).where(SimulationScenario.is_active.is_(True))
    ).scalar_one()
    corridor = phase7a_session.execute(select(Corridor)).scalars().first()
    task = phase7a_session.execute(select(MaintenanceTask).limit(1)).scalar_one()
    start = scenario.simulation_start_at.replace(
        hour=0, minute=0, second=0, microsecond=0
    )
    end = start + timedelta(days=1)
    block_start = start + timedelta(hours=5)
    block_end = block_start + timedelta(hours=1)
    window = {
        "window_id": "dashboard-fixture-window",
        "section_id": str(task.section_id),
        "starts_at": block_start.isoformat(),
        "ends_at": block_end.isoformat(),
        "disruption_cost": 0,
        "nearby_high_impact_train_ids": [],
    }
    snapshot = _snapshot(start, end)
    snapshot["problem"]["tasks"] = [
        {
            "task_id": str(task.id),
            "asset_id": str(task.asset_id),
            "section_id": str(task.section_id),
            "priority_score": 50,
        }
    ]
    snapshot["problem"]["candidate_windows"] = [window]
    snapshot["problem"]["required_task_ids"] = [str(task.id)]
    snapshot["assets"] = [
        {
            "asset_id": str(task.asset_id),
            "section_id": str(task.section_id),
            "status": "NORMAL",
            "condition_score": 70,
        }
    ]
    run, block = _make_run(
        phase7a_session,
        status="FEASIBLE",
        snapshot=snapshot,
        with_block=True,
        start_at=start,
    )
    block.section_id = task.section_id
    block.starts_at = block_start
    block.ends_at = block_end
    phase7a_session.flush()
    phase7a_session.add(
        ScheduleAssignment(
            schedule_run_id=run.id,
            task_id=task.id,
            block_id=block.id,
            starts_at=block_start,
            ends_at=block_start + timedelta(minutes=10),
            assigned_resource_ids=[],
            validation_status="VALID",
        )
    )
    superseded_run, _ = _make_run(
        phase7a_session,
        status="FEASIBLE",
        snapshot=_snapshot(start, end),
        start_at=start,
    )
    superseded_run.created_at = run.created_at - timedelta(seconds=1)
    phase7a_session.add(
        SchedulingConflict(
            schedule_run_id=superseded_run.id,
            conflict_type="SECTION_CONFLICT",
            severity="WARNING",
            task_ids=[str(task.id)],
            section_id=task.section_id,
            reason_code="SECTION_CONFLICT",
            category="Section conflict",
            description="SIMULATED superseded-run conflict",
        )
    )
    train_runs = (
        phase7a_session.execute(
            select(TrainRun)
            .where(TrainRun.service_date == start.date())
            .order_by(TrainRun.id)
            .limit(2)
        )
        .scalars()
        .all()
    )
    assert len(train_runs) == 2
    train_runs[0].status = "RUNNING"
    train_runs[0].simulated_delay_minutes = 0
    train_runs[1].status = "RUNNING"
    train_runs[1].simulated_delay_minutes = (
        settings.dashboard_on_time_delay_threshold_minutes + 1
    )
    phase7a_session.commit()

    planner = _headers(_token(phase7a_session, "PLANNER"))
    dashboard = phase7a_client.get(
        f"/api/v1/dashboard/summary?corridor_id={corridor.id}&date={start.date()}",
        headers=planner,
    )
    assert dashboard.status_code == 200, dashboard.text
    summary = dashboard.json()
    assert summary["trains_in_corridor"] == 10
    assert summary["open_tasks"] == 25
    assert summary["critical_tasks"] == 5
    assert summary["latest_valid_run_id"] == str(run.id)
    assert summary["latest_valid_run_status"] == "FEASIBLE"
    assert summary["scheduled_count"] == 1
    assert summary["unassigned_count"] == 0
    assert summary["utilisation_pct"] == 16.67
    assert summary["open_conflicts"] == 0
    assert summary["open_alerts"] == 0
    assert summary["on_time_performance_pct"] == 50.0
    assert summary["on_time_threshold_minutes"] == (
        settings.dashboard_on_time_delay_threshold_minutes
    )
    assert summary["data_status"]["trains"] == "SIMULATED"

    phase7a_session.delete(superseded_run)
    phase7a_session.commit()

    report = phase7a_client.get("/api/v1/reports/summary", headers=planner)
    assert report.status_code == 200, report.text
    report_summary = report.json()
    assert report_summary["tasks_by_department_and_priority"] == [
        {"department": "ENG", "priority_band": "UNSCORED", "count": 10},
        {"department": "SNT", "priority_band": "UNSCORED", "count": 8},
        {"department": "TRD", "priority_band": "UNSCORED", "count": 7},
    ]
    assert report_summary["completed_task_count"] == 0
    assert report_summary["overdue_task_count"] == 3
    assert report_summary["scheduled_count"] == 1
    assert report_summary["unassigned_count"] == 0
    assert report_summary["block_utilisation_by_section"] == {
        str(task.section_id): {
            "occupied_minutes": 10.0,
            "block_minutes": 60.0,
            "utilisation_pct": 16.67,
        }
    }
    assert report_summary["conflicts_by_category"] == {}
    assert report_summary["train_disruption_proxy_pair"] is None
    assert report_summary["asset_availability_pct"] == 78.47


def test_approval_submit_approve_and_reject_round_trips(
    phase7a_client, phase7a_session
):
    planner = _headers(_token(phase7a_session, "PLANNER"))
    reviewer = _headers(_token(phase7a_session, "REVIEWER"))
    first, first_block = _make_run(phase7a_session, with_block=True)
    assert first_block is not None

    submitted = phase7a_client.post(
        f"/api/v1/scheduling/runs/{first.id}/submit", headers=planner
    )
    assert submitted.status_code == 200, submitted.text
    assert submitted.json()["review_status"] == "SUBMITTED"
    assert (
        "not a railway operational authorisation" in submitted.json()["demo_disclaimer"]
    )
    approved = phase7a_client.post(
        "/api/v1/approvals",
        json={"schedule_run_id": str(first.id), "decision": "APPROVED"},
        headers=reviewer,
    )
    assert approved.status_code == 201, approved.text
    assert approved.json()["decision"] == "APPROVED"
    phase7a_session.refresh(first)
    phase7a_session.refresh(first_block)
    assert first.review_status == "APPROVED"
    assert first_block.block_type == "APPROVED_DEMO"
    assert first_block.status == "APPROVED"
    assert (
        phase7a_session.scalar(
            select(func.count())
            .select_from(AuditLog)
            .where(
                AuditLog.entity_id == first.id,
                AuditLog.action == "SCHEDULE_RUN_APPROVED",
            )
        )
        == 1
    )
    history = phase7a_client.get(
        f"/api/v1/scheduling/runs/{first.id}/approvals", headers=reviewer
    )
    assert history.status_code == 200
    assert len(history.json()["items"]) == 1
    assert "demo_disclaimer" in history.json()

    second, _ = _make_run(phase7a_session)
    submitted = phase7a_client.post(
        f"/api/v1/scheduling/runs/{second.id}/submit", headers=planner
    )
    assert submitted.status_code == 200
    queue = phase7a_client.get(
        "/api/v1/approvals?status=SUBMITTED", headers=reviewer
    )
    assert queue.status_code == 200
    assert queue.json()["items"][0]["review_status"] == "SUBMITTED"
    assert "demo_disclaimer" in queue.json()
    rejected = phase7a_client.post(
        "/api/v1/approvals",
        json={
            "schedule_run_id": str(second.id),
            "decision": "REJECTED",
            "comment": "Review requested changes.",
        },
        headers=reviewer,
    )
    assert rejected.status_code == 201, rejected.text
    phase7a_session.refresh(second)
    assert second.review_status == "REJECTED"
    assert second.status == "OPTIMAL"


def test_approval_rbac_submitter_guard_and_unsubmitted_conflict(
    phase7a_client, phase7a_session
):
    run, _ = _make_run(phase7a_session)
    reviewer = _headers(_token(phase7a_session, "REVIEWER"))
    planner = _headers(_token(phase7a_session, "PLANNER"))
    admin = _headers(_token(phase7a_session, "ADMIN"))
    unsubmitted = phase7a_client.post(
        "/api/v1/approvals",
        json={"schedule_run_id": str(run.id), "decision": "APPROVED"},
        headers=reviewer,
    )
    assert unsubmitted.status_code == 409
    forbidden = phase7a_client.post(
        "/api/v1/approvals",
        json={"schedule_run_id": str(run.id), "decision": "APPROVED"},
        headers=planner,
    )
    assert forbidden.status_code == 403
    assert phase7a_client.get("/api/v1/approvals").status_code == 401

    admin_run, _ = _make_run(phase7a_session)
    submitted = phase7a_client.post(
        f"/api/v1/scheduling/runs/{admin_run.id}/submit", headers=admin
    )
    assert submitted.status_code == 200
    self_approval = phase7a_client.post(
        "/api/v1/approvals",
        json={"schedule_run_id": str(admin_run.id), "decision": "APPROVED"},
        headers=admin,
    )
    assert self_approval.status_code == 403
    missing = phase7a_client.get(f"/api/v1/approvals/{uuid.uuid4()}", headers=reviewer)
    assert missing.status_code == 404


def test_approval_revalidates_and_approval_transaction_is_atomic(
    phase7a_client, phase7a_session
):
    task = phase7a_session.execute(select(MaintenanceTask)).scalars().first()
    section_id = str(task.section_id)
    task_id = str(task.id)
    department_id = str(task.department_id)
    scenario = phase7a_session.execute(
        select(SimulationScenario).where(SimulationScenario.is_active.is_(True))
    ).scalar_one()
    start = scenario.simulation_start_at.replace(
        hour=0, minute=0, second=0, microsecond=0
    )
    end = start + timedelta(days=1)
    snapshot = _snapshot(
        start,
        end,
    )
    snapshot["problem"]["tasks"] = [
        {
            "task_id": task_id,
            "section_id": section_id,
            "department_id": department_id,
            "duration_minutes": task.estimated_duration_minutes,
            "priority_score": 50,
            "priority_band": "MEDIUM",
            "is_overdue": False,
            "required_skills": [],
            "required_equipment": [],
            "compatible_group_key": None,
            "earliest_start_at": None,
            "latest_finish_at": None,
            "asset_section_id": section_id,
            "due_at": None,
            "reported_at": start.isoformat(),
            "task_code": task.task_code,
            "asset_id": str(task.asset_id),
        }
    ]
    snapshot["problem"]["required_task_ids"] = [task_id]
    snapshot["problem"]["section_ids"] = [section_id]
    run, _ = _make_run(phase7a_session, snapshot=snapshot)
    planner = _headers(_token(phase7a_session, "PLANNER"))
    reviewer = _headers(_token(phase7a_session, "REVIEWER"))
    submitted = phase7a_client.post(
        f"/api/v1/scheduling/runs/{run.id}/submit", headers=planner
    )
    assert submitted.status_code == 200
    refused = phase7a_client.post(
        "/api/v1/approvals",
        json={"schedule_run_id": str(run.id), "decision": "APPROVED"},
        headers=reviewer,
    )
    assert refused.status_code == 409
    phase7a_session.refresh(run)
    assert run.review_status == "SUBMITTED"
    assert run.validation_status == "INVALID"
    assert (
        phase7a_session.scalar(
            select(func.count())
            .select_from(Approval)
            .where(Approval.schedule_run_id == run.id)
        )
        == 0
    )

    atomic_run, block = _make_run(phase7a_session, with_block=True)
    assert block is not None
    assert (
        phase7a_client.post(
            f"/api/v1/scheduling/runs/{atomic_run.id}/submit", headers=planner
        ).status_code
        == 200
    )

    def fail_before_approval_flush(session, _flush_context, _instances):
        if any(isinstance(item, Approval) for item in session.new):
            raise RuntimeError("SIMULATED approval transaction failure")

    event.listen(phase7a_session, "before_flush", fail_before_approval_flush)
    try:
        with pytest.raises(
            RuntimeError, match="SIMULATED approval transaction failure"
        ):
            ApprovalService(phase7a_session).decide(
                atomic_run.id,
                uuid.UUID(_token_user_id(reviewer)),
                "APPROVED",
                None,
            )
    finally:
        event.remove(phase7a_session, "before_flush", fail_before_approval_flush)
        phase7a_session.rollback()
    phase7a_session.refresh(atomic_run)
    phase7a_session.refresh(block)
    assert atomic_run.review_status == "SUBMITTED"
    assert block.status == "PROPOSED"
    assert (
        phase7a_session.scalar(
            select(func.count())
            .select_from(Approval)
            .where(Approval.schedule_run_id == atomic_run.id)
        )
        == 0
    )


def _token_user_id(headers: dict[str, str]) -> str:
    from jose import jwt

    from app.core.config import settings

    return jwt.decode(
        headers["Authorization"].removeprefix("Bearer "),
        settings.secret_key,
        algorithms=["HS256"],
    )["sub"]


def test_alert_triggers_deduplicate_status_rbac_and_audit(
    phase7a_client, phase7a_session
):
    tasks = phase7a_session.execute(select(MaintenanceTask).limit(3)).scalars().all()
    scheduled_task, resource_task, overdue_task = tasks
    scenario = phase7a_session.execute(
        select(SimulationScenario).where(SimulationScenario.is_active.is_(True))
    ).scalar_one()
    simulation_start = scenario.simulation_start_at
    start = simulation_start.replace(hour=0, minute=0, second=0, microsecond=0)
    end = start + timedelta(days=1)
    section_id = str(scheduled_task.section_id)
    old_window = {
        "window_id": "old-window",
        "section_id": section_id,
        "starts_at": start.isoformat(),
        "ends_at": (start + timedelta(hours=2)).isoformat(),
        "disruption_cost": 0,
        "nearby_high_impact_train_ids": [],
    }
    new_window = {
        **old_window,
        "window_id": "new-window",
        "starts_at": (start + timedelta(hours=3)).isoformat(),
        "ends_at": (start + timedelta(hours=5)).isoformat(),
    }
    parent_snapshot = _snapshot(start, end)
    parent_snapshot["problem"]["candidate_windows"] = [old_window]
    parent, _ = _make_run(
        phase7a_session,
        snapshot=parent_snapshot,
        review_status="NONE",
    )
    task_context = {
        str(scheduled_task.id): {
            "task_code": scheduled_task.task_code,
            "severity": "MEDIUM",
            "urgency": "ROUTINE",
            "due_at": None,
        },
        str(resource_task.id): {
            "task_code": resource_task.task_code,
            "severity": "HIGH",
            "urgency": "ROUTINE",
            "due_at": None,
        },
        str(overdue_task.id): {
            "task_code": overdue_task.task_code,
            "severity": "CRITICAL",
            "urgency": "IMMEDIATE",
            "due_at": (simulation_start - timedelta(days=1)).isoformat(),
        },
    }
    snapshot = _snapshot(
        start,
        end,
        task_alert_context=task_context,
        assets=[
            {
                "asset_id": str(task.asset_id),
                "section_id": str(task.section_id),
                "status": "NORMAL",
                "condition_score": 70,
            }
            for task in tasks
        ],
    )
    snapshot["problem"]["candidate_windows"] = [new_window]
    snapshot["problem"]["tasks"] = [
        {
            "task_id": str(task.id),
            "priority_score": 50,
            "asset_id": str(task.asset_id),
            "section_id": str(task.section_id),
        }
        for task in tasks
    ]
    snapshot["scenario"]["simulation_start_at"] = simulation_start.isoformat()
    run, block = _make_run(
        phase7a_session,
        status="UNKNOWN",
        review_status="NONE",
        snapshot=snapshot,
        parent_run_id=parent.id,
        configuration={
            "scenario_changes": [
                {
                    "kind": "TRAIN_DELAY_ADJUSTMENT",
                    "train_run_id": "SIMULATED-TRAIN-7A",
                    "delta_minutes": 45,
                }
            ]
        },
        with_block=True,
    )
    _add_assignment(phase7a_session, run, block, scheduled_task)
    phase7a_session.add_all(
        [
            SchedulingConflict(
                schedule_run_id=run.id,
                conflict_type="SECTION_CONFLICT",
                severity="CRITICAL",
                task_ids=[str(scheduled_task.id)],
                reason_code="SECTION_CONFLICT",
                category="Section conflict",
                description="SIMULATED validator conflict",
            ),
            SchedulingConflict(
                schedule_run_id=run.id,
                conflict_type="UNASSIGNED_TASK",
                severity="CRITICAL",
                task_ids=[str(resource_task.id)],
                reason_code="RESOURCE_UNAVAILABLE",
                category="Resource availability",
                description="SIMULATED resource shortage",
            ),
        ]
    )
    phase7a_session.commit()

    from app.services.alert_service import AlertService

    created = AlertService(phase7a_session).evaluate_run(run.id)
    categories = {alert["category"] for alert in created}
    assert categories == {
        "TRAIN_DELAY_BLOCK_IMPACT",
        "RESOURCE_SHORTAGE",
        "OVERDUE_CRITICAL_TASK",
        "BLOCK_CONFLICT",
        "LOW_UTILISATION",
        "SOLVER_INFEASIBLE",
    }
    assert {item["data_source_type"] for item in created} <= {"SIMULATED", "DERIVED"}
    phase7a_session.commit()
    assert AlertService(phase7a_session).evaluate_run(run.id) == []

    planner = _headers(_token(phase7a_session, "PLANNER"))
    coordinator = _headers(_token(phase7a_session, "DEPARTMENT_COORDINATOR"))
    listing = phase7a_client.get(
        "/api/v1/dashboard/alerts?status=OPEN&severity=WARNING&page=1&page_size=100",
        headers=planner,
    )
    assert listing.status_code == 200
    alert_id = next(
        item["id"]
        for item in listing.json()["items"]
        if item["category"] == "TRAIN_DELAY_BLOCK_IMPACT"
    )
    forbidden = phase7a_client.patch(
        f"/api/v1/dashboard/alerts/{alert_id}",
        json={"status": "ACKNOWLEDGED"},
        headers=coordinator,
    )
    assert forbidden.status_code == 403
    updated = phase7a_client.patch(
        f"/api/v1/dashboard/alerts/{alert_id}",
        json={"status": "ACKNOWLEDGED", "comment": "Reviewed in demo."},
        headers=planner,
    )
    assert updated.status_code == 200
    assert updated.json()["status"] == "ACKNOWLEDGED"
    assert (
        phase7a_session.scalar(
            select(func.count())
            .select_from(AuditLog)
            .where(
                AuditLog.entity_type == "Alert",
                AuditLog.entity_id == uuid.UUID(alert_id),
                AuditLog.action == "ALERT_STATUS_CHANGED",
            )
        )
        == 1
    )


def test_report_reuses_availability_metric_and_csv_sanitizes_formula_cells(
    phase7a_client, phase7a_session
):
    run, block = _make_run(phase7a_session, with_block=True)
    task = phase7a_session.execute(select(MaintenanceTask)).scalars().first()
    original_code = task.task_code
    task.task_code = '=HYPERLINK("x","x")'
    phase7a_session.flush()
    _add_assignment(phase7a_session, run, block, task)
    phase7a_session.commit()

    metrics = SchedulingService(phase7a_session).get_metrics(run.id)["metrics"]
    reviewer = _headers(_token(phase7a_session, "REVIEWER"))
    summary = phase7a_client.get("/api/v1/reports/summary", headers=reviewer)
    assert summary.status_code == 200, summary.text
    assert summary.json()["asset_availability_pct"] == metrics["asset_availability_pct"]

    exported = phase7a_client.get(
        f"/api/v1/reports/schedule/{run.id}.csv", headers=reviewer
    )
    assert exported.status_code == 200
    assert "start_asia_kolkata" in exported.text
    assert (
        "SIMULATED — demo schedule, requires authorised operational review"
        in exported.text
    )
    assert "'=HYPERLINK" in exported.text

    task.task_code = original_code
    phase7a_session.commit()
    failed, _ = _make_run(
        phase7a_session,
        status="FAILED",
        review_status="NONE",
    )
    failed_export = phase7a_client.get(
        f"/api/v1/reports/schedule/{failed.id}.csv", headers=reviewer
    )
    assert failed_export.status_code == 200
    assert "NO_ASSIGNMENTS" in failed_export.text
    assert "FAILED" in failed_export.text
    assert "NOT_RUN" in failed_export.text


def test_data_sources_endpoint_returns_manifest_connectors_and_provenance_counts(
    phase7a_client, phase7a_session
):
    planner = _headers(_token(phase7a_session, "PLANNER"))
    response = phase7a_client.get("/api/v1/data/sources", headers=planner)
    assert response.status_code == 200
    payload = response.json()
    assert payload["datasets"][0]["display_name"] == "Synthetic — authored for this project"
    assert payload["datasets"][0]["data_source_type"] == "SIMULATED"
    assert len(payload["connectors"]) == 6
    assert all(item["label"] == "SIMULATED adapter" for item in payload["connectors"])
    assert payload["provenance_counts"]["maintenance_tasks"]["SIMULATED"] > 0
    assert set(payload["provenance_types"]) == {
        "PUBLIC_REFERENCE", "SIMULATED", "MANUAL_DEMO", "DERIVED"
    }


def test_simulation_scenarios_list_and_activation_rbac(phase7a_client, phase7a_session):
    planner = _headers(_token(phase7a_session, "PLANNER"))
    reviewer = _headers(_token(phase7a_session, "REVIEWER"))
    response = phase7a_client.get("/api/v1/simulation/scenarios", headers=reviewer)
    assert response.status_code == 200
    scenarios = response.json()["items"]
    assert len(scenarios) == 5
    selected = next(item for item in scenarios if item["name"] == "peak_traffic")
    denied = phase7a_client.post(
        f"/api/v1/simulation/scenarios/{selected['id']}/activate", headers=reviewer
    )
    assert denied.status_code == 403
    activated = phase7a_client.post(
        f"/api/v1/simulation/scenarios/{selected['id']}/activate", headers=planner
    )
    assert activated.status_code == 200
    assert activated.json()["scenario_id"] == selected["id"]
    assert activated.json()["data_status"] == "SIMULATED"
    assert phase7a_session.get(SimulationScenario, selected["id"]).is_active is True


def test_settings_system_reports_read_only_runtime_and_scheduler_defaults(
    phase7a_client, phase7a_session
):
    reviewer = _headers(_token(phase7a_session, "REVIEWER"))
    response = phase7a_client.get("/api/v1/settings/system", headers=reviewer)

    assert response.status_code == 200
    payload = response.json()
    assert payload["app_version"] == "0.1.0"
    assert payload["environment"] == "test"
    assert payload["api_status"] == "ok"
    assert payload["database_status"] == "connected"
    assert payload["readiness_status"] == "READY"
    assert payload["migration_state"] == "CURRENT"
    assert payload["current_migration_heads"] == payload["expected_migration_heads"]
    assert payload["connector_backend"] == "simulated"
    assert payload["scheduler_defaults"] == {
        "default_time_limit_seconds": 8,
        "max_time_limit_seconds": 30,
        "safety_buffer_minutes": 5,
        "minimum_window_minutes": 30,
        "window_edge_proximity_minutes": 15,
        "default_objective_weights": {
            "priority": 100,
            "disruption": 30,
            "block_fragmentation": 15,
            "overdue_bonus": 10,
            "critical_bonus": 10,
        },
        "thresholds": {
            "low_utilisation_pct": 40.0,
            "asset_health_pct": 50.0,
            "on_time_delay_minutes": 5,
        },
    }
    assert "secret" not in response.text.lower()


def test_admin_user_create_status_and_audit_are_transactional(
    phase7a_client, phase7a_session
):
    admin = _headers(_token(phase7a_session, "ADMIN"))
    department = phase7a_session.execute(select(Department).limit(1)).scalar_one()
    email = f"settings-{uuid.uuid4()}@example.test"
    create_payload = {
        "email": email.upper(),
        "full_name": "Settings Test User",
        "role": "PLANNER",
        "department_id": str(department.id),
        "password": "SecurePassword123",
    }

    created = phase7a_client.post(
        "/api/v1/admin/users", json=create_payload, headers=admin
    )
    assert created.status_code == 201
    body = created.json()
    assert body["email"] == email
    assert body["department_name"] == department.name
    assert body["is_active"] is True
    assert "password" not in body
    assert "password_hash" not in body
    created_user = phase7a_session.get(User, body["id"])
    assert created_user is not None
    assert created_user.password_hash != create_payload["password"]
    assert verify_password(create_payload["password"], created_user.password_hash)

    listed = phase7a_client.get("/api/v1/admin/users?page=1&page_size=100", headers=admin)
    assert listed.status_code == 200
    assert any(item["id"] == body["id"] for item in listed.json()["items"])

    deactivated = phase7a_client.patch(
        f"/api/v1/admin/users/{body['id']}/status",
        json={"is_active": False},
        headers=admin,
    )
    assert deactivated.status_code == 200
    assert deactivated.json()["is_active"] is False
    activated = phase7a_client.patch(
        f"/api/v1/admin/users/{body['id']}/status",
        json={"is_active": True},
        headers=admin,
    )
    assert activated.status_code == 200
    assert activated.json()["is_active"] is True

    audit_actions = phase7a_session.execute(
        select(AuditLog.action)
        .where(AuditLog.entity_id == uuid.UUID(body["id"]))
    ).scalars().all()
    assert set(audit_actions) == {"USER_CREATED", "USER_DEACTIVATED", "USER_ACTIVATED"}
    assert len(audit_actions) == 3
    audit_rows = phase7a_session.execute(
        select(AuditLog).where(AuditLog.entity_id == uuid.UUID(body["id"]))
    ).scalars().all()
    assert all("password" not in str(row.after_data).lower() for row in audit_rows)


def test_admin_user_permissions_self_deactivation_and_validation(
    phase7a_client, phase7a_session
):
    admin = _headers(_token(phase7a_session, "ADMIN"))
    planner = _headers(_token(phase7a_session, "PLANNER"))
    create_path = "/api/v1/admin/users"

    assert phase7a_client.get(create_path, headers=planner).status_code == 403
    denied_create = phase7a_client.post(
        create_path,
        json={
            "email": f"denied-{uuid.uuid4()}@example.test",
            "role": "PLANNER",
            "password": "SecurePassword123",
        },
        headers=planner,
    )
    assert denied_create.status_code == 403

    invalid_password = phase7a_client.post(
        create_path,
        json={
            "email": f"weak-{uuid.uuid4()}@example.test",
            "role": "PLANNER",
            "password": "weakpassword1",
        },
        headers=admin,
    )
    assert invalid_password.status_code == 422
    invalid_role = phase7a_client.post(
        create_path,
        json={
            "email": f"role-{uuid.uuid4()}@example.test",
            "role": "OPERATOR",
            "password": "SecurePassword123",
        },
        headers=admin,
    )
    assert invalid_role.status_code == 422

    admin_user = phase7a_session.execute(
        select(User).where(User.role == "ADMIN", User.is_active.is_(True)).limit(1)
    ).scalar_one()
    self_deactivation = phase7a_client.patch(
        f"/api/v1/admin/users/{admin_user.id}/status",
        json={"is_active": False},
        headers=admin,
    )
    assert self_deactivation.status_code == 409
    assert self_deactivation.json()["error"]["code"] == "SELF_DEACTIVATION"
    assert phase7a_session.get(User, admin_user.id).is_active is True

    missing_user = phase7a_client.patch(
        f"/api/v1/admin/users/{uuid.uuid4()}/status",
        json={"is_active": False},
        headers=admin,
    )
    assert missing_user.status_code == 404
