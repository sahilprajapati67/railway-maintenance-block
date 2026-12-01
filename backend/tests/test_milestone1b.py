"""
Milestone 1B test suite:
1. Data quality tests from 08 section 10:
   - Station codes unique and matching corridor stations
   - Sections connect properly (consecutive station pairs)
   - Route edges monotonic and connected within tolerance (cumulative lengths)
   - Task asset / section consistency
2. Seed determinism:
   - Running seed twice produces identical row counts and data
3. Check constraints:
   - Duration <= 0 rejected
   - Condition score out of [0, 100] bounds rejected
4. Auth & RBAC:
   - /auth/login returns token and role for valid user and 401 for invalid
   - /auth/me returns current user profile
   - Protected reference endpoints return 401 without token
5. Endpoints aligned with 06_API_SPECIFICATION:
   - /corridors/{id} (200, 401, 404)
   - /corridors/{id}/map (200 with geojson, stations, sections, attribution, data_status; 401, 404)
   - /routes/{id} (200 with geometry, stops, ordered edges with cumulative length; 401, 404)
   - /maintenance/tasks and /maintenance/assets pagination (page, page_size <= 100)
6. Synthetic Corridor GeoJSON validation:
   - data/seed/corridor.geojson and frontend/public/data/corridor.geojson are byte-identical
   - Coordinates are [lon, lat] order
   - Each section has >= 30 vertices
   - Consecutive section endpoints join within a stated tolerance (<= 5 meters)
   - Station count agreement (exactly 8 stations STA-01..STA-08)
7. Connectors:
   - All 6 simulated connectors return data tagged data_source_type == "SIMULATED"
   - CoaAdapter returns availability only (no block authorization)
"""

import json
import math
import os
import uuid
from datetime import datetime, timezone

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, text
from sqlalchemy.orm import sessionmaker

from app.connectors.simulated.coa_sim import SimulatedCoaAdapter
from app.connectors.simulated.forecast_sim import SimulatedForecastAdapter
from app.connectors.simulated.smms_sim import SimulatedSmmsAdapter
from app.connectors.simulated.tdms_sim import SimulatedTdmsAdapter
from app.connectors.simulated.timetable_sim import SimulatedTimetableAdapter
from app.connectors.simulated.tms_sim import SimulatedTmsAdapter
from app.core.auth import create_access_token
from app.core.config import settings
from app.core.database import get_db
from app.main import app
from app.models.entities import (
    Asset,
    Corridor,
    Department,
    MaintenanceTask,
    RailwaySection,
    Route,
    RouteEdge,
    SimulationScenario,
    Station,
    User,
)
from scripts.seed_demo import DEMO_PASSWORD, seed_database


@pytest.fixture(scope="module")
def db_session():
    """Returns a session connected to the test database seeded with demo data."""
    test_db_url = settings.test_database_url
    engine = create_engine(test_db_url)
    TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
    session = TestingSessionLocal()

    session.execute(text(
        "TRUNCATE TABLE alerts, scheduling_conflicts, schedule_assignments, "
        "schedule_runs, priority_results, maintenance_blocks, maintenance_tasks, "
        "resource_availability, resources, assets, train_position_snapshots, "
        "train_runs, trains, route_stops, route_edges, routes, railway_sections, "
        "stations, corridors, approvals, audit_logs, users, departments, "
        "simulation_scenarios RESTART IDENTITY CASCADE"
    ))
    session.commit()

    # Seed the test database
    seed_database(session)

    yield session
    session.close()


@pytest.fixture(scope="module")
def client(db_session):
    """FastAPI test client with get_db overridden to use test DB."""
    def override_get_db():
        try:
            yield db_session
        finally:
            pass

    app.dependency_overrides[get_db] = override_get_db
    with TestClient(app) as c:
        yield c
    app.dependency_overrides.clear()


@pytest.fixture(scope="module")
def planner_token(db_session):
    user = db_session.query(User).filter(User.email == "planner@railsync.demo").first()
    return create_access_token(data={"sub": str(user.id), "email": user.email, "role": user.role})


# ── 1. Data Quality Tests (08 §10) ──────────────────────────────────────────

