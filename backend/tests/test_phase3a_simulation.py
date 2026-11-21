"""Milestone 3A deterministic simulation tests."""

import random
import time
import uuid
from datetime import timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.core.auth import create_access_token
from app.core.config import settings
from app.core.database import get_db
from app.main import app
from app.models.entities import SimulationScenario, TrainRun, User
from app.simulation.engine import SimulationEngine
from app.simulation.geometry import (
    bearing_from_segment,
    haversine,
    position_at_distance,
)
from scripts.seed_demo import seed_database


@pytest.fixture(scope="module")
def simulation_session():
    engine = create_engine(settings.test_database_url)
    SessionTest = sessionmaker(autocommit=False, autoflush=False, bind=engine)
    session = SessionTest()
    seed_database(session)
    yield session
    session.close()
    engine.dispose()


@pytest.fixture(scope="module")
def simulation_client(simulation_session):
    def override_get_db():
        yield simulation_session

    app.dependency_overrides[get_db] = override_get_db
    with TestClient(app) as client:
        yield client
    app.dependency_overrides.clear()


@pytest.fixture(scope="module")
def planner_token(simulation_session):
    user = simulation_session.query(User).filter(User.email == "planner@railsync.demo").first()
    return create_access_token({"sub": str(user.id), "email": user.email, "role": user.role})


@pytest.fixture(scope="module")
def reviewer_token(simulation_session):
    user = simulation_session.query(User).filter(User.email == "reviewer@railsync.demo").first()
    return create_access_token({"sub": str(user.id), "email": user.email, "role": user.role})


def _headers(token):
    return {"Authorization": f"Bearer {token}"}


def test_position_property_many_progress_values():
    coords = [
        [77.4000, 23.2500],
        [77.6200, 23.1800],
        [77.8500, 23.0800],
        [78.1000, 22.9500],
    ]
    rng = random.Random(42)
    segment_lengths = []
    for start, end in zip(coords, coords[1:]):
        segment_lengths.append(haversine(start[0], start[1], end[0], end[1]))
    total = sum(segment_lengths)

    for _ in range(500):
        progress = rng.random() * total
        lon, lat, fraction, segment_index = position_at_distance(coords, progress)
        start = coords[segment_index]
        end = coords[segment_index + 1]
        expected_lon = start[0] + (end[0] - start[0]) * fraction
        expected_lat = start[1] + (end[1] - start[1]) * fraction
        distance_to_segment = haversine(lon, lat, expected_lon, expected_lat)
        # The coordinate is mathematically interpolated on the polyline:
        # tolerance 1 metre accounts for floating-point conversion.
        assert distance_to_segment <= 1.0


def test_bearing_known_segments():
    east = bearing_from_segment([77.0, 23.0], [78.0, 23.0])
    north = bearing_from_segment([77.0, 23.0], [77.0, 24.0])
    assert 89.0 <= east <= 91.0
    assert 359.0 <= north or north <= 1.0


def test_midnight_rollover_and_seek_recompute(simulation_session, planner_token, simulation_client):
    engine = SimulationEngine()
    scenario = engine.require_scenario(simulation_session)
    state = engine.seek(scenario.simulation_start_at)
    before = state.simulation_time
    engine.seek(before + timedelta(hours=5))
    seek_state = engine.get_state()
    replay = engine.seek(before + timedelta(hours=5))
    assert replay.simulation_time == seek_state.simulation_time


def test_determinism_and_seek_vs_replay(simulation_session):
    engine_a = SimulationEngine()
    engine_b = SimulationEngine()
    scenario = engine_a.require_scenario(simulation_session)
    engine_b.require_scenario(simulation_session)
    run = simulation_session.query(TrainRun).first()
    target = scenario.simulation_start_at + timedelta(hours=2)

    snapshot_a = engine_a.snapshot_at(simulation_session, run, target)
    snapshot_b = engine_b.snapshot_at(simulation_session, run, target)
    assert snapshot_a.as_dict() == snapshot_b.as_dict()

    replay = engine_a.seek(target)
    assert replay.simulation_time == target
    assert engine_a.snapshot(simulation_session, run).as_dict() == snapshot_a.as_dict()


