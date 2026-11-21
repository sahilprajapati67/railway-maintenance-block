"""Milestone 4A maintenance backend tests."""

import uuid
import os
from datetime import datetime, timedelta, timezone

import pytest
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, text
from sqlalchemy.orm import sessionmaker

from app.core.auth import create_access_token
from app.core.config import settings
from app.core.database import get_db
from app.main import app
from app.models.entities import (
    Asset,
    AuditLog,
    Department,
    MaintenanceTask,
    RailwaySection,
    User,
)
from scripts.seed_demo import seed_database


@pytest.fixture(scope="module")
def maintenance_session():
    cfg = Config(os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "alembic.ini")))
    cfg.set_main_option("sqlalchemy.url", settings.test_database_url)
    cfg.set_main_option(
        "script_location",
        os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "migrations")),
    )
    command.upgrade(cfg, "head")

    engine = create_engine(settings.test_database_url)
    SessionTest = sessionmaker(autocommit=False, autoflush=False, bind=engine)
    session = SessionTest()
    session.execute(text(
        "TRUNCATE TABLE alerts, scheduling_conflicts, schedule_assignments, "
        "schedule_runs, priority_results, maintenance_blocks, maintenance_tasks, "
        "resource_availability, resources, assets, train_position_snapshots, "
        "train_runs, trains, route_stops, route_edges, routes, railway_sections, "
        "stations, corridors, approvals, audit_logs, users, departments, "
        "simulation_scenarios RESTART IDENTITY CASCADE"
    ))
    session.commit()
    seed_database(session)
    yield session
    session.close()
    engine.dispose()


@pytest.fixture(scope="module")
def maintenance_client(maintenance_session):
    def override_get_db():
        yield maintenance_session

    app.dependency_overrides[get_db] = override_get_db
    with TestClient(app) as client:
        yield client
    app.dependency_overrides.clear()


def token_for(maintenance_session, email):
    user = maintenance_session.query(User).filter(User.email == email).first()
    return create_access_token({"sub": str(user.id), "email": user.email, "role": user.role})


def headers(token):
    return {"Authorization": f"Bearer {token}"}


def task_payload(maintenance_session, department_code):
    department = maintenance_session.query(Department).filter(
        Department.code == department_code
    ).first()
    section = maintenance_session.query(RailwaySection).join(
        Department, Department.id == department.id
    ).first()
    # Use the first asset/section pair for the requested department-independent payload.
    section = maintenance_session.query(RailwaySection).filter(
        RailwaySection.corridor_id.is_not(None)
    ).first()
    asset = maintenance_session.query(Asset).filter(
        Asset.section_id == section.id
    ).first()
    now = datetime.now(timezone.utc)
    return {
        "title": f"{department_code} maintenance task",
        "description": "Validated phase 4A task",
        "department_id": str(department.id),
        "asset_id": str(asset.id),
        "section_id": str(section.id),
        "defect_category": "INSPECTION",
        "severity": "HIGH",
        "urgency": "URGENT",
        "estimated_duration_minutes": 120,
        "reported_at": now.isoformat(),
        "due_at": (now + timedelta(hours=24)).isoformat(),
        "required_skills": ["TRACK_INSPECTION"],
        "required_equipment": ["INSPECTION_KIT"],
    }


def test_create_tasks_for_eng_trd_snt(maintenance_client, maintenance_session):
    token = token_for(maintenance_session, "planner@railsync.demo")
    for code in ("ENG", "TRD", "SNT"):
        payload = task_payload(maintenance_session, code)
        response = maintenance_client.post(
            "/api/v1/maintenance/tasks",
            json=payload,
            headers=headers(token),
        )
        assert response.status_code == 201
        body = response.json()
        assert body["data_source_type"] == "MANUAL_DEMO"
        assert body["task_code"].startswith("MT-")


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("estimated_duration_minutes", 0),
        ("estimated_duration_minutes", 1441),
        ("required_skills", ["UNKNOWN_SKILL"]),
        ("required_equipment", ["UNKNOWN_EQUIPMENT"]),
    ],
)
def test_create_validation_failures(
    maintenance_client,
    maintenance_session,
    field,
    value,
):
    token = token_for(maintenance_session, "planner@railsync.demo")
    payload = task_payload(maintenance_session, "ENG")
    payload[field] = value
    response = maintenance_client.post(
        "/api/v1/maintenance/tasks",
        json=payload,
        headers=headers(token),
    )
    assert response.status_code == 400
    assert "error" in response.json()
    assert "detail" not in response.json()


def test_asset_section_due_and_window_validation(maintenance_client, maintenance_session):
    token = token_for(maintenance_session, "planner@railsync.demo")

    mismatch = task_payload(maintenance_session, "ENG")
    current_asset = maintenance_session.query(Asset).filter(
        Asset.id == uuid.UUID(mismatch["asset_id"])
    ).first()
    other_section = maintenance_session.query(RailwaySection).filter(
        RailwaySection.id != current_asset.section_id
    ).first()
    mismatch["section_id"] = str(other_section.id)
    mismatch_response = maintenance_client.post(
        "/api/v1/maintenance/tasks",
        json=mismatch,
        headers=headers(token),
    )
    assert mismatch_response.status_code in {400, 404}

    due_bad = task_payload(maintenance_session, "ENG")
    due_bad["due_at"] = due_bad["reported_at"]
    assert maintenance_client.post(
        "/api/v1/maintenance/tasks",
        json=due_bad,
        headers=headers(token),
    ).status_code == 400

    window_bad = task_payload(maintenance_session, "ENG")
    now = datetime.now(timezone.utc)
    window_bad["earliest_start_at"] = (now + timedelta(hours=2)).isoformat()
    window_bad["latest_finish_at"] = (now + timedelta(hours=1)).isoformat()
    assert maintenance_client.post(
        "/api/v1/maintenance/tasks",
        json=window_bad,
        headers=headers(token),
    ).status_code == 400