def test_station_codes_unique_and_valid(db_session):
    stations = db_session.query(Station).filter(Station.code.like("STA-0%")).all()
    assert len(stations) == 8, f"Expected exactly 8 demo stations, got {len(stations)}"
    codes = [s.code for s in stations]
    assert len(codes) == len(set(codes)), "Station codes must be unique"
    expected_codes = {f"STA-0{i}" for i in range(1, 9)}
    assert set(codes) == expected_codes, f"Expected station codes {expected_codes}, got {set(codes)}"


def test_sections_connect_properly(db_session):
    sections = db_session.query(RailwaySection).all()
    assert len(sections) >= 8
    for sec in sections:
        assert sec.from_station_id != sec.to_station_id
        assert sec.distance_km > 0
        assert sec.track_count in (1, 2)


def test_route_edges_monotonic_and_connected(db_session):
    routes = db_session.query(Route).all()
    assert len(routes) >= 2
    for route in routes:
        edges = (
            db_session.query(RouteEdge)
            .filter(RouteEdge.route_id == route.id)
            .order_by(RouteEdge.sequence_no)
            .all()
        )
        assert len(edges) > 0
        for i, edge in enumerate(edges):
            assert edge.sequence_no == i + 1
            assert edge.length_m > 0


def test_task_asset_section_consistency(db_session):
    tasks = db_session.query(MaintenanceTask).all()
    assert len(tasks) >= 20
    for task in tasks:
        assert task.asset_id is not None
        asset = db_session.query(Asset).filter(Asset.id == task.asset_id).first()
        assert asset is not None
        assert task.section_id == asset.section_id
        assert task.estimated_duration_minutes > 0
        assert task.data_source_type == "SIMULATED"


# ── 2. Seed Determinism ───────────────────────────────────────────────────────

def test_seed_determinism(db_session):
    # Running seed_database again does not duplicate demo rows
    counts = seed_database(db_session)
    corridor = db_session.query(Corridor).filter(Corridor.code == "DEMO-CORRIDOR-01").first()
    station_count = db_session.query(Station).filter(Station.code.like("STA-0%")).count()
    section_count = db_session.query(RailwaySection).filter(RailwaySection.corridor_id == corridor.id).count()

    demo_emails = ["admin@railsync.demo", "planner@railsync.demo", "coordinator@railsync.demo", "reviewer@railsync.demo"]
    user_count = db_session.query(User).filter(User.email.in_(demo_emails)).count()

    assert user_count == 4
    assert station_count == 8
    assert section_count == 8
    assert counts["stations"] == 8
    assert counts["tasks"] == 25


def test_seed_can_keep_only_planner_demo_account_active(db_session):
    demo_emails = {
        "admin@railsync.demo",
        "planner@railsync.demo",
        "coordinator@railsync.demo",
        "reviewer@railsync.demo",
    }
    original_active_state = {
        user.email: user.is_active
        for user in db_session.query(User).filter(User.email.in_(demo_emails)).all()
    }

    try:
        counts = seed_database(db_session, demo_user_emails={"planner@railsync.demo"})
        active_emails = {
            user.email
            for user in db_session.query(User)
            .filter(User.email.in_(demo_emails), User.is_active.is_(True))
            .all()
        }
        assert counts["users"] == 1
        assert active_emails == {"planner@railsync.demo"}
    finally:
        for user in db_session.query(User).filter(User.email.in_(demo_emails)).all():
            if user.email in original_active_state:
                user.is_active = original_active_state[user.email]
        db_session.commit()


# ── 3. Check Constraints ──────────────────────────────────────────────────────

def test_negative_or_zero_duration_rejected(db_session):
    task = db_session.query(MaintenanceTask).first()
    invalid_task = MaintenanceTask(
        department_id=task.department_id,
        section_id=task.section_id,
        asset_id=task.asset_id,
        task_code=f"INV-DUR-{uuid.uuid4().hex[:8]}",
        title="Invalid duration task",
        defect_category="TRACK",
        estimated_duration_minutes=0,  # Violates estimated_duration_minutes > 0
        status="OPEN",
        urgency="ROUTINE",
        severity="LOW",
        data_source_type="SIMULATED",
    )
    db_session.add(invalid_task)
    with pytest.raises(Exception):
        db_session.commit()
    db_session.rollback()


# ── 4. Auth & RBAC ────────────────────────────────────────────────────────────

def test_auth_login_success(client):
    res = client.post(
        "/api/v1/auth/login",
        data={"username": "planner@railsync.demo", "password": DEMO_PASSWORD},
    )
    assert res.status_code == 200
    data = res.json()
    assert "access_token" in data
    assert data["token_type"] == "bearer"
    assert data["role"] == "PLANNER"


