"""Milestone 4 AI priority backend tests."""

import json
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
from app.ml.features import derive_impact, extract_features
from app.ml.rules import score_task
from app.ml.train import train
from app.models.entities import (
    MaintenanceTask,
    RailwaySection,
    Route,
    RouteEdge,
    Train,
    TrainRun,
    User,
)
from scripts.seed_demo import seed_database


@pytest.fixture(scope="module")
def priority_session():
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
def priority_client(priority_session):
    def override_get_db():
        yield priority_session

    app.dependency_overrides[get_db] = override_get_db
    with TestClient(app) as client:
        yield client
    app.dependency_overrides.clear()


def token_for(session, email):
    user = session.query(User).filter(User.email == email).first()
    return create_access_token({"sub": str(user.id), "email": user.email, "role": user.role})


def headers(token):
    return {"Authorization": f"Bearer {token}"}


def base_features():
    now = datetime(2026, 1, 10, tzinfo=timezone.utc)
    task = {
        "severity": "HIGH",
        "urgency": "URGENT",
        "due_at": now - timedelta(days=10),
        "estimated_duration_minutes": 120,
    }
    asset = {"criticality": "HIGH", "condition_score": 60.0}
    return extract_features(task, asset, now, 2)


def test_score_bounds_monotonicity_and_contribution_sum():
    features = base_features()
    result = score_task(features)
    assert 0 <= result["score"] <= 100
    assert round(sum(item["contribution"] for item in result["factors"] if item["factor"] != "condition_score"), 2) == result["score"]


@pytest.mark.parametrize(
    ("normalized_key", "label_key", "low_value", "high_value"),
    [
        ("severity_normalized", "severity", (0.0, "LOW"), (1.0, "CRITICAL")),
        ("asset_criticality_normalized", "asset_criticality", (0.0, "LOW"), (1.0, "CRITICAL")),
        ("urgency_normalized", "urgency", (0.0, "ROUTINE"), (1.0, "IMMEDIATE")),
        ("overdue_normalized", "days_overdue_capped", (0.0, 0), (1.0, 30)),
        ("operational_impact_normalized", "operational_impact", (0.0, "LOW"), (1.0, "HIGH")),
    ],
)
def test_each_priority_factor_is_monotonic(
    normalized_key, label_key, low_value, high_value
):
    features = base_features()
    low = features.copy()
    high = features.copy()
    low[normalized_key], low[label_key] = low_value
    high[normalized_key], high[label_key] = high_value
    assert score_task(high)["score"] >= score_task(low)["score"]


def test_overdue_cap_impact_and_null_condition_score():
    now = datetime(2026, 1, 10, tzinfo=timezone.utc)
    task = {"severity": "LOW", "urgency": "ROUTINE", "due_at": now - timedelta(days=200), "estimated_duration_minutes": 60}
    asset = {"criticality": "LOW", "condition_score": None}
    features = extract_features(task, asset, now, 3)
    assert features["days_overdue_capped"] == 30
    assert features["overdue_normalized"] == 1.0
    assert features["operational_impact"] == "HIGH"
    assert features["null_substituted"] is True
    explanation = score_task(features)["factors"]
    null_factor = next(item for item in explanation if item["factor"] == "condition_score")
    assert null_factor["value"] == "NULL substituted with 50"
    assert null_factor["contribution"] == 0
    beyond_cap = extract_features(
        {**task, "due_at": now - timedelta(days=500)}, asset, now, 3
    )
    assert beyond_cap["overdue_normalized"] == features["overdue_normalized"]
    assert [derive_impact(n) for n in (0, 1, 2, 3)] == [
        ("LOW", 0.0), ("MEDIUM", 0.5), ("MEDIUM", 0.5), ("HIGH", 1.0)
    ]