def test_department_missing_validation(maintenance_client, maintenance_session):
    token = token_for(maintenance_session, "planner@railsync.demo")
    payload = task_payload(maintenance_session, "ENG")
    payload["department_id"] = str(uuid.uuid4())
    response = maintenance_client.post(
        "/api/v1/maintenance/tasks",
        json=payload,
        headers=headers(token),
    )
    assert response.status_code == 404


def test_401_wrong_coordinator_reviewer_and_write_roles(
    maintenance_client,
    maintenance_session,
):
    payload = task_payload(maintenance_session, "ENG")
    assert maintenance_client.post("/api/v1/maintenance/tasks", json=payload).status_code == 401

    coordinator = token_for(maintenance_session, "coordinator@railsync.demo")
    response = maintenance_client.post(
        "/api/v1/maintenance/tasks",
        json=payload,
        headers=headers(coordinator),
    )
    assert response.status_code == 403

    reviewer = token_for(maintenance_session, "reviewer@railsync.demo")
    response = maintenance_client.post(
        "/api/v1/maintenance/tasks",
        json=payload,
        headers=headers(reviewer),
    )
    assert response.status_code == 403


def test_404_update_and_status(maintenance_client, maintenance_session):
    token = token_for(maintenance_session, "planner@railsync.demo")
    missing = str(uuid.uuid4())
    assert maintenance_client.get(
        f"/api/v1/maintenance/tasks/{missing}",
        headers=headers(token),
    ).status_code == 404
    assert maintenance_client.patch(
        f"/api/v1/maintenance/tasks/{missing}",
        json={"title": "Missing"},
        headers=headers(token),
    ).status_code == 404


def test_status_flow_and_invalid_transition(maintenance_client, maintenance_session):
    token = token_for(maintenance_session, "planner@railsync.demo")
    payload = task_payload(maintenance_session, "ENG")
    created = maintenance_client.post(
        "/api/v1/maintenance/tasks",
        json=payload,
        headers=headers(token),
    )
    task_id = created.json()["id"]

    for next_status in ("ASSESSED", "IN_PROGRESS", "COMPLETED"):
        response = maintenance_client.post(
            f"/api/v1/maintenance/tasks/{task_id}/status",
            json={"status": next_status},
            headers=headers(token),
        )
        assert response.status_code == 200

    reopened = maintenance_client.post(
        f"/api/v1/maintenance/tasks/{task_id}/status",
        json={"status": "OPEN"},
        headers=headers(token),
    )
    assert reopened.status_code == 409

    scheduled = maintenance_client.post(
        f"/api/v1/maintenance/tasks/{task_id}/status",
        json={"status": "SCHEDULED"},
        headers=headers(token),
    )
    assert scheduled.status_code == 409


def test_audit_create_update_status_and_history(maintenance_client, maintenance_session):
    token = token_for(maintenance_session, "planner@railsync.demo")
    payload = task_payload(maintenance_session, "ENG")
    created = maintenance_client.post(
        "/api/v1/maintenance/tasks",
        json=payload,
        headers=headers(token),
    )
    task_id = created.json()["id"]

    maintenance_client.patch(
        f"/api/v1/maintenance/tasks/{task_id}",
        json={"title": "Updated title"},
        headers=headers(token),
    )
    maintenance_client.post(
        f"/api/v1/maintenance/tasks/{task_id}/status",
        json={"status": "ASSESSED"},
        headers=headers(token),
    )

    audit = maintenance_client.get(
        f"/api/v1/audit-logs?entity_type=MaintenanceTask&entity_id={task_id}",
        headers=headers(token),
    )
    assert audit.status_code == 200
    assert audit.json()["total"] >= 3
    actions = {item["action"] for item in audit.json()["items"]}
    assert "MAINTENANCE_TASK_CREATED" in actions
    assert "MAINTENANCE_TASK_UPDATED" in actions
    assert "MAINTENANCE_TASK_STATUS_CHANGED" in actions

    history = maintenance_client.get(
        f"/api/v1/maintenance/tasks/{task_id}/history",
        headers=headers(token),
    )
    assert history.status_code == 200
    assert history.json()["total"] >= 3
    for item in history.json()["items"]:
        assert item["before_data"] is not None or item["action"] == "MAINTENANCE_TASK_CREATED"
        assert item["after_data"] is not None


def test_import_smms_idempotent(maintenance_client, maintenance_session):
    token = token_for(maintenance_session, "planner@railsync.demo")
    first = maintenance_client.post(
        "/api/v1/maintenance/import/smms",
        headers=headers(token),
    )
    assert first.status_code == 200
    counts_first = first.json()
    assert counts_first["created"] > 0 or counts_first["skipped"] > 0

    second = maintenance_client.post(
        "/api/v1/maintenance/import/smms",
        headers=headers(token),
    )
    assert second.status_code == 200
    assert second.json()["created"] == 0
    assert second.json()["skipped"] >= counts_first["created"]


def test_filter_sort_and_pagination(maintenance_client, maintenance_session):
    token = token_for(maintenance_session, "planner@railsync.demo")
    response = maintenance_client.get(
        "/api/v1/maintenance/tasks?severity=HIGH&sort=reported_at&page=1&page_size=5",
        headers=headers(token),
    )
    assert response.status_code == 200
    body = response.json()
    assert body["page"] == 1
    assert body["page_size"] == 5
    assert len(body["items"]) <= 5
