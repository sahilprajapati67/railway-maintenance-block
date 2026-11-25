"""Milestone 6B scheduling persistence and API tests (SIMULATED data only)."""

from __future__ import annotations

import json
import os
import uuid
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace

import pytest
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import sessionmaker

from app.core.auth import create_access_token
from app.core.config import settings
from app.core.database import get_db
from app.main import app
from app.models.entities import (
    AuditLog,
    Corridor,
    MaintenanceBlock,
    MaintenanceTask,
    RailwaySection,
    ScheduleAssignment,
    ScheduleRun,
    SchedulingConflict,
    SimulationScenario,
    User,
)
from app.scheduling.baseline_planner import GreedyBaselinePlanner
from app.scheduling.conflict_explainer import ConflictExplainer
from app.scheduling.data_loader import load_scheduling_problem
from app.scheduling.metrics import calculate_schedule_metrics
from app.scheduling.ortools_scheduler import OrtoolsScheduler
from app.scheduling.schedule_validator import ScheduleValidator
from app.scheduling.types import (
    Assignment,
    CandidateWindow,
    SchedulerResult,
    SchedulingProblem,
    TaskInput,
    ValidationResult,
)
from app.schemas.schemas import ScheduleRunRequest, WhatIfRequest
from app.services.scheduling_service import (
    SchedulingService,
    SchedulingServiceError,
)
from scripts.seed_demo import seed_database


@pytest.fixture(scope="module")
def scheduling_session():
    backend_dir = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
    cfg = Config(os.path.join(backend_dir, "alembic.ini"))
    cfg.set_main_option("sqlalchemy.url", settings.test_database_url)
    cfg.set_main_option("script_location", os.path.join(backend_dir, "migrations"))
    command.upgrade(cfg, "head")
    engine = create_engine(settings.test_database_url)
    session_factory = sessionmaker(autocommit=False, autoflush=False, bind=engine)
    session = session_factory()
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
    session.close()
    engine.dispose()


@pytest.fixture(scope="module")
def scheduling_client(scheduling_session):
    def override_get_db():
        yield scheduling_session

    app.dependency_overrides[get_db] = override_get_db
    with TestClient(app) as client:
        yield client
    app.dependency_overrides.clear()


def _token(session, role: str) -> str:
    user = session.query(User).filter(User.role == role).first()
    return create_access_token({"sub": str(user.id), "role": user.role})