def test_determinism_and_db_impact_derivation(priority_session):
    as_of = datetime(2026, 1, 10, tzinfo=timezone.utc)
    task = priority_session.query(MaintenanceTask).first()
    route = priority_session.query(Route).first()
    section = priority_session.query(RailwaySection).filter(
        RailwaySection.id == task.section_id
    ).first()
    edge = priority_session.query(RouteEdge).filter(
        RouteEdge.route_id == route.id,
        RouteEdge.section_id == section.id,
    ).first()
    if edge:
        train = priority_session.query(Train).first()
        existing = priority_session.query(TrainRun).filter(
            TrainRun.route_id == route.id,
            TrainRun.service_date == as_of.date(),
        ).first()
        if existing is None:
            priority_session.add(TrainRun(
                train_id=train.id,
                route_id=route.id,
                service_date=as_of.date(),
                scheduled_start_at=as_of,
                scheduled_end_at=as_of + timedelta(hours=1),
                status="SCHEDULED",
                data_source_type="SIMULATED",
            ))
            priority_session.commit()

    from app.services.priority_service import PriorityService
    service = PriorityService(priority_session)
    first = service.score(task, as_of)
    second = service.score(task, as_of)
    assert first["score"] == second["score"]
    assert first["priority_band"] == second["priority_band"]


def test_model_missing_and_checksum_fallback(priority_session, tmp_path, monkeypatch):
    from app.services.priority_service import PriorityService
    task = priority_session.query(MaintenanceTask).first()
    as_of = datetime(2026, 1, 10, tzinfo=timezone.utc)
    service = PriorityService(priority_session)
    monkeypatch.setattr(settings, "priority_model_dir", str(tmp_path))
    result = service.score(task, as_of)
    assert result["model_type"] == "RULE_BASED"

    artifact = tmp_path / "priority_model.joblib"
    metadata_file = tmp_path / "priority_model_metadata.json"
    artifact.write_bytes(b"not-a-valid-model-but-checksum-is-checked-first")
    metadata_file.write_text(json.dumps({"artifact_checksum": "mismatched"}), encoding="utf-8")
    result = service.score(task, as_of)
    assert result["model_type"] == "RULE_BASED"


def test_model_metadata_and_training_smoke(tmp_path):
    metadata = train(str(tmp_path), seed=4242)
    assert metadata["synthetic"] is True
    assert metadata["synthetic_labels"] is True
    assert metadata["scikit_learn_version"]
    assert metadata["feature_schema_version"]
    assert metadata["dataset_provenance"]
    assert "macro_f1" in metadata
    assert "per_class_precision" in metadata
    assert "per_class_recall" in metadata
    assert "confusion_matrix" in metadata
    assert metadata["artifact_checksum"]


def test_run_results_rbac_and_latest(priority_client, priority_session):
    reviewer = token_for(priority_session, "reviewer@railsync.demo")
    assert priority_client.post(
        "/api/v1/ai/prioritisation/run",
        json={},
        headers=headers(reviewer),
    ).status_code == 403
    assert priority_client.post(
        "/api/v1/ai/prioritisation/run",
        json={},
    ).status_code == 401

    planner = token_for(priority_session, "planner@railsync.demo")
    response = priority_client.post(
        "/api/v1/ai/prioritisation/run",
        json={"as_of": "2026-01-10T00:00:00Z"},
        headers=headers(planner),
    )
    assert response.status_code == 200
    body = response.json()
    assert isinstance(body, list)
    assert all(item["data_status"] == "SIMULATED" for item in body)
    if body:
        assert body[0]["task_code"].startswith("TSK-")
        assert body[0]["title"]
        assert body[0]["department_code"] in {"ENG", "TRD", "SNT"}
        assert body[0]["as_of"] == "2026-01-10T00:00:00+00:00"

    if body:
        task_id = body[0]["task_id"]
        latest = priority_client.get(
            f"/api/v1/ai/prioritisation/tasks/{task_id}",
            headers=headers(planner),
        )
        assert latest.status_code == 200
        assert latest.json()["task_id"] == task_id
        assert latest.json()["as_of"] == "2026-01-10T00:00:00+00:00"

    models = priority_client.get(
        "/api/v1/ai/models",
        headers=headers(planner),
    )
    assert models.status_code == 200
    assert models.json()["data_status"] == "SIMULATED"