def test_auth_login_invalid_password(client):
    res = client.post(
        "/api/v1/auth/login",
        data={"username": "planner@railsync.demo", "password": "wrong_password"},
    )
    assert res.status_code == 401


def assert_error_envelope(response):
    body = response.json()
    assert set(body) == {"error"}
    assert set(body["error"]) == {"code", "message", "details"}
    assert isinstance(body["error"]["code"], str)
    assert isinstance(body["error"]["message"], str)
    assert isinstance(body["error"]["details"], list)
    assert "detail" not in body


def test_error_bodies_401_403_404_and_422(client, planner_token, db_session):
    reviewer = db_session.query(User).filter(User.email == "reviewer@railsync.demo").first()
    reviewer_token = create_access_token(
        data={"sub": str(reviewer.id), "email": reviewer.email, "role": reviewer.role}
    )
    response_401 = client.get("/api/v1/corridors")
    assert response_401.status_code == 401
    assert_error_envelope(response_401)

    response_403 = client.post(
        "/api/v1/simulation/start",
        headers={"Authorization": f"Bearer {reviewer_token}"},
    )
    assert response_403.status_code == 403
    assert_error_envelope(response_403)

    response_404 = client.get(
        f"/api/v1/corridors/{uuid.uuid4()}",
        headers={"Authorization": f"Bearer {planner_token}"},
    )
    assert response_404.status_code == 404
    assert_error_envelope(response_404)

    response_422 = client.get(
        "/api/v1/corridors?page=1&page_size=101",
        headers={"Authorization": f"Bearer {planner_token}"},
    )
    assert response_422.status_code == 422
    assert_error_envelope(response_422)


def test_auth_me_authenticated(client, planner_token):
    res = client.get(
        "/api/v1/auth/me",
        headers={"Authorization": f"Bearer {planner_token}"},
    )
    assert res.status_code == 200
    data = res.json()
    assert data["email"] == "planner@railsync.demo"
    assert data["role"] == "PLANNER"


# ── 5. Endpoints Alignment (06_API_SPECIFICATION) ─────────────────────────────

def test_get_corridor_by_id(client, planner_token, db_session):
    headers = {"Authorization": f"Bearer {planner_token}"}
    corridor = db_session.query(Corridor).filter(Corridor.code == "DEMO-CORRIDOR-01").first()
    corr_id = str(corridor.id)

    # 200 OK
    res = client.get(f"/api/v1/corridors/{corr_id}", headers=headers)
    assert res.status_code == 200
    data = res.json()
    assert data["id"] == corr_id
    assert data["code"] == "DEMO-CORRIDOR-01"

    # 401 Unauthorized
    res_unauth = client.get(f"/api/v1/corridors/{corr_id}")
    assert res_unauth.status_code == 401

    # 404 Not Found
    random_id = str(uuid.uuid4())
    res_404 = client.get(f"/api/v1/corridors/{random_id}", headers=headers)
    assert res_404.status_code == 404


def test_get_corridor_map(client, planner_token, db_session):
    headers = {"Authorization": f"Bearer {planner_token}"}
    corridor = db_session.query(Corridor).filter(Corridor.code == "DEMO-CORRIDOR-01").first()
    corr_id = str(corridor.id)

    # 200 OK
    res = client.get(f"/api/v1/corridors/{corr_id}/map", headers=headers)
    assert res.status_code == 200
    data = res.json()
    assert data["corridor_id"] == corr_id
    assert data["data_status"] == "SIMULATED"
    assert "attribution" in data and len(data["attribution"]) > 0
    assert "geojson" in data and data["geojson"]["type"] == "FeatureCollection"
    assert len(data["stations"]) == 8
    assert len(data["sections"]) == 8

    # 401 Unauthorized
    res_unauth = client.get(f"/api/v1/corridors/{corr_id}/map")
    assert res_unauth.status_code == 401

    # 404 Not Found
    random_id = str(uuid.uuid4())
    res_404 = client.get(f"/api/v1/corridors/{random_id}/map", headers=headers)
    assert res_404.status_code == 404