def _headers(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


def _request_data(session, horizon: str = "DAY", task_ids=None) -> dict:
    scenario = (
        session.query(SimulationScenario)
        .filter(SimulationScenario.is_active.is_(True))
        .first()
    )
    corridor = session.query(Corridor).first()
    start = scenario.simulation_start_at.replace(
        hour=0, minute=0, second=0, microsecond=0
    )
    days = {"DAY": 1, "WEEK": 7, "MONTH": 31}[horizon]
    return {
        "corridor_id": str(corridor.id),
        "planning_start_at": start.isoformat(),
        "planning_end_at": (start + timedelta(days=days)).isoformat(),
        "task_ids": task_ids or [],
        "time_limit_seconds": 30,
        "scenario_id": str(scenario.id),
        "planning_horizon": horizon,
    }


def _create_conflict_status_fixture(
    session,
    *,
    conflict_type="MISSING_ROUTE_TRAFFIC",
    severity="WARNING",
    review_status="NONE",
):
    corridor = session.query(Corridor).first()
    scenario = session.query(SimulationScenario).filter_by(is_active=True).first()
    start = scenario.simulation_start_at.replace(
        hour=0, minute=0, second=0, microsecond=0
    )
    run = ScheduleRun(
        name="SIMULATED conflict status test",
        corridor_id=corridor.id,
        planning_start_at=start,
        planning_end_at=start + timedelta(days=1),
        status="FEASIBLE",
        validation_status="VALID",
        review_status=review_status,
        input_snapshot={},
    )
    session.add(run)
    session.flush()
    conflict = SchedulingConflict(
        schedule_run_id=run.id,
        conflict_type=conflict_type,
        severity=severity,
        task_ids=[],
        train_run_ids=[],
        category="Missing route/traffic data",
        description="SIMULATED conflict status test record",
    )
    session.add(conflict)
    session.commit()
    return run, conflict


def test_create_validate_and_save_draft_persists_atomically(
    scheduling_client, scheduling_session
):
    planner_token = _token(scheduling_session, "PLANNER")
    response = scheduling_client.post(
        "/api/v1/scheduling/runs",
        json=_request_data(scheduling_session),
        headers=_headers(planner_token),
    )
    assert response.status_code == 201, response.text
    body = response.json()
    assert body["status"] in {"OPTIMAL", "FEASIBLE"}
    assert body["validation_status"] == "VALID"
    assert body["review_status"] == "NONE"
    assert body["data_status"] == "MIXED"
    assert (
        body["demo_disclaimer"]
        == "Proposed demo schedule — requires authorised operational review."
    )

    run_id = uuid.UUID(body["schedule_run_id"])
    scheduling_session.expire_all()
    run = scheduling_session.get(ScheduleRun, run_id)
    assert run is not None
    assert run.input_snapshot["problem"]["tasks"]
    assert run.input_snapshot["priorities"]
    assert run.input_snapshot["scenario"]["scenario_config"]
    assert run.configuration["objective_weights"]["priority"] == 100
    assert run.configuration["solver_version"]
    timeline_response = scheduling_client.get(
        f"/api/v1/scheduling/runs/{run_id}/timeline",
        headers=_headers(planner_token),
    )
    assert timeline_response.status_code == 200, timeline_response.text
    timeline = timeline_response.json()
    stored_timeline = run.input_snapshot["timeline"]
    assert [
        item["window_id"] for item in timeline["candidate_windows"]
    ] == [
        item["window_id"] for item in stored_timeline["candidate_windows"]
    ]
    assert [
        (
            item["train_run_id"],
            datetime.fromisoformat(item["raw_starts_at"]),
            datetime.fromisoformat(item["raw_ends_at"]),
            datetime.fromisoformat(item["buffered_starts_at"]),
            datetime.fromisoformat(item["buffered_ends_at"]),
        )
        for item in timeline["occupancies"]
    ] == [
        (
            item["train_run_id"],
            datetime.fromisoformat(item["raw_starts_at"]),
            datetime.fromisoformat(item["raw_ends_at"]),
            datetime.fromisoformat(item["buffered_starts_at"]),
            datetime.fromisoformat(item["buffered_ends_at"]),
        )
        for item in stored_timeline["occupancies"]
    ]
    assert timeline["sections"] == stored_timeline["sections"]
    assert timeline["planning_horizon"] == "DAY"
    assert (
        datetime.fromisoformat(timeline["snapshot_created_at"]) == run.created_at
    )
    assert timeline["priorities"] == run.input_snapshot["priorities"]
    assert timeline["data_status"] == "SIMULATED"
    assert timeline["provenance"]["candidate_windows"] == "DERIVED"
    assert timeline["high_impact_definition"]
    assert all(item["train_number"] for item in timeline["occupancies"])
    assert all(
        item["buffered_starts_at"] < item["raw_starts_at"]
        and item["buffered_ends_at"] > item["raw_ends_at"]
        for item in timeline["occupancies"]
    )
    saved_window_ids = {
        item["window_id"] for item in stored_timeline["candidate_windows"]
    }
    assert all(
        item["window_id"] in saved_window_ids
        for item in run.input_snapshot["solver_result"]["assignments"]
    )
    assignments = (
        scheduling_session.query(ScheduleAssignment)
        .filter(ScheduleAssignment.schedule_run_id == run_id)
        .all()
    )
    assert assignments
    assert all(item.block_id for item in assignments)
    blocks = (
        scheduling_session.query(MaintenanceBlock)
        .filter(MaintenanceBlock.source_schedule_run_id == run_id)
        .all()
    )
    assert blocks
    assert all(
        block.block_type == "PROPOSED"
        and block.status == "PROPOSED"
        and block.data_source_type == "DERIVED"
        for block in blocks
    )
    assert (
        scheduling_session.query(SchedulingConflict)
        .filter(SchedulingConflict.schedule_run_id == run_id)
        .count()
        >= body["unassigned_task_count"]
    )
    reviewer_headers = _headers(_token(scheduling_session, "REVIEWER"))
    assignment_page = scheduling_client.get(
        f"/api/v1/scheduling/runs/{run_id}/assignments?page_size=100",
        headers=reviewer_headers,
    )
    assert assignment_page.status_code == 200
    assert assignment_page.json()["total"] == body["scheduled_task_count"]
    assert {
        item["window_id"] for item in assignment_page.json()["items"]
    }.issubset(saved_window_ids)
    conflict_page = scheduling_client.get(
        f"/api/v1/scheduling/runs/{run_id}/conflicts?page_size=1",
        headers=reviewer_headers,
    )
    assert conflict_page.status_code == 200
    unassigned_page = scheduling_client.get(
        f"/api/v1/scheduling/runs/{run_id}/unassigned?page_size=100",
        headers=reviewer_headers,
    )
    assert unassigned_page.status_code == 200
    assert unassigned_page.json()["total"] == body["unassigned_task_count"]
    assert all(
        len(item["task_ids"]) == 1 for item in unassigned_page.json()["items"]
    )

    validated = scheduling_client.post(
        f"/api/v1/scheduling/runs/{run_id}/validate",
        headers=_headers(planner_token),
    )
    assert validated.status_code == 200, validated.text
    assert validated.json()["validation_status"] == "VALID"
    saved = scheduling_client.post(
        f"/api/v1/scheduling/runs/{run_id}/save-draft",
        headers=_headers(planner_token),
    )
    assert saved.status_code == 200, saved.text
    assert saved.json()["review_status"] == "DRAFT"
    audit_actions = {
        row.action
        for row in scheduling_session.query(AuditLog)
        .filter(AuditLog.entity_id == run_id)
        .all()
    }
    assert {
        "SCHEDULE_RUN_CREATED",
        "SCHEDULE_RUN_VALIDATED",
        "SCHEDULE_RUN_SAVED_AS_DRAFT",
    }.issubset(audit_actions)

    assignments[0].starts_at = run.planning_start_at - timedelta(hours=1)
    scheduling_session.commit()
    invalid = scheduling_client.post(
        f"/api/v1/scheduling/runs/{run_id}/validate",
        headers=_headers(planner_token),
    )
    assert invalid.status_code == 200, invalid.text
    assert invalid.json()["status"] == "FAILED"
    assert invalid.json()["validation_status"] == "INVALID"
    assert invalid.json()["validation"]["hard_constraint_violations"] > 0
    rejected = scheduling_client.post(
        f"/api/v1/scheduling/runs/{run_id}/save-draft",
        headers=_headers(planner_token),
    )
    assert rejected.status_code == 409
    failed_timeline = scheduling_client.get(
        f"/api/v1/scheduling/runs/{run_id}/timeline",
        headers=_headers(_token(scheduling_session, "REVIEWER")),
    )
    assert failed_timeline.status_code == 200
    assert failed_timeline.json()["schedule_run_id"] == str(run_id)


def test_timeline_range_uses_snapshot_without_writes(
    scheduling_client, scheduling_session
):
    payload = _request_data(scheduling_session, "DAY")
    planner = _headers(_token(scheduling_session, "PLANNER"))
    created = scheduling_client.post(
        "/api/v1/scheduling/runs", json=payload, headers=planner
    )
    assert created.status_code == 201, created.text
    run_id = uuid.UUID(created.json()["schedule_run_id"])
    run = scheduling_session.get(ScheduleRun, run_id)
    snapshot_timeline = run.input_snapshot["timeline"]
    range_start = datetime.fromisoformat(snapshot_timeline["planning_start_at"])
    range_end = datetime.fromisoformat(snapshot_timeline["planning_end_at"])
    counts_before = {
        model.__tablename__: scheduling_session.query(model).count()
        for model in (
            ScheduleRun,
            ScheduleAssignment,
            MaintenanceBlock,
            SchedulingConflict,
            AuditLog,
        )
    }
    updated_at = run.updated_at
    headers = _headers(_token(scheduling_session, "REVIEWER"))

    full_response = scheduling_client.get(
        f"/api/v1/scheduling/runs/{run_id}/timeline",
        headers=headers,
    )
    assert full_response.status_code == 200, full_response.text
    full_body = full_response.json()

    def normalize_timestamps(value):
        if isinstance(value, dict):
            return {key: normalize_timestamps(item) for key, item in value.items()}
        if isinstance(value, list):
            return [normalize_timestamps(item) for item in value]
        if isinstance(value, str) and "T" in value:
            try:
                return datetime.fromisoformat(value.replace("Z", "+00:00"))
            except ValueError:
                pass
        return value

    for key in (
        "planning_start_at",
        "planning_end_at",
        "planning_horizon",
        "snapshot_created_at",
        "sections",
        "candidate_windows",
        "occupancies",
        "high_impact_definition",
        "provenance",
    ):
        assert normalize_timestamps(full_body[key]) == normalize_timestamps(
            snapshot_timeline[key]
        )
    assert full_body["schedule_run_id"] == str(run_id)
    assert full_body["data_status"] == "SIMULATED"

    filtered = scheduling_client.get(
        f"/api/v1/scheduling/runs/{run_id}/timeline",
        params={
            "from": (range_start + timedelta(hours=4)).isoformat(),
            "to": (range_start + timedelta(hours=8)).isoformat(),
        },
        headers=headers,
    )
    assert filtered.status_code == 200, filtered.text
    body = filtered.json()
    filter_start = datetime.fromisoformat(body["from_at"])
    filter_end = datetime.fromisoformat(body["to_at"])
    expected_windows = [
        item
        for item in snapshot_timeline["candidate_windows"]
        if datetime.fromisoformat(item["starts_at"]) < filter_end
        and filter_start < datetime.fromisoformat(item["ends_at"])
    ]
    assert [
        (item["window_id"], item["section_id"])
        for item in body["candidate_windows"]
    ] == [(item["window_id"], item["section_id"]) for item in expected_windows]
    expected_occupancies = [
        item
        for item in snapshot_timeline["occupancies"]
        if datetime.fromisoformat(item["buffered_starts_at"]) < filter_end
        and filter_start < datetime.fromisoformat(item["buffered_ends_at"])
    ]
    assert [
        (item["train_run_id"], item["section_id"])
        for item in body["occupancies"]
    ] == [
        (item["train_run_id"], item["section_id"]) for item in expected_occupancies
    ]
    out_of_range = scheduling_client.get(
        f"/api/v1/scheduling/runs/{run_id}/timeline",
        params={"from": (range_end + timedelta(minutes=1)).isoformat()},
        headers=headers,
    )
    assert out_of_range.status_code == 422
    run_detail = scheduling_client.get(
        f"/api/v1/scheduling/runs/{run_id}", headers=headers
    )
    assert run_detail.status_code == 200
    assert "input_snapshot" not in run_detail.json()

    scheduling_session.expire_all()
    assert scheduling_session.get(ScheduleRun, run_id).updated_at == updated_at
    assert {
        model.__tablename__: scheduling_session.query(model).count()
        for model in (
            ScheduleRun,
            ScheduleAssignment,
            MaintenanceBlock,
            SchedulingConflict,
            AuditLog,
        )
    } == counts_before


def test_schedule_rbac_not_found_and_request_validation(
    scheduling_client, scheduling_session
):
    data = _request_data(scheduling_session)
    assert (
        scheduling_client.post("/api/v1/scheduling/runs", json=data).status_code == 401
    )
    coordinator = _headers(_token(scheduling_session, "DEPARTMENT_COORDINATOR"))
    assert (
        scheduling_client.post(
            "/api/v1/scheduling/runs",
            json=data,
            headers=coordinator,
        ).status_code
        == 403
    )
    reviewer = _headers(_token(scheduling_session, "REVIEWER"))
    page = scheduling_client.get(
        "/api/v1/scheduling/runs?page=1&page_size=1",
        headers=reviewer,
    )
    assert page.status_code == 200
    assert page.json()["page"] == 1
    assert page.json()["page_size"] == 1
    assert page.json()["total"] >= 1
    missing = scheduling_client.get(
        f"/api/v1/scheduling/runs/{uuid.uuid4()}",
        headers=reviewer,
    )
    assert missing.status_code == 404
    assert (
        scheduling_client.get(
            f"/api/v1/scheduling/runs/{uuid.uuid4()}/timeline"
        ).status_code
        == 401
    )
    assert (
        scheduling_client.get(
            f"/api/v1/scheduling/runs/{uuid.uuid4()}/timeline",
            headers=reviewer,
        ).status_code
        == 404
    )

    invalid_range = dict(data)
    invalid_range["planning_end_at"] = invalid_range["planning_start_at"]
    assert (
        scheduling_client.post(
            "/api/v1/scheduling/runs",
            json=invalid_range,
            headers=_headers(_token(scheduling_session, "PLANNER")),
        ).status_code
        == 422
    )
    invalid_bonus = dict(data)
    invalid_bonus["objective_weights"] = {
        "priority": 50,
        "overdue_bonus": 51,
    }
    assert (
        scheduling_client.post(
            "/api/v1/scheduling/runs",
            json=invalid_bonus,
            headers=_headers(_token(scheduling_session, "PLANNER")),
        ).status_code
        == 422
    )


def test_conflict_status_rbac_validation_audit_and_no_op(
    scheduling_client, scheduling_session
):
    run, conflict = _create_conflict_status_fixture(scheduling_session)
    endpoint = f"/api/v1/scheduling/conflicts/{conflict.id}"
    assert scheduling_client.patch(
        endpoint, json={"status": "RESOLVED"}
    ).status_code == 401
    for role in ("REVIEWER", "DEPARTMENT_COORDINATOR"):
        assert (
            scheduling_client.patch(
                endpoint,
                json={"status": "RESOLVED"},
                headers=_headers(_token(scheduling_session, role)),
            ).status_code
            == 403
        )
    planner = _headers(_token(scheduling_session, "PLANNER"))
    assert (
        scheduling_client.patch(
            f"/api/v1/scheduling/conflicts/{uuid.uuid4()}",
            json={"status": "RESOLVED"},
            headers=planner,
        ).status_code
        == 404
    )
    for body in (
        {"status": "IGNORED"},
        {"status": "DISMISSED"},
        {"status": "DISMISSED", "comment": "  "},
        {"status": "RESOLVED", "comment": "x" * 1001},
    ):
        assert scheduling_client.patch(
            endpoint, json=body, headers=planner
        ).status_code == 422

    before_run_state = (run.status, run.validation_status, run.review_status)
    updated = scheduling_client.patch(
        endpoint,
        json={"status": "RESOLVED", "comment": "  reviewed  "},
        headers=planner,
    )
    assert updated.status_code == 200, updated.text
    body = updated.json()
    assert body["status"] == "RESOLVED"
    assert body["status_comment"] == "reviewed"
    assert body["status_updated_by"] == str(
        scheduling_session.query(User).filter_by(role="PLANNER").first().id
    )
    assert body["status_updated_at"] is not None
    assert body["triage_only"] is True
    scheduling_session.expire_all()
    refreshed_run = scheduling_session.get(ScheduleRun, run.id)
    assert (
        refreshed_run.status,
        refreshed_run.validation_status,
        refreshed_run.review_status,
    ) == before_run_state

    audit = (
        scheduling_session.query(AuditLog)
        .filter(
            AuditLog.entity_id == conflict.id,
            AuditLog.action == "SCHEDULING_CONFLICT_STATUS_CHANGED",
        )
        .one()
    )
    assert audit.before_data == {"status": "OPEN", "comment": None}
    assert audit.after_data == {"status": "RESOLVED", "comment": "reviewed"}
    updated_at = body["status_updated_at"]
    no_op = scheduling_client.patch(
        endpoint,
        json={"status": "RESOLVED", "comment": "ignored replacement"},
        headers=planner,
    )
    assert no_op.status_code == 200
    assert no_op.json()["status_comment"] == "reviewed"
    assert no_op.json()["status_updated_at"] == updated_at
    assert (
        scheduling_session.query(AuditLog)
        .filter(
            AuditLog.entity_id == conflict.id,
            AuditLog.action == "SCHEDULING_CONFLICT_STATUS_CHANGED",
        )
        .count()
        == 1
    )


def test_conflict_status_approved_and_hard_dismissal_are_rejected(
    scheduling_client, scheduling_session
):
    approved_run, approved_conflict = _create_conflict_status_fixture(
        scheduling_session, review_status="APPROVED"
    )
    planner = _headers(_token(scheduling_session, "PLANNER"))
    approved_response = scheduling_client.patch(
        f"/api/v1/scheduling/conflicts/{approved_conflict.id}",
        json={"status": "RESOLVED"},
        headers=planner,
    )
    assert approved_response.status_code == 409
    assert approved_response.json()["error"]["code"] == (
        "APPROVED_RUN_CONFLICT_STATUS"
    )
    assert approved_run.review_status == "APPROVED"

    _run, hard_conflict = _create_conflict_status_fixture(
        scheduling_session,
        conflict_type="SECTION_OVERLAP",
        severity="CRITICAL",
    )
    hard_response = scheduling_client.patch(
        f"/api/v1/scheduling/conflicts/{hard_conflict.id}",
        json={"status": "DISMISSED", "comment": "not a hard violation"},
        headers=planner,
    )
    assert hard_response.status_code == 409
    assert hard_response.json()["error"]["code"] == (
        "HARD_CONFLICT_CANNOT_BE_DISMISSED"
    )


def test_conflict_list_filters_and_returns_triage_metadata(
    scheduling_client, scheduling_session
):
    run, conflict = _create_conflict_status_fixture(scheduling_session)
    scheduling_session.add(
        SchedulingConflict(
            schedule_run_id=run.id,
            conflict_type="SECTION_OVERLAP",
            severity="CRITICAL",
            task_ids=[],
            train_run_ids=[],
            category="Track section overlap",
            description="SIMULATED second conflict",
            status="RESOLVED",
            status_comment="reviewed",
        )
    )
    scheduling_session.commit()
    response = scheduling_client.get(
        f"/api/v1/scheduling/runs/{run.id}/conflicts",
        params={
            "category": conflict.category,
            "severity": "WARNING",
            "status": "OPEN",
        },
        headers=_headers(_token(scheduling_session, "REVIEWER")),
    )
    assert response.status_code == 200
    assert response.json()["total"] == 1
    item = response.json()["items"][0]
    assert item["id"] == str(conflict.id)
    assert item["status_comment"] is None
    assert item["status_updated_by"] is None
    assert item["status_updated_at"] is None
    assert item["triage_only"] is True


def test_conflict_validation_preserves_triage_for_matching_conflict(
    scheduling_client, scheduling_session
):
    data = _request_data(scheduling_session)
    data["time_limit_seconds"] = 2
    planner = _headers(_token(scheduling_session, "PLANNER"))
    created = scheduling_client.post(
        "/api/v1/scheduling/runs", json=data, headers=planner
    )
    assert created.status_code == 201, created.text
    run_id = uuid.UUID(created.json()["schedule_run_id"])
    conflict = (
        scheduling_session.query(SchedulingConflict)
        .filter(
            SchedulingConflict.schedule_run_id == run_id,
            SchedulingConflict.conflict_type == "UNASSIGNED_TASK",
        )
        .first()
    )
    assert conflict is not None
    conflict_identity = {
        "task_ids": list(conflict.task_ids or []),
        "reason_code": conflict.reason_code,
        "category": conflict.category,
        "section_id": str(conflict.section_id) if conflict.section_id else None,
    }
    updated = scheduling_client.patch(
        f"/api/v1/scheduling/conflicts/{conflict.id}",
        json={"status": "RESOLVED", "comment": "triaged before revalidation"},
        headers=planner,
    )
    assert updated.status_code == 200
    validation = scheduling_client.post(
        f"/api/v1/scheduling/runs/{run_id}/validate", headers=planner
    )
    assert validation.status_code == 200, validation.text
    conflicts = scheduling_client.get(
        f"/api/v1/scheduling/runs/{run_id}/conflicts?page_size=100",
        headers=planner,
    )
    assert conflicts.status_code == 200
    preserved = next(
        item
        for item in conflicts.json()["items"]
        if item["conflict_type"] == "UNASSIGNED_TASK"
        and item["task_ids"] == conflict_identity["task_ids"]
        and item["reason_code"] == conflict_identity["reason_code"]
        and item["category"] == conflict_identity["category"]
        and item["section_id"] == conflict_identity["section_id"]
    )
    assert preserved["status"] == "RESOLVED"
    assert preserved["status_comment"] == "triaged before revalidation"
    assert preserved["status_updated_by"] == updated.json()["status_updated_by"]
    assert preserved["status_updated_at"] == updated.json()["status_updated_at"]


def test_conflict_dismissal_check_constraint_rejects_blank_comment(
    scheduling_session,
):
    run, _conflict = _create_conflict_status_fixture(scheduling_session)
    invalid = SchedulingConflict(
        schedule_run_id=run.id,
        conflict_type="MISSING_ROUTE_TRAFFIC",
        severity="WARNING",
        category="Missing route/traffic data",
        description="SIMULATED invalid dismissed conflict",
        status="DISMISSED",
        status_comment="  ",
    )
    scheduling_session.add(invalid)
    with pytest.raises(IntegrityError):
        scheduling_session.flush()
    scheduling_session.rollback()


def test_bonus_omitted_zero_and_invalid_values():
    base = {
        "corridor_id": uuid.uuid4(),
        "planning_start_at": "2026-01-01T00:00:00Z",
        "planning_end_at": "2026-01-02T00:00:00Z",
    }
    omitted = ScheduleRunRequest.model_validate(base)
    zero = ScheduleRunRequest.model_validate(
        {
            **base,
            "objective_weights": {
                "priority": 100,
                "overdue_bonus": 0,
                "critical_bonus": 0,
            },
        }
    )
    assert omitted.objective_weights.overdue_bonus is None
    assert zero.objective_weights.overdue_bonus == 0
    with pytest.raises(ValueError):
        ScheduleRunRequest.model_validate(
            {
                **base,
                "objective_weights": {
                    "priority": 20,
                    "overdue_bonus": 21,
                },
            }
        )


@pytest.mark.parametrize("horizon", ["DAY", "WEEK", "MONTH"])
def test_seeded_horizons_validate_and_report_solve_time(
    scheduling_client,
    scheduling_session,
    horizon,
):
    scenario = (
        scheduling_session.query(SimulationScenario)
        .filter(SimulationScenario.is_active.is_(True))
        .first()
    )
    corridor = scheduling_session.query(Corridor).first()
    data = _request_data(scheduling_session, horizon)
    start = scenario.simulation_start_at.replace(
        hour=0, minute=0, second=0, microsecond=0
    )
    end = start + timedelta(days={"DAY": 1, "WEEK": 7, "MONTH": 31}[horizon])
    problem = load_scheduling_problem(
        scheduling_session,
        str(corridor.id),
        start,
        end,
        scenario_name=scenario.name,
        repeat_daily_schedule=horizon != "DAY",
    )
    service = SchedulingService(scheduling_session)
    daily_pairs = service._largest_daily_pair_count(problem)
    total_pairs = service._candidate_pairs(problem)
    assert total_pairs <= settings.max_candidate_pairs
    assert daily_pairs <= total_pairs
    expected_windows = {"DAY": 16, "WEEK": 64, "MONTH": 256}[horizon]
    expected_pairs = {"DAY": 50, "WEEK": 200, "MONTH": 800}[horizon]
    assert len(problem.candidate_windows) == expected_windows
    assert total_pairs == expected_pairs
    for day_index in range({"DAY": 1, "WEEK": 7, "MONTH": 31}[horizon]):
        day_start = start + timedelta(days=day_index)
        day_end = day_start + timedelta(days=1)
        assert any(
            window.starts_at < day_end and window.ends_at > day_start
            for window in problem.candidate_windows
        )
        assert any(
            occupancy.starts_at < day_end and occupancy.ends_at > day_start
            for occupancy in problem.occupancies
        )

    response = scheduling_client.post(
        "/api/v1/scheduling/runs",
        json=data,
        headers=_headers(_token(scheduling_session, "PLANNER")),
    )
    assert response.status_code == 201, response.text
    result = response.json()
    timings = result["timings_ms"]
    run = scheduling_session.get(ScheduleRun, uuid.UUID(result["schedule_run_id"]))
    configuration = run.configuration
    print(
        f"horizon={horizon} requested_limit_seconds={data['time_limit_seconds']} "
        f"candidate_pairs={configuration['candidate_pairs']} "
        f"daily_candidate_pairs={daily_pairs} solver_mode={configuration['solver_mode']} "
        f"solve_time_ms={result['solve_time_ms']} total_time_ms={result['total_time_ms']} "
        f"input_load_ms={timings['input_load_ms']} "
        f"occupancy_generation_ms={timings['occupancy_generation_ms']} "
        f"window_generation_ms={timings['window_generation_ms']} "
        f"addability_checks_ms={timings['addability_checks_ms']} "
        f"conflict_explanation_ms={timings['conflict_explanation_ms']} "
        f"conflict_persistence_ms={timings['conflict_persistence_ms']} "
        f"model_build_ms={timings['model_build_ms']} "
        f"validation_ms={timings['validation_ms']} "
        f"persistence_ms={timings['persistence_ms']} "
        f"status={result['status']} solver_status={result['solver_status']} "
        f"scheduled={result['scheduled_task_count']}"
    )
    assert result["validation"]["hard_constraint_violations"] == 0
    assert result["validation_status"] == "VALID"
    assert result["status"] in {"OPTIMAL", "FEASIBLE"}
    assert result["solve_time_ms"] <= data["time_limit_seconds"] * 1000
    assert result["solve_time_ms"] == run.solve_time_ms
    assert run.total_time_ms >= result["solve_time_ms"]
    assert result["total_time_ms"] == run.total_time_ms
    assert run.configuration["timings_ms"]["total_time_ms"] == run.total_time_ms
    assert run.configuration["timings_ms"]["addability_checks_ms"] >= 0
    assert run.configuration["timings_ms"]["conflict_explanation_ms"] >= 0
    assert run.configuration["timings_ms"]["conflict_persistence_ms"] >= 0
    assert run.configuration["solver_mode"] == "SINGLE_MODEL"
    if horizon == "MONTH":
        timeline_response = scheduling_client.get(
            f"/api/v1/scheduling/runs/{run.id}/timeline",
            headers=_headers(_token(scheduling_session, "REVIEWER")),
        )
        assert timeline_response.status_code == 200, timeline_response.text
        payload_size = len(timeline_response.content)
        print(
            f"MONTH_TIMELINE_RESPONSE_BYTES={payload_size} "
            f"LIMIT_BYTES={2 * 1024 * 1024}"
        )
        assert payload_size <= 2 * 1024 * 1024
    day_count = {"DAY": 1, "WEEK": 7, "MONTH": 31}[horizon]
    assignment_rows = (
        scheduling_session.query(ScheduleAssignment)
        .filter(ScheduleAssignment.schedule_run_id == run.id)
        .all()
    )
    scheduled_span = (
        f"{min(row.starts_at for row in assignment_rows).isoformat()} "
        f"to {max(row.ends_at for row in assignment_rows).isoformat()}"
        if assignment_rows
        else "no assignments"
    )
    print(
        f"HORIZON_REGRESSION horizon={horizon} days={day_count} "
        f"windows_per_day=16 total_windows={len(problem.candidate_windows)} "
        f"occupancies_per_day=55 total_occupancies={len(problem.occupancies)} "
        f"candidate_pairs={total_pairs} scheduled_assignment_span={scheduled_span}"
    )
    if horizon != "DAY":
        assert run.input_snapshot["provenance"]["timetable_repetition"] == (
            "SIMULATED/DERIVED"
        )


def test_large_horizon_decomposes_by_time(
    scheduling_client, scheduling_session, monkeypatch
):
    scenario = (
        scheduling_session.query(SimulationScenario)
        .filter(SimulationScenario.is_active.is_(True))
        .first()
    )
    corridor = scheduling_session.query(Corridor).first()
    task = scheduling_session.query(MaintenanceTask).first()
    data = _request_data(scheduling_session, "WEEK", [str(task.id)])
    start = scenario.simulation_start_at.replace(
        hour=0, minute=0, second=0, microsecond=0
    )
    problem = load_scheduling_problem(
        scheduling_session,
        str(corridor.id),
        start,
        start + timedelta(days=7),
        scenario_name=scenario.name,
        repeat_daily_schedule=True,
        task_ids=(str(task.id),),
    )
    service = SchedulingService(scheduling_session)
    daily_pairs = service._largest_daily_pair_count(problem)
    assert daily_pairs > 0
    monkeypatch.setattr(settings, "max_candidate_pairs", daily_pairs)
    monkeypatch.setattr(
        SchedulingService,
        "_candidate_pairs",
        staticmethod(lambda _problem: daily_pairs + 1),
    )
    monkeypatch.setattr(
        SchedulingService,
        "_largest_daily_pair_count",
        lambda _self, _problem: daily_pairs,
    )

    response = scheduling_client.post(
        "/api/v1/scheduling/runs",
        json=data,
        headers=_headers(_token(scheduling_session, "PLANNER")),
    )
    assert response.status_code == 201, response.text
    body = response.json()
    assert body["status"] in {"OPTIMAL", "FEASIBLE"}
    assert body["validation"]["hard_constraint_violations"] == 0
    run = scheduling_session.get(ScheduleRun, uuid.UUID(body["schedule_run_id"]))
    assert run.configuration["solver_mode"] == "TIME_DECOMPOSED"


def test_failed_solver_transaction_leaves_no_partial_run(scheduling_session):
    class FailingScheduler:
        def solve(self, *_args, **_kwargs):
            raise RuntimeError("intentional scheduler failure")

    scenario = (
        scheduling_session.query(SimulationScenario)
        .filter(SimulationScenario.is_active.is_(True))
        .first()
    )
    corridor = scheduling_session.query(Corridor).first()
    request = ScheduleRunRequest.model_validate(_request_data(scheduling_session))
    before = scheduling_session.query(ScheduleRun).count()
    planner = scheduling_session.query(User).filter(User.role == "PLANNER").first()
    with pytest.raises(RuntimeError, match="intentional scheduler failure"):
        SchedulingService(scheduling_session, FailingScheduler()).create_run(
            request, planner.id
        )
    scheduling_session.expire_all()
    assert scheduling_session.query(ScheduleRun).count() == before
    assert scheduling_session.query(Corridor).filter(Corridor.id == corridor.id).one()
    assert scenario is not None


def test_non_feasible_statuses_are_persisted_and_never_saved_as_draft(
    scheduling_client, scheduling_session
):
    class FixedStatusScheduler:
        def __init__(self, status):
            self.status = status

        def solve(self, problem, **_kwargs):
            return SchedulerResult(
                solver_status=self.status,
                assignments=(),
                unassigned_task_ids=tuple(task.task_id for task in problem.tasks),
                solve_time_ms=1,
                objective_value=None,
                validation=ValidationResult(False),
            )

    planner = scheduling_session.query(User).filter(User.role == "PLANNER").first()
    request = ScheduleRunRequest.model_validate(_request_data(scheduling_session))
    for raw_status, expected_status in (
        ("INFEASIBLE", "INFEASIBLE"),
        ("UNKNOWN", "UNKNOWN"),
        ("MODEL_INVALID", "FAILED"),
    ):
        response = SchedulingService(
            scheduling_session,
            FixedStatusScheduler(raw_status),
        ).create_run(request, planner.id)
        run_id = response["schedule_run_id"]
        run = scheduling_session.get(ScheduleRun, run_id)
        assert run.status == expected_status
        assert run.input_snapshot["solver_status_raw"] == raw_status
        timeline_response = scheduling_client.get(
            f"/api/v1/scheduling/runs/{run_id}/timeline",
            headers=_headers(_token(scheduling_session, "REVIEWER")),
        )
        assert timeline_response.status_code == 200, timeline_response.text
        assert timeline_response.json()["schedule_run_id"] == str(run_id)
        assert timeline_response.json()["data_status"] == "SIMULATED"
        with pytest.raises(SchedulingServiceError) as error:
            SchedulingService(scheduling_session).save_draft(run_id, planner.id)
        assert error.value.status_code == 409


def test_same_seed_and_input_reproduce_assignments(
    scheduling_client, scheduling_session
):
    task = (
        scheduling_session.query(MaintenanceTask)
        .filter(MaintenanceTask.title == "Routine Track Tamping")
        .first()
    )
    data = _request_data(scheduling_session, "DAY", [str(task.id)])
    data["time_limit_seconds"] = 8
    planner = _headers(_token(scheduling_session, "PLANNER"))
    assignment_sets = []
    for _ in range(2):
        response = scheduling_client.post(
            "/api/v1/scheduling/runs",
            json=data,
            headers=planner,
        )
        assert response.status_code == 201, response.text
        run_id = uuid.UUID(response.json()["schedule_run_id"])
        rows = (
            scheduling_session.query(ScheduleAssignment)
            .filter(ScheduleAssignment.schedule_run_id == run_id)
            .order_by(ScheduleAssignment.task_id)
            .all()
        )
        assignment_sets.append(
            [
                (
                    str(row.task_id),
                    row.starts_at,
                    row.ends_at,
                    tuple(row.assigned_resource_ids or ()),
                )
                for row in rows
            ]
        )
    assert assignment_sets[0]
    assert assignment_sets[0] == assignment_sets[1]


def test_day_guard_and_requested_time_limit_cap(
    scheduling_client,
    scheduling_session,
    monkeypatch,
):
    planner = _headers(_token(scheduling_session, "PLANNER"))
    oversized = _request_data(scheduling_session)
    monkeypatch.setattr(settings, "max_candidate_pairs", 1)
    rejected = scheduling_client.post(
        "/api/v1/scheduling/runs",
        json=oversized,
        headers=planner,
    )
    assert rejected.status_code == 400
    assert rejected.json()["error"]["code"] == "HORIZON_TOO_LARGE"

    monkeypatch.setattr(settings, "max_candidate_pairs", 5000)
    task = (
        scheduling_session.query(MaintenanceTask)
        .filter(MaintenanceTask.title == "Routine Track Tamping")
        .first()
    )
    capped = _request_data(scheduling_session, "DAY", [str(task.id)])
    capped["time_limit_seconds"] = 120
    response = scheduling_client.post(
        "/api/v1/scheduling/runs",
        json=capped,
        headers=planner,
    )
    assert response.status_code == 201, response.text
    run = scheduling_session.get(
        ScheduleRun,
        uuid.UUID(response.json()["schedule_run_id"]),
    )
    assert run.configuration["effective_time_limit_seconds"] == (
        settings.scheduler_max_time_limit_seconds
    )
    assert (
        run.configuration["solver_budget_seconds"]
        < (run.configuration["effective_time_limit_seconds"])
    )

    defaulted = _request_data(scheduling_session, "DAY", [str(task.id)])
    defaulted.pop("time_limit_seconds")
    default_response = scheduling_client.post(
        "/api/v1/scheduling/runs",
        json=defaulted,
        headers=planner,
    )
    assert default_response.status_code == 201, default_response.text
    default_run = scheduling_session.get(
        ScheduleRun,
        uuid.UUID(default_response.json()["schedule_run_id"]),
    )
    assert default_run.configuration["effective_time_limit_seconds"] == (
        settings.scheduler_time_limit_seconds
    )
    assert settings.scheduler_time_limit_seconds == 8
    assert settings.scheduler_max_time_limit_seconds == 30


def test_naive_baseline_is_deterministic_and_labeled(
    scheduling_client, scheduling_session
):
    data = _request_data(scheduling_session)
    data["time_limit_seconds"] = 4
    assert (
        scheduling_client.post(
            "/api/v1/scheduling/runs/baseline", json=data
        ).status_code
        == 401
    )
    assert (
        scheduling_client.post(
            "/api/v1/scheduling/runs/baseline",
            json=data,
            headers=_headers(_token(scheduling_session, "REVIEWER")),
        ).status_code
        == 403
    )
    planner = _headers(_token(scheduling_session, "PLANNER"))
    responses = [
        scheduling_client.post(
            "/api/v1/scheduling/runs/baseline",
            json=data,
            headers=planner,
        )
        for _ in range(2)
    ]
    assert all(item.status_code == 201 for item in responses)
    runs = [
        scheduling_session.get(ScheduleRun, uuid.UUID(item.json()["schedule_run_id"]))
        for item in responses
    ]
    assert all(item.name == "naive baseline" for item in runs)
    assert all(item.solver_name == "MANUAL_BASELINE_GREEDY" for item in runs)
    assert all(item.data_source_type == "DERIVED" for item in runs)
    assert all(item.validation_status == "VALID" for item in runs)
    assert all(item.solve_time_ms == 0 for item in runs)
    assert all(item.configuration["algorithm_time_ms"] >= 0 for item in runs)
    scenario = scheduling_session.get(
        SimulationScenario, uuid.UUID(data["scenario_id"])
    )
    baseline_problem = load_scheduling_problem(
        scheduling_session,
        data["corridor_id"],
        datetime.fromisoformat(data["planning_start_at"]),
        datetime.fromisoformat(data["planning_end_at"]),
        scenario_name=scenario.name,
    )
    stored_assignments = tuple(
        Assignment(
            task_id=item["task_id"],
            section_id=item["section_id"],
            window_id=item["window_id"],
            starts_at=datetime.fromisoformat(item["starts_at"]),
            ends_at=datetime.fromisoformat(item["ends_at"]),
            resource_ids=tuple(item["resource_ids"]),
        )
        for item in runs[0].input_snapshot["solver_result"]["assignments"]
    )
    assert ScheduleValidator().validate(baseline_problem, stored_assignments).is_valid
    assert [
        (
            row.task_id,
            row.starts_at,
            row.ends_at,
            tuple(row.assigned_resource_ids or ()),
        )
        for row in sorted(runs[0].assignments, key=lambda item: str(item.task_id))
    ] == [
        (
            row.task_id,
            row.starts_at,
            row.ends_at,
            tuple(row.assigned_resource_ids or ()),
        )
        for row in sorted(runs[1].assignments, key=lambda item: str(item.task_id))
    ]
    assert runs[0].total_time_ms is not None
    assert runs[0].configuration["timings_ms"]["total_time_ms"] == runs[0].total_time_ms
    for baseline_run in runs:
        assert (
            scheduling_session.query(AuditLog)
            .filter(
                AuditLog.entity_id == baseline_run.id,
                AuditLog.action == "SCHEDULE_BASELINE_CREATED",
            )
            .count()
            == 1
        )
    metrics = scheduling_client.get(
        f"/api/v1/scheduling/runs/{runs[0].id}/metrics",
        headers=_headers(_token(scheduling_session, "REVIEWER")),
    )
    assert metrics.status_code == 200
    assert metrics.json()["metrics"]["data_status"] == "SIMULATED"
    assert (
        scheduling_client.get(
            f"/api/v1/scheduling/runs/{runs[0].id}/metrics"
        ).status_code
        == 401
    )
    assert (
        scheduling_client.get(
            f"/api/v1/scheduling/runs/{runs[0].id}/compare/{runs[1].id}"
        ).status_code
        == 401
    )
    reviewer_comparison = scheduling_client.get(
        f"/api/v1/scheduling/runs/{runs[0].id}/compare/{runs[1].id}",
        headers=_headers(_token(scheduling_session, "REVIEWER")),
    )
    assert reviewer_comparison.status_code == 200
    coordinator_headers = _headers(
        _token(scheduling_session, "DEPARTMENT_COORDINATOR")
    )
    assert (
        scheduling_client.get(
            f"/api/v1/scheduling/runs/{runs[0].id}/metrics",
            headers=coordinator_headers,
        ).status_code
        == 200
    )
    assert (
        scheduling_client.get(
            f"/api/v1/scheduling/runs/{runs[0].id}/compare/{runs[1].id}",
            headers=coordinator_headers,
        ).status_code
        == 200
    )
    missing_run = uuid.uuid4()
    assert (
        scheduling_client.get(
            f"/api/v1/scheduling/runs/{missing_run}/metrics",
            headers=coordinator_headers,
        ).status_code
        == 404
    )
    assert (
        scheduling_client.get(
            f"/api/v1/scheduling/runs/{runs[0].id}/compare/{missing_run}",
            headers=coordinator_headers,
        ).status_code
        == 404
    )


def test_what_if_changes_copy_snapshot_and_leave_approved_baseline_immutable(
    scheduling_client, scheduling_session
):
    task = (
        scheduling_session.query(MaintenanceTask)
        .filter(MaintenanceTask.title == "Routine Track Tamping")
        .first()
    )
    data = _request_data(scheduling_session, task_ids=[str(task.id)])
    data["time_limit_seconds"] = 4
    planner_headers = _headers(_token(scheduling_session, "PLANNER"))
    created = scheduling_client.post(
        "/api/v1/scheduling/runs",
        json=data,
        headers=planner_headers,
    )
    assert created.status_code == 201, created.text
    baseline_id = uuid.UUID(created.json()["schedule_run_id"])
    baseline = scheduling_session.get(ScheduleRun, baseline_id)
    baseline.review_status = "APPROVED"
    scheduling_session.commit()
    scheduling_session.refresh(baseline)
    assignment = (
        scheduling_session.query(ScheduleAssignment)
        .filter(ScheduleAssignment.schedule_run_id == baseline_id)
        .first()
    )
    assert assignment is not None
    section_id = str(
        scheduling_session.get(MaintenanceBlock, assignment.block_id).section_id
    )
    task_input = next(
        item
        for item in baseline.input_snapshot["problem"]["tasks"]
        if item["task_id"] == str(assignment.task_id)
    )
    raw_train_runs = baseline.input_snapshot["problem"]["raw_train_runs"]
    assignment_occupancies = [
        item
        for item in baseline.input_snapshot["problem"]["occupancies"]
        if item["section_id"] == section_id
    ]

    def occupancy_gap(item):
        occupancy_start = datetime.fromisoformat(item["starts_at"])
        occupancy_end = datetime.fromisoformat(item["ends_at"])
        if occupancy_end <= assignment.starts_at:
            return assignment.starts_at - occupancy_end
        if assignment.ends_at <= occupancy_start:
            return occupancy_start - assignment.ends_at
        return timedelta(0)

    if assignment_occupancies:
        train_id = min(assignment_occupancies, key=occupancy_gap)["train_run_id"]
    else:
        train_id = raw_train_runs[0]["train_run_id"]
    resource_id = (assignment.assigned_resource_ids or [None])[0]
    assert resource_id is not None
    base_priority = float(task_input["priority_score"])
    next_priority = base_priority - 1 if base_priority > 0 else 1
    plan_start = baseline.planning_start_at.isoformat()
    plan_end = baseline.planning_end_at.isoformat()
    baseline_state = _stored_run_state(scheduling_session, baseline_id)
    changes = [
        {
            "kind": "TRAIN_DELAY_ADJUSTMENT",
            "train_run_id": train_id,
            "delta_minutes": 45,
        },
        {
            "kind": "TASK_DURATION_CHANGE",
            "task_id": str(assignment.task_id),
            "duration_minutes": 1440,
        },
        {
            "kind": "RESOURCE_UNAVAILABLE",
            "resource_id": resource_id,
            "from": plan_start,
            "to": plan_end,
        },
        {
            "kind": "WINDOW_CLOSED",
            "section_id": section_id,
            "from": plan_start,
            "to": plan_end,
        },
        {
            "kind": "TASK_PRIORITY_CHANGE",
            "task_id": str(assignment.task_id),
            "priority_score": next_priority,
        },
    ]
    for index, change in enumerate(changes):
        body = {"changes": [change]}
        if index == len(changes) - 1:
            body["change_penalty"] = 0
        response = scheduling_client.post(
            f"/api/v1/scheduling/runs/{baseline_id}/what-if",
            json=body,
            headers=planner_headers,
        )
        assert response.status_code == 201, response.text
        child_id = uuid.UUID(response.json()["schedule_run_id"])
        child = scheduling_session.get(ScheduleRun, child_id)
        assert child.parent_run_id == baseline_id
        assert child.configuration["scenario_changes"][0]["kind"] == change["kind"]
        assert child.configuration["seed"] == baseline.configuration["seed"]
        assert (
            child.configuration["objective_weights"]
            == baseline.configuration["objective_weights"]
        )
        assert (
            child.configuration["effective_time_limit_seconds"]
            == (baseline.configuration["effective_time_limit_seconds"])
        )
        assert child.configuration["change_penalty"] == (
            0 if index == len(changes) - 1 else 10_000
        )
        assert response.json()["stability_notice"]
        assert (
            scheduling_session.query(AuditLog)
            .filter(
                AuditLog.entity_id == child_id,
                AuditLog.action == "SCHEDULE_WHAT_IF_CREATED",
            )
            .count()
            == 1
        )
        child_problem = child.input_snapshot["problem"]
        child_timeline_response = scheduling_client.get(
            f"/api/v1/scheduling/runs/{child.id}/timeline",
            headers=_headers(_token(scheduling_session, "REVIEWER")),
        )
        assert child_timeline_response.status_code == 200
        assert [
            item["window_id"]
            for item in child_timeline_response.json()["candidate_windows"]
        ] == [
            item["window_id"]
            for item in child.input_snapshot["timeline"]["candidate_windows"]
        ]
        if change["kind"] == "TRAIN_DELAY_ADJUSTMENT":
            assert (
                child_problem["raw_train_runs"]
                != baseline.input_snapshot["problem"]["raw_train_runs"]
            )
            assert (
                child_problem["occupancies"]
                != baseline.input_snapshot["problem"]["occupancies"]
            )
            assert (
                child_problem["candidate_windows"]
                != baseline.input_snapshot["problem"]["candidate_windows"]
            )
        elif change["kind"] == "TASK_DURATION_CHANGE":
            updated_task = next(
                item
                for item in child_problem["tasks"]
                if item["task_id"] == str(assignment.task_id)
            )
            assert updated_task["duration_minutes"] == change["duration_minutes"]
        elif change["kind"] == "RESOURCE_UNAVAILABLE":
            assert (
                child_problem["resource_availability"]
                != (baseline.input_snapshot["problem"]["resource_availability"])
            )
        elif change["kind"] == "WINDOW_CLOSED":
            assert (
                child_problem["candidate_windows"]
                != (baseline.input_snapshot["problem"]["candidate_windows"])
            )
        else:
            updated_task = next(
                item
                for item in child_problem["tasks"]
                if item["task_id"] == str(assignment.task_id)
            )
            assert updated_task["priority_score"] == next_priority
        comparison = scheduling_client.get(
            f"/api/v1/scheduling/runs/{baseline_id}/compare/{child_id}",
            headers=_headers(_token(scheduling_session, "REVIEWER")),
        )
        assert comparison.status_code == 200
        diff = comparison.json()
        baseline_windows = baseline.input_snapshot["problem"]["candidate_windows"]
        candidate_windows = child_problem["candidate_windows"]
        print(
            f"WHAT_IF_CHANGE_DIFF {change['kind']} "
            f"change_penalty={child.configuration['change_penalty']} "
            f"defaulted={child.configuration['change_penalty_defaulted']} "
            f"candidate_windows_changed={candidate_windows != baseline_windows} "
            f"window_counts={len(baseline_windows)}->{len(candidate_windows)} "
            f"{json.dumps({key: diff[key] for key in ('newly_scheduled_task_ids', 'newly_unassigned_task_ids', 'moved_tasks', 'resource_changes', 'objective_delta')}, sort_keys=True)}"
        )
        print(
            "WHAT_IF_OBJECTIVE_COMPOSITION "
            f"baseline_objective={baseline.objective_value} "
            f"what_if_objective={child.objective_value} "
            f"objective_delta={diff['objective_delta']} "
            f"weights={json.dumps(child.configuration['objective_weights'], sort_keys=True)} "
            f"change_penalty={child.configuration['change_penalty']}"
        )
        assert diff["baseline_status"] in {"OPTIMAL", "FEASIBLE"}
        assert diff["different_seed"] is False
        assert diff["different_horizon"] is False
        if change["kind"] == "TASK_PRIORITY_CHANGE":
            assert diff["objective_delta"] <= 0
            assert diff["objective_delta"] == -10_000
        if change["kind"] == "TRAIN_DELAY_ADJUSTMENT":
            assert diff["objective_delta"] == 0
        if change["kind"] in {"TASK_DURATION_CHANGE", "WINDOW_CLOSED"}:
            assert str(assignment.task_id) in diff["newly_unassigned_task_ids"]
        elif change["kind"] == "RESOURCE_UNAVAILABLE":
            assert str(assignment.task_id) in diff["newly_unassigned_task_ids"] or any(
                item["task_id"] == str(assignment.task_id)
                for item in diff["resource_changes"]
            )
        scheduling_session.expire_all()
        assert _stored_run_state(scheduling_session, baseline_id) == baseline_state

    no_effect = scheduling_client.post(
        f"/api/v1/scheduling/runs/{baseline_id}/what-if",
        json={
            "changes": [
                {
                    "kind": "TRAIN_DELAY_ADJUSTMENT",
                    "train_run_id": train_id,
                    "delta_minutes": 0,
                }
            ]
        },
        headers=planner_headers,
    )
    assert no_effect.status_code == 201, no_effect.text
    no_effect_id = uuid.UUID(no_effect.json()["schedule_run_id"])
    comparison = scheduling_client.get(
        f"/api/v1/scheduling/runs/{baseline_id}/compare/{no_effect_id}",
        headers=_headers(_token(scheduling_session, "REVIEWER")),
    )
    assert comparison.status_code == 200
    assert comparison.json()["newly_scheduled_task_ids"] == []
    assert comparison.json()["newly_unassigned_task_ids"] == []
    assert comparison.json()["moved_tasks"] == []
    assert comparison.json()["resource_changes"] == []
    scheduling_session.expire_all()
    assert _stored_run_state(scheduling_session, baseline_id) == baseline_state


def test_far_five_minute_delay_preserves_baseline_assignments(
    scheduling_client, scheduling_session
):
    task = (
        scheduling_session.query(MaintenanceTask)
        .filter(MaintenanceTask.title == "Routine Track Tamping")
        .first()
    )
    data = _request_data(scheduling_session, task_ids=[str(task.id)])
    data["time_limit_seconds"] = 4
    planner = _headers(_token(scheduling_session, "PLANNER"))
    created = scheduling_client.post(
        "/api/v1/scheduling/runs",
        json=data,
        headers=planner,
    )
    assert created.status_code == 201, created.text
    baseline_id = uuid.UUID(created.json()["schedule_run_id"])
    baseline = scheduling_session.get(ScheduleRun, baseline_id)
    problem = baseline.input_snapshot["problem"]
    assignments = baseline.input_snapshot["solver_result"]["assignments"]
    raw_train_runs = problem["raw_train_runs"]

    def interval_gap(left_start, left_end, right_start, right_end):
        if left_end <= right_start:
            return right_start - left_end
        if right_end <= left_start:
            return left_start - right_end
        return timedelta(0)

    train_distances = []
    for train in raw_train_runs:
        train_id = train["train_run_id"]
        occupancies = [
            item
            for item in problem["occupancies"]
            if item["train_run_id"] == train_id
            or item["train_run_id"].startswith(f"{train_id}:")
        ]
        distances = [
            interval_gap(
                datetime.fromisoformat(item["starts_at"]),
                datetime.fromisoformat(item["ends_at"]),
                datetime.fromisoformat(assignment["starts_at"]),
                datetime.fromisoformat(assignment["ends_at"]),
            )
            for item in occupancies
            for assignment in assignments
            if item["section_id"] == assignment["section_id"]
        ]
        train_distances.append((min(distances, default=timedelta(days=365)), train_id))
    far_distance, far_train_id = max(train_distances)
    assert far_distance > timedelta(minutes=5)

    baseline_state = _stored_run_state(scheduling_session, baseline_id)
    response = scheduling_client.post(
        f"/api/v1/scheduling/runs/{baseline_id}/what-if",
        json={
            "changes": [
                {
                    "kind": "TRAIN_DELAY_ADJUSTMENT",
                    "train_run_id": far_train_id,
                    "delta_minutes": 5,
                }
            ]
        },
        headers=planner,
    )
    assert response.status_code == 201, response.text
    child_id = uuid.UUID(response.json()["schedule_run_id"])
    child = scheduling_session.get(ScheduleRun, child_id)
    diff_response = scheduling_client.get(
        f"/api/v1/scheduling/runs/{baseline_id}/compare/{child_id}",
        headers=_headers(_token(scheduling_session, "REVIEWER")),
    )
    assert diff_response.status_code == 200
    diff = diff_response.json()
    print(
        f"WHAT_IF_FAR_TRAIN_DELAY_DIFF distance_minutes="
        f"{far_distance.total_seconds() / 60:g} "
        f"{json.dumps({key: diff[key] for key in ('newly_scheduled_task_ids', 'newly_unassigned_task_ids', 'moved_tasks', 'resource_changes')}, sort_keys=True)}"
    )
    assert diff["newly_scheduled_task_ids"] == []
    assert diff["newly_unassigned_task_ids"] == []
    assert diff["moved_tasks"] == []
    assert diff["resource_changes"] == []
    assert child.configuration["change_penalty"] == 10_000
    assert child.configuration["change_penalty_defaulted"] is True
    assert child.configuration["seed"] == baseline.configuration["seed"]
    assert (
        child.configuration["effective_time_limit_seconds"]
        == baseline.configuration["effective_time_limit_seconds"]
    )
    assert (
        child.configuration["objective_weights"]
        == baseline.configuration["objective_weights"]
    )
    scheduling_session.expire_all()
    assert _stored_run_state(scheduling_session, baseline_id) == baseline_state


def test_train_delay_demo_changes_the_plan(
    scheduling_client, scheduling_session, monkeypatch
):
    observed_solution_hints = []
    original_solve = OrtoolsScheduler.solve

    def capture_solution_hints(self, problem, *args, **kwargs):
        observed_solution_hints.append(kwargs.get("solution_hints"))
        return original_solve(self, problem, *args, **kwargs)

    monkeypatch.setattr(OrtoolsScheduler, "solve", capture_solution_hints)
    data = _request_data(scheduling_session)
    data["time_limit_seconds"] = 30
    planner = _headers(_token(scheduling_session, "PLANNER"))
    created = scheduling_client.post(
        "/api/v1/scheduling/runs",
        json=data,
        headers=planner,
    )
    assert created.status_code == 201, created.text
    baseline_id = uuid.UUID(created.json()["schedule_run_id"])
    baseline = scheduling_session.get(ScheduleRun, baseline_id)
    problem = baseline.input_snapshot["problem"]
    baseline_assignment_ids = {
        item["task_id"]
        for item in baseline.input_snapshot["solver_result"]["assignments"]
    }
    train_by_id = {
        item["train_run_id"]: item for item in problem["raw_train_runs"]
    }
    train_ids = sorted(
        train_by_id,
        key=lambda train_id: train_by_id[train_id]["train_number"],
    )
    task_codes = {
        item["task_id"]: item["task_code"] for item in problem["tasks"]
    }
    section_codes = {
        str(section.id): section.section_code
        for section in scheduling_session.query(RailwaySection).all()
    }

    def section_window_signature(windows, section_id):
        return sorted(
            (
                item["window_id"],
                item["starts_at"],
                item["ends_at"],
            )
            for item in windows
            if item["section_id"] == section_id
        )

    demo_results = None
    for delta_minutes in (45, 90, 180, 360, 720):
        for train_id in train_ids:
            train = train_by_id[train_id]
            train_section_ids = {
                edge["section_id"] for edge in train["route_edges"]
            }
            body = {
                "changes": [
                    {
                        "kind": "TRAIN_DELAY_ADJUSTMENT",
                        "train_run_id": train_id,
                        "delta_minutes": delta_minutes,
                    }
                ]
            }
            response = scheduling_client.post(
                f"/api/v1/scheduling/runs/{baseline_id}/what-if",
                json=body,
                headers=planner,
            )
            assert response.status_code == 201, response.text
            child_id = uuid.UUID(response.json()["schedule_run_id"])
            comparison = scheduling_client.get(
                f"/api/v1/scheduling/runs/{baseline_id}/compare/{child_id}",
                headers=_headers(_token(scheduling_session, "REVIEWER")),
            )
            assert comparison.status_code == 200
            default_child = scheduling_session.get(ScheduleRun, child_id)
            default_diff = comparison.json()
            changed_train_sections = {
                section_id
                for section_id in train_section_ids
                if section_window_signature(
                    problem["candidate_windows"], section_id
                )
                != section_window_signature(
                    default_child.input_snapshot["problem"]["candidate_windows"],
                    section_id,
                )
            }
            moved_on_changed_sections = sum(
                item["old_section_id"] in changed_train_sections
                for item in default_diff["moved_tasks"]
            )
            if changed_train_sections and moved_on_changed_sections:
                results_by_penalty = {
                    "default": (default_child, default_diff),
                }
                zero_body = {
                    **body,
                    "change_penalty": 0,
                }
                zero_response = scheduling_client.post(
                    f"/api/v1/scheduling/runs/{baseline_id}/what-if",
                    json=zero_body,
                    headers=planner,
                )
                assert zero_response.status_code == 201, zero_response.text
                zero_id = uuid.UUID(zero_response.json()["schedule_run_id"])
                zero_comparison = scheduling_client.get(
                    f"/api/v1/scheduling/runs/{baseline_id}/compare/{zero_id}",
                    headers=_headers(_token(scheduling_session, "REVIEWER")),
                )
                assert zero_comparison.status_code == 200
                results_by_penalty["zero"] = (
                    scheduling_session.get(ScheduleRun, zero_id),
                    zero_comparison.json(),
                )
                demo_results = (
                    train["train_number"],
                    delta_minutes,
                    changed_train_sections,
                    results_by_penalty,
                )
                break
        if demo_results is not None:
            break

    assert demo_results is not None
    (
        demo_train_number,
        demo_delta_minutes,
        changed_train_sections,
        results_by_penalty,
    ) = demo_results
    assert observed_solution_hints[0] is None
    for hints in observed_solution_hints[1:]:
        assert hints is not None
        assert {item.task_id for item in hints} == baseline_assignment_ids

    for penalty_name, expected_penalty in (("default", 10_000), ("zero", 0)):
        child, diff = results_by_penalty[penalty_name]
        moved_on_changed_sections = sum(
            item["old_section_id"] in changed_train_sections
            for item in diff["moved_tasks"]
        )
        moved_elsewhere = len(diff["moved_tasks"]) - moved_on_changed_sections
        print(
            "DELAY-DEMO-TRAIN-DELAY "
            f"penalty={penalty_name}({expected_penalty}) "
            f"baseline_status={baseline.status} train_number={demo_train_number} "
            f"delta_minutes={demo_delta_minutes} moved={len(diff['moved_tasks'])} "
            f"changed_train_sections={','.join(sorted(section_codes[item] for item in changed_train_sections))} "
            f"moved_on_changed_sections={moved_on_changed_sections} "
            f"moved_elsewhere={moved_elsewhere} "
            f"newly_scheduled={len(diff['newly_scheduled_task_ids'])} "
            f"newly_unassigned={len(diff['newly_unassigned_task_ids'])}"
        )
        stable_diff = {
            "newly_scheduled_task_codes": sorted(
                task_codes[item] for item in diff["newly_scheduled_task_ids"]
            ),
            "newly_unassigned_task_codes": sorted(
                task_codes[item] for item in diff["newly_unassigned_task_ids"]
            ),
            "moved_tasks": sorted(
                [
                    {
                        "task_code": task_codes[item["task_id"]],
                        "old_section": section_codes[item["old_section_id"]],
                        "old_start": item["old_start"],
                        "new_section": section_codes[item["new_section_id"]],
                        "new_start": item["new_start"],
                    }
                    for item in diff["moved_tasks"]
                ],
                key=lambda item: item["task_code"],
            ),
            "resource_change_count": len(diff["resource_changes"]),
        }
        print(
            "DELAY-DEMO-DIFF "
            f"penalty={penalty_name} "
            f"{json.dumps(stable_diff, sort_keys=True)}"
        )
        assert child.configuration["change_penalty"] == expected_penalty
        assert child.configuration["change_penalty_defaulted"] is (
            penalty_name == "default"
        )
        assert child.configuration["scenario_changes"][0]["delta_minutes"] == (
            demo_delta_minutes
        )
        assert child.configuration["seed"] == baseline.configuration["seed"]
        assert (
            child.configuration["effective_time_limit_seconds"]
            == baseline.configuration["effective_time_limit_seconds"]
        )
        assert (
            child.configuration["objective_weights"]
            == baseline.configuration["objective_weights"]
        )
        if penalty_name == "default":
            assert changed_train_sections
            assert moved_on_changed_sections >= 1


def _stored_run_state(session, run_id):
    from copy import deepcopy

    session.expire_all()
    run = session.get(ScheduleRun, run_id)
    assignments = (
        session.query(ScheduleAssignment)
        .filter(ScheduleAssignment.schedule_run_id == run_id)
        .order_by(ScheduleAssignment.task_id)
        .all()
    )
    blocks = (
        session.query(MaintenanceBlock)
        .filter(MaintenanceBlock.source_schedule_run_id == run_id)
        .order_by(MaintenanceBlock.id)
        .all()
    )
    conflicts = (
        session.query(SchedulingConflict)
        .filter(SchedulingConflict.schedule_run_id == run_id)
        .order_by(SchedulingConflict.id)
        .all()
    )
    return {
        "status": run.status,
        "validation_status": run.validation_status,
        "review_status": run.review_status,
        "snapshot": deepcopy(run.input_snapshot),
        "configuration": deepcopy(run.configuration),
        "assignments": [
            (row.id, row.task_id, row.block_id, row.starts_at, row.ends_at)
            for row in assignments
        ],
        "blocks": [(row.id, row.starts_at, row.ends_at) for row in blocks],
        "conflicts": [
            (row.id, row.conflict_type, row.reason_code, row.description)
            for row in conflicts
        ],
    }


def test_what_if_validation_rbac_and_empty_changes(
    scheduling_client, scheduling_session
):
    planner = _headers(_token(scheduling_session, "PLANNER"))
    reviewer = _headers(_token(scheduling_session, "REVIEWER"))
    coordinator = _headers(_token(scheduling_session, "DEPARTMENT_COORDINATOR"))
    run_id = uuid.uuid4()
    body = {
        "changes": [
            {
                "kind": "TASK_DURATION_CHANGE",
                "task_id": str(uuid.uuid4()),
                "duration_minutes": 30,
            }
        ]
    }
    assert (
        scheduling_client.post(
            f"/api/v1/scheduling/runs/{run_id}/what-if", json=body
        ).status_code
        == 401
    )
    assert (
        scheduling_client.post(
            f"/api/v1/scheduling/runs/{run_id}/what-if",
            json=body,
            headers=reviewer,
        ).status_code
        == 403
    )
    assert (
        scheduling_client.post(
            f"/api/v1/scheduling/runs/{run_id}/what-if",
            json=body,
            headers=coordinator,
        ).status_code
        == 403
    )
    assert (
        scheduling_client.post(
            f"/api/v1/scheduling/runs/{run_id}/what-if",
            json=body,
            headers=planner,
        ).status_code
        == 404
    )
    assert (
        scheduling_client.post(
            f"/api/v1/scheduling/runs/{run_id}/what-if",
            json={"changes": []},
            headers=planner,
        ).status_code
        == 422
    )
    invalid_penalty = {
        **body,
        "change_penalty": 1_000_001,
    }
    assert (
        scheduling_client.post(
            f"/api/v1/scheduling/runs/{run_id}/what-if",
            json=invalid_penalty,
            headers=planner,
        ).status_code
        == 422
    )
    assert (
        scheduling_client.post(
            f"/api/v1/scheduling/runs/{run_id}/what-if",
            json={**body, "change_penalty": 0.5},
            headers=planner,
        ).status_code
        == 422
    )
    assert WhatIfRequest.model_validate(body).change_penalty is None
    assert (
        WhatIfRequest.model_validate({**body, "change_penalty": 0}).change_penalty == 0
    )
    invalid = {
        "changes": [
            {
                "kind": "TASK_DURATION_CHANGE",
                "task_id": str(uuid.uuid4()),
                "duration_minutes": 0,
            }
        ]
    }
    assert (
        scheduling_client.post(
            f"/api/v1/scheduling/runs/{run_id}/what-if",
            json=invalid,
            headers=planner,
        ).status_code
        == 422
    )
    reviewer = _headers(_token(scheduling_session, "REVIEWER"))
    assert (
        scheduling_client.get(
            f"/api/v1/scheduling/runs/{run_id}/metrics",
            headers=reviewer,
        ).status_code
        == 404
    )
    assert (
        scheduling_client.get(
            f"/api/v1/scheduling/runs/{run_id}/metrics",
        ).status_code
        == 401
    )
    assert (
        scheduling_client.get(
            f"/api/v1/scheduling/runs/{run_id}/compare/{uuid.uuid4()}",
            headers=reviewer,
        ).status_code
        == 404
    )
    assert (
        scheduling_client.get(
            f"/api/v1/scheduling/runs/{run_id}/compare/{uuid.uuid4()}",
        ).status_code
        == 401
    )


def test_compare_and_metrics_authentication_and_missing_runs(
    scheduling_client, scheduling_session
):
    task = scheduling_session.query(MaintenanceTask).first()
    data = _request_data(scheduling_session, task_ids=[str(task.id)])
    data["time_limit_seconds"] = 4
    created = scheduling_client.post(
        "/api/v1/scheduling/runs",
        json=data,
        headers=_headers(_token(scheduling_session, "PLANNER")),
    )
    assert created.status_code == 201, created.text
    run_id = created.json()["schedule_run_id"]

    metrics_url = f"/api/v1/scheduling/runs/{run_id}/metrics"
    compare_url = f"/api/v1/scheduling/runs/{run_id}/compare/{run_id}"
    assert scheduling_client.get(metrics_url).status_code == 401
    assert scheduling_client.get(compare_url).status_code == 401
    for role in ("PLANNER", "ADMIN", "REVIEWER", "DEPARTMENT_COORDINATOR"):
        headers = _headers(_token(scheduling_session, role))
        assert scheduling_client.get(metrics_url, headers=headers).status_code == 200
        assert scheduling_client.get(compare_url, headers=headers).status_code == 200

    reviewer = _headers(_token(scheduling_session, "REVIEWER"))
    missing_run = uuid.uuid4()
    assert (
        scheduling_client.get(
            f"/api/v1/scheduling/runs/{missing_run}/metrics",
            headers=reviewer,
        ).status_code
        == 404
    )
    assert (
        scheduling_client.get(
            f"/api/v1/scheduling/runs/{run_id}/compare/{missing_run}",
            headers=reviewer,
        ).status_code
        == 404
    )


def test_compare_rejects_different_corridors(scheduling_session, monkeypatch):
    service = SchedulingService(scheduling_session)
    first_id, second_id = uuid.uuid4(), uuid.uuid4()
    first = SimpleNamespace(corridor_id=uuid.uuid4())
    second = SimpleNamespace(corridor_id=uuid.uuid4())
    runs = {first_id: first, second_id: second}
    monkeypatch.setattr(service, "_require_run", lambda run_id: runs[run_id])
    with pytest.raises(SchedulingServiceError) as error:
        service.compare_runs(first_id, second_id)
    assert error.value.status_code == 409
    assert error.value.code == "CORRIDOR_MISMATCH"


def test_metrics_and_asset_availability_match_hand_computed_example():
    start = datetime(2026, 1, 1, tzinfo=UTC)
    end = start + timedelta(hours=4)
    snapshot = {
        "problem": {
            "tasks": [
                {"task_id": "task-1", "priority_score": 25, "asset_id": "asset-1"},
                {"task_id": "task-2", "priority_score": 25, "asset_id": "asset-1"},
                {"task_id": "task-3", "priority_score": 50, "asset_id": "asset-2"},
            ],
            "occupancies": [
                {
                    "section_id": "section-1",
                    "starts_at": (start + timedelta(minutes=40)).isoformat(),
                    "ends_at": (start + timedelta(minutes=50)).isoformat(),
                }
            ],
            "resources": [
                {
                    "resource_id": "resource-1",
                    "capacity": 1,
                    "is_available": True,
                }
            ],
            "resource_availability": [
                {
                    "resource_id": "resource-1",
                    "starts_at": start.isoformat(),
                    "ends_at": (start + timedelta(hours=2)).isoformat(),
                    "status": "AVAILABLE",
                }
            ],
        },
        "assets": [
            {
                "asset_id": "asset-1",
                "section_id": "section-1",
                "status": "NORMAL",
                "condition_score": 40,
            },
            {
                "asset_id": "asset-2",
                "section_id": "section-2",
                "status": "NORMAL",
                "condition_score": None,
            },
        ],
    }
    assignments = [
        {
            "task_id": "task-1",
            "section_id": "section-1",
            "block_id": "block-1",
            "starts_at": start,
            "ends_at": start + timedelta(minutes=30),
            "assigned_resource_ids": ["resource-1"],
        },
        {
            "task_id": "task-2",
            "section_id": "section-1",
            "block_id": "block-1",
            "starts_at": start + timedelta(minutes=90),
            "ends_at": start + timedelta(hours=2),
            "assigned_resource_ids": [],
        },
    ]
    conflicts = [{"conflict_type": "UNASSIGNED_TASK", "severity": "CRITICAL"}]
    blocks = [
        {
            "section_id": "section-1",
            "starts_at": start,
            "ends_at": start + timedelta(hours=2),
        }
    ]
    result = calculate_schedule_metrics(
        snapshot=snapshot,
        assignments=assignments,
        conflicts=conflicts,
        blocks=blocks,
        planning_start_at=start,
        planning_end_at=end,
        solve_time_ms=80,
    )
    assert result["scheduled_count"] == 2
    assert result["unassigned_count"] == 1
    assert result["priority_weighted_coverage"] == 0.5
    assert result["distinct_blocks"] == 1
    assert result["hard_violations"] == 0
    assert result["conflict_count"] == 1
    assert result["solve_time_ms"] == 80
    assert result["train_disruption_proxy_minutes"] == 5
    assert result["resource_utilisation"]["resource-1"]["utilisation_pct"] == 25
    assert result["block_utilisation_by_section"]["section-1"]["utilisation_pct"] == 50
    assert result["defect_exposure_hours"] == 6
    assert result["possession_hours"] == 2
    assert result["asset_availability_pct"] == 25
    assert 0 <= result["asset_availability_pct"] <= 100
    assert result["asset_health_pct"] == 50
    assert result["asset_health_null_substitutions"] == ["asset-2"]


def _optimizer_tradeoff_case(window_minutes: int):
    start = datetime(2026, 1, 1, tzinfo=UTC)
    end = start + timedelta(hours=1)
    tasks = (
        TaskInput(
            task_id="high",
            section_id="section",
            department_id="eng",
            duration_minutes=30,
            priority_score=90,
            asset_section_id="section",
        ),
        TaskInput(
            task_id="low",
            section_id="section",
            department_id="eng",
            duration_minutes=30,
            priority_score=10,
            asset_section_id="section",
        ),
    )
    problem = SchedulingProblem(
        planning_start_at=start,
        planning_end_at=end,
        tasks=tasks,
        candidate_windows=(
            CandidateWindow(
                "window",
                "section",
                start,
                start + timedelta(minutes=window_minutes),
            ),
        ),
        occupancies=(),
        resources=(),
        resource_availability=(),
    )
    assignment = Assignment(
        task_id="high",
        section_id="section",
        window_id="window",
        starts_at=start,
        ends_at=start + timedelta(minutes=30),
    )
    validation = ScheduleValidator().validate(problem, (assignment,))
    result = SchedulerResult(
        solver_status="OPTIMAL",
        assignments=(assignment,),
        unassigned_task_ids=("low",),
        solve_time_ms=1,
        objective_value=90,
        validation=validation,
    )
    return problem, assignment, validation, result


def test_optimizer_tradeoff_optimal_and_not_addable():
    problem, _, validation, result = _optimizer_tradeoff_case(30)
    explanation = ConflictExplainer().explain(validation, result, problem)
    assert explanation["unassigned_reasons"][0]["reason_code"] == "OPTIMISER_TRADEOFF"
    assert explanation["unassigned_reasons"][0]["category"] == "Objective trade-off"


def test_optimizer_tradeoff_feasible_and_addable():
    problem, assignment, validation, _ = _optimizer_tradeoff_case(60)
    result = SchedulerResult(
        solver_status="FEASIBLE",
        assignments=(assignment,),
        unassigned_task_ids=("low",),
        solve_time_ms=1,
        objective_value=90,
        validation=validation,
    )
    limited_explanation = ConflictExplainer().explain(validation, result, problem)
    assert (
        limited_explanation["unassigned_reasons"][0]["reason_code"]
        == "SOLVER_LIMIT_REACHED"
    )


def test_optimizer_tradeoff_optimal_and_addable_is_solver_error():
    problem, assignment, validation, _ = _optimizer_tradeoff_case(60)
    result = SchedulerResult(
        solver_status="OPTIMAL",
        assignments=(assignment,),
        unassigned_task_ids=("low",),
        solve_time_ms=1,
        objective_value=90,
        validation=validation,
    )
    with pytest.raises(RuntimeError, match="OPTIMAL schedule omitted task low"):
        ConflictExplainer().explain(validation, result, problem)


def test_optimizer_tradeoff_indeterminate_is_unknown():
    problem, assignment, validation, _ = _optimizer_tradeoff_case(60)
    result = SchedulerResult(
        solver_status="FEASIBLE",
        assignments=(assignment,),
        unassigned_task_ids=("low",),
        solve_time_ms=1,
        objective_value=90,
        validation=validation,
    )
    unknown_explanation = ConflictExplainer().explain(
        ValidationResult(False), result, problem
    )
    assert unknown_explanation["unassigned_reasons"][0]["reason_code"] == "UNKNOWN"


def test_five_scenario_packs_compare_baseline_and_optimizer(
    scheduling_session,
):
    scenario_names = (
        "normal_operations",
        "train_delay_disruption",
        "resource_shortage",
        "peak_traffic",
        "cross_department_shared_block",
    )
    planner_user = scheduling_session.query(User).filter(User.role == "PLANNER").first()
    comparison_rows = []
    for scenario_name in scenario_names:
        scenario = (
            scheduling_session.query(SimulationScenario)
            .filter(SimulationScenario.name == scenario_name)
            .one()
        )
        request_data = _request_data(scheduling_session)
        request_data["scenario_id"] = str(scenario.id)
        request_data["time_limit_seconds"] = 30
        request = ScheduleRunRequest.model_validate(request_data)
        baseline = SchedulingService(
            scheduling_session, GreedyBaselinePlanner()
        ).create_run(
            request,
            planner_user.id,
            run_name="naive baseline",
            solver_name="MANUAL_BASELINE_GREEDY",
            data_source_type="DERIVED",
            audit_action="SCHEDULE_BASELINE_CREATED",
        )
        optimized = SchedulingService(scheduling_session).create_run(
            request, planner_user.id
        )
        assert baseline["validation_status"] == "VALID"
        assert optimized["validation_status"] == "VALID"
        baseline_run = scheduling_session.get(
            ScheduleRun, uuid.UUID(str(baseline["schedule_run_id"]))
        )
        optimized_run = scheduling_session.get(
            ScheduleRun, uuid.UUID(str(optimized["schedule_run_id"]))
        )
        metrics_by_label = {}
        for run, label, runtime in (
            (
                baseline_run,
                "naive baseline",
                baseline_run.configuration["algorithm_time_ms"],
            ),
            (
                optimized_run,
                "optimizer",
                optimized_run.solve_time_ms,
            ),
        ):
            metrics = SchedulingService(scheduling_session).get_metrics(run.id)[
                "metrics"
            ]
            assert metrics["hard_violations"] == 0
            metrics_by_label[label] = metrics
        baseline_availability = metrics_by_label["naive baseline"][
            "asset_availability_pct"
        ]
        optimizer_availability = metrics_by_label["optimizer"][
            "asset_availability_pct"
        ]
        comparison_rows.append(
            (
                scenario_name,
                baseline_availability,
                optimizer_availability,
                optimizer_availability - baseline_availability,
            )
        )
    print(
        "SCENARIO | BASELINE_AVAILABILITY_PCT | OPTIMIZER_AVAILABILITY_PCT | "
        "OPTIMIZER_MINUS_BASELINE_PCT"
    )
    for row in comparison_rows:
        print(f"{row[0]} | {row[1]} | {row[2]} | {row[3]}")
    lower_count = sum(row[3] < 0 for row in comparison_rows)
    print(f"OPTIMIZER_AVAILABILITY_LOWER_THAN_BASELINE={lower_count}/5")