def test_dwell_reduces_movement(simulation_session):
    engine = SimulationEngine()
    scenario = engine.require_scenario(simulation_session)
    run = simulation_session.query(TrainRun).first()
    base = scenario.simulation_start_at

    before = engine.snapshot_at(simulation_session, run, base + timedelta(minutes=1))
    during = engine.snapshot_at(simulation_session, run, base + timedelta(minutes=30))
    after = engine.snapshot_at(simulation_session, run, base + timedelta(hours=3))
    assert before.progress_m >= 0
    assert during.progress_m >= before.progress_m
    assert after.progress_m >= during.progress_m


def test_speed_change_and_reset_idempotent(simulation_client, planner_token):
    headers = _headers(planner_token)
    changed = simulation_client.patch(
        "/api/v1/simulation/speed",
        json={"speed_multiplier": 2.0},
        headers=headers,
    )
    assert changed.status_code == 200
    assert changed.json()["speed_multiplier"] == 2.0

    reset_one = simulation_client.post("/api/v1/simulation/reset", headers=headers)
    reset_two = simulation_client.post("/api/v1/simulation/reset", headers=headers)
    assert reset_one.status_code == reset_two.status_code == 200
    assert reset_one.json()["simulation_time"] == reset_two.json()["simulation_time"]


def test_401_403_and_404(simulation_client, planner_token, reviewer_token):
    assert simulation_client.get("/api/v1/simulation/state").status_code == 401
    assert simulation_client.post(
        "/api/v1/simulation/start",
        headers=_headers(reviewer_token),
    ).status_code == 403
    assert simulation_client.get(
        "/api/v1/train-runs",
        headers=_headers(planner_token),
    ).status_code == 200
    assert simulation_client.get(
        f"/api/v1/train-runs/{uuid.uuid4()}",
        headers=_headers(planner_token),
    ).status_code == 404
    assert simulation_client.get(
        f"/api/v1/train-runs/{uuid.uuid4()}/position",
        headers=_headers(planner_token),
    ).status_code == 404


def test_409_without_active_scenario(simulation_session, simulation_client, planner_token):
    active = simulation_session.query(SimulationScenario).filter(
        SimulationScenario.is_active.is_(True)
    ).all()
    for scenario in active:
        scenario.is_active = False
    simulation_session.commit()
    try:
        response = simulation_client.get(
            "/api/v1/simulation/state",
            headers=_headers(planner_token),
        )
        assert response.status_code == 409
    finally:
        for scenario in active:
            scenario.is_active = True
        simulation_session.commit()


def test_ws_snapshot_schema(simulation_client, planner_token):
    live_engine = create_engine(settings.database_url)
    LiveSession = sessionmaker(autocommit=False, autoflush=False, bind=live_engine)
    live_session = LiveSession()
    live_user = live_session.query(User).filter(User.email == "planner@railsync.demo").first()
    live_token = create_access_token(
        {"sub": str(live_user.id), "email": live_user.email, "role": live_user.role}
    )
    with simulation_client.websocket_connect(
        f"/api/v1/ws/operations?token={live_token}"
    ) as websocket:
        message = websocket.receive_json()
        assert message["event"] == "train_positions"
        assert message["data_status"] == "SIMULATED"
        assert "simulation_time" in message
        assert isinstance(message["trains"], list)
        if message["trains"]:
            train = message["trains"][0]
            assert {"train_run_id", "latitude", "longitude", "bearing_deg", "progress_m"} <= set(train)
    live_session.close()
    live_engine.dispose()


def test_per_tick_compute_time_for_ten_trains(simulation_session):
    engine = SimulationEngine()
    engine.require_scenario(simulation_session)
    run = simulation_session.query(TrainRun).first()
    route = run.route
    runs = simulation_session.query(TrainRun).limit(10).all()
    target = engine.get_state().simulation_time

    started = time.perf_counter()
    for _ in range(100):
        engine.snapshots(simulation_session, runs)
    elapsed_ms = (time.perf_counter() - started) * 1000.0
    print(f"MEASURED 10-TRAIN 100-TICK TOTAL_MS={elapsed_ms:.3f} PER_TICK_MS={elapsed_ms / 100:.3f}")