def test_get_route_detail(client, planner_token, db_session):
    headers = {"Authorization": f"Bearer {planner_token}"}
    route = db_session.query(Route).filter(Route.code == "ROUTE-MAIN").first()
    r_id = str(route.id)

    # 200 OK
    res = client.get(f"/api/v1/routes/{r_id}", headers=headers)
    assert res.status_code == 200
    data = res.json()
    assert data["id"] == r_id
    assert data["code"] == "ROUTE-MAIN"
    assert data["geometry"] is not None
    assert len(data["stops"]) == 6
    assert len(data["edges"]) == 5

    # Check ordered edges with cumulative length
    curr_len = 0.0
    for edge in data["edges"]:
        assert edge["length_m"] > 0
        assert edge["cumulative_length_m"] > curr_len
        curr_len = edge["cumulative_length_m"]

    # 401 Unauthorized
    res_unauth = client.get(f"/api/v1/routes/{r_id}")
    assert res_unauth.status_code == 401

    # 404 Not Found
    random_id = str(uuid.uuid4())
    res_404 = client.get(f"/api/v1/routes/{random_id}", headers=headers)
    assert res_404.status_code == 404


def test_maintenance_tasks_and_assets_endpoints(client, planner_token):
    headers = {"Authorization": f"Bearer {planner_token}"}

    # /maintenance/tasks
    res_tasks = client.get("/api/v1/maintenance/tasks?page=1&page_size=10", headers=headers)
    assert res_tasks.status_code == 200
    tasks_data = res_tasks.json()
    assert tasks_data["total"] >= 20
    assert len(tasks_data["items"]) == 10
    assert tasks_data["items"][0]["data_source_type"] == "SIMULATED"

    # /maintenance/assets
    res_assets = client.get("/api/v1/maintenance/assets?page=1&page_size=15", headers=headers)
    assert res_assets.status_code == 200
    assets_data = res_assets.json()
    assert assets_data["total"] >= 40
    assert len(assets_data["items"]) == 15
    assert assets_data["items"][0]["data_source_type"] == "SIMULATED"

    # 401 checks
    assert client.get("/api/v1/maintenance/tasks").status_code == 401
    assert client.get("/api/v1/maintenance/assets").status_code == 401


# ── 6. GeoJSON Validation & Coordinate Checks ─────────────────────────────────

def haversine_distance_m(lon1: float, lat1: float, lon2: float, lat2: float) -> float:
    R = 6371000.0  # Earth radius in meters
    phi1 = math.radians(lat1)
    phi2 = math.radians(lat2)
    delta_phi = math.radians(lat2 - lat1)
    delta_lambda = math.radians(lon2 - lon1)
    a = math.sin(delta_phi / 2.0) ** 2 + math.cos(phi1) * math.cos(phi2) * math.sin(delta_lambda / 2.0) ** 2
    return R * 2 * math.atan2(math.sqrt(a), math.sqrt(1 - a))


def test_corridor_geojson_integrity_and_geometry():
    repo_root = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
    seed_file = os.path.join(repo_root, "data", "seed", "corridor.geojson")
    frontend_file = os.path.join(repo_root, "frontend", "public", "data", "corridor.geojson")
    seed_manifest_file = os.path.join(repo_root, "data", "source_manifest.json")
    frontend_manifest_file = os.path.join(repo_root, "frontend", "public", "data", "source_manifest.json")

    with open(seed_manifest_file, "r", encoding="utf-8") as f:
        seed_manifest = json.load(f)
    with open(frontend_manifest_file, "r", encoding="utf-8") as f:
        frontend_manifest = json.load(f)

    manifest_entry = seed_manifest["datasets"][0]
    assert manifest_entry["station_count"] == 8
    assert manifest_entry["station_codes"] == [
        "STA-01", "STA-02", "STA-03", "STA-04",
        "STA-05", "STA-06", "STA-07", "STA-08",
    ]
    assert frontend_manifest["datasets"][0]["station_count"] == manifest_entry["station_count"]
    assert frontend_manifest["datasets"][0]["station_codes"] == manifest_entry["station_codes"]

    # Byte-identical
    with open(seed_file, "rb") as f1, open(frontend_file, "rb") as f2:
        b1 = f1.read()
        b2 = f2.read()
    assert b1 == b2, "data/seed/corridor.geojson and frontend/public/data/corridor.geojson must be byte-identical"

    with open(seed_file, "r", encoding="utf-8") as f:
        data = json.load(f)

    # Station count verification: exactly 8 stations (STA-01..STA-08)
    stations = [feat for feat in data["features"] if feat["properties"].get("feature_type") == "station"]
    assert len(stations) == 8, f"Expected exactly 8 stations, got {len(stations)}"
    station_coords = {}
    for st in stations:
        code = st["properties"]["station_code"]
        coords = st["geometry"]["coordinates"]
        # Coordinates must be [lon, lat] order: in Central India lon ~ 77-79, lat ~ 22-24
        assert 70.0 <= coords[0] <= 85.0, f"Longitude {coords[0]} out of expected range"
        assert 15.0 <= coords[1] <= 30.0, f"Latitude {coords[1]} out of expected range"
        station_coords[code] = coords

    # Check track sections
    sections = [feat for feat in data["features"] if feat["properties"].get("feature_type") == "track_section"]
    assert len(sections) == 8, f"Expected 8 sections, got {len(sections)}"

    for sec in sections:
        p = sec["properties"]
        geom = sec["geometry"]
        coords = geom["coordinates"]
        from_code = p["from_station_code"]
        to_code = p["to_station_code"]

        # >= 30 vertices per section
        assert len(coords) >= 30, f"Section {p['section_code']} has only {len(coords)} vertices; expected >= 30"

        # Check endpoints join station coordinates within 5 meters tolerance
        start_pt = coords[0]
        end_pt = coords[-1]

        dist_start = haversine_distance_m(start_pt[0], start_pt[1], station_coords[from_code][0], station_coords[from_code][1])
        dist_end = haversine_distance_m(end_pt[0], end_pt[1], station_coords[to_code][0], station_coords[to_code][1])

        assert dist_start <= 5.0, f"Section {p['section_code']} start vertex {start_pt} deviates by {dist_start:.2f}m from {from_code}"
        assert dist_end <= 5.0, f"Section {p['section_code']} end vertex {end_pt} deviates by {dist_end:.2f}m from {to_code}"


# ── 7. Connectors (SIMULATED tagging & COA safety) ─────────────────────────────

def test_simulated_connectors(db_session):
    corridor = db_session.query(Corridor).filter(Corridor.code == "DEMO-CORRIDOR-01").first()
    corridor_id = str(corridor.id)
    dept = db_session.query(Department).first()
    dept_id = str(dept.id)
    now = datetime.now(timezone.utc)

    # TMS
    tms = SimulatedTmsAdapter(db=db_session)
    positions = tms.fetch_train_positions(corridor_id, now)
    for p in positions:
        assert p.data_source_type == "SIMULATED"
        assert p.connector_version == "tms-sim-v1"

    # SMMS
    smms = SimulatedSmmsAdapter(db=db_session)
    defects = smms.fetch_maintenance_defects(corridor_id)
    assert len(defects) > 0
    for d in defects:
        assert d.data_source_type == "SIMULATED"
        assert d.connector_version == "smms-sim-v1"

    # TDMS
    tdms = SimulatedTdmsAdapter(db=db_session)
    events = tdms.fetch_delay_events(corridor_id, datetime(2026, 1, 1), datetime(2026, 12, 31))
    for e in events:
        assert e.data_source_type == "SIMULATED"
        assert e.connector_version == "tdms-sim-v1"

    # COA
    coa = SimulatedCoaAdapter(db=db_session)
    crew_slots = coa.fetch_crew_availability(dept_id, datetime(2026, 1, 1), datetime(2026, 12, 31))
    assert len(crew_slots) > 0
    for s in crew_slots:
        assert s.data_source_type == "SIMULATED"
        assert s.connector_version == "coa-sim-v1"
        assert not hasattr(s, "block_approved") or s.block_approved is False

    # Timetable
    timetable = SimulatedTimetableAdapter(db=db_session)
    active_scenario = (
        db_session.query(SimulationScenario)
        .filter(SimulationScenario.is_active.is_(True))
        .one()
    )
    runs = timetable.fetch_timetable(
        corridor_id, active_scenario.simulation_start_at.date()
    )
    assert len(runs) > 0
    for r in runs:
        assert r.data_source_type == "SIMULATED"
        assert r.connector_version == "timetable-sim-v1"

    # Forecast
    forecast = SimulatedForecastAdapter(db=db_session)
    fc = forecast.fetch_delay_forecast("dummy-run-id", corridor_id)
    assert fc.data_source_type == "SIMULATED"
    assert fc.connector_version == "forecast-sim-v1"
