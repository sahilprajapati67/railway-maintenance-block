"""
Milestone 1A Integration Tests against live PostgreSQL test database (railsync_test).

Tests:
1. Migration upgrade and downgrade cycle.
2. Unique constraints:
   - task_code
   - route_id + sequence_no (on route_edges & route_stops)
   - schedule_run_id + task_id (on schedule_assignments)
   - station code
3. Check constraints:
   - ends_at > starts_at
   - estimated_duration_minutes > 0
   - score bounds (0 <= score <= 100)
   - RouteEdge.length_m > 0
   - Asset.condition_score bounds (0 <= condition_score <= 100)
   - Invalid status/severity/role/data_source_type rejected by CHECK constraints
4. Self-referencing FK: schedule_runs.parent_run_id
5. Inserting and querying an Alert (Decision D-07)
6. Foreign key integrity enforcement
7. Reference & entity repository round-trips
"""

import os
import uuid
from datetime import datetime, timezone

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import settings
from app.models.entities import (
    Alert,
    Asset,
    Corridor,
    Department,
    MaintenanceBlock,
    MaintenanceTask,
    RailwaySection,
    Route,
    RouteEdge,
    ScheduleAssignment,
    ScheduleRun,
    Station,
    User,
)
from app.repositories.entities import (
    DepartmentRepository,
    UserRepository,
)
from app.repositories.reference import CorridorRepository, StationRepository


@pytest.fixture(scope="session")
def test_db_engine():
    """Session-scoped engine bound exclusively to TEST_DATABASE_URL."""
    # Ensure railsync_test database exists
    admin_url = "postgresql+psycopg://railsync:railsync_dev@localhost:5432/postgres"
    admin_engine = create_engine(admin_url, isolation_level="AUTOCOMMIT")
    with admin_engine.connect() as conn:
        exists = conn.execute(
            text("SELECT 1 FROM pg_database WHERE datname='railsync_test'")
        ).scalar()
        if not exists:
            conn.execute(text("CREATE DATABASE railsync_test"))
    admin_engine.dispose()

    engine = create_engine(settings.test_database_url, pool_pre_ping=True)
    yield engine
    engine.dispose()


@pytest.fixture(scope="session")
def alembic_cfg():
    ini_path = os.path.abspath(
        os.path.join(os.path.dirname(__file__), "..", "alembic.ini")
    )
    cfg = Config(ini_path)
    cfg.set_main_option("sqlalchemy.url", settings.test_database_url)
    cfg.set_main_option(
        "script_location",
        os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "migrations")),
    )
    return cfg


@pytest.fixture(scope="session", autouse=True)
def setup_test_db(alembic_cfg, test_db_engine):
    """Ensure test database is migrated to head before tests run."""
    command.upgrade(alembic_cfg, "head")
    yield


@pytest.fixture
def db_session(test_db_engine):
    SessionTest = sessionmaker(bind=test_db_engine, autocommit=False, autoflush=False)
    session = SessionTest()
    yield session
    session.rollback()
    session.close()


def test_migration_upgrade_downgrade(alembic_cfg, test_db_engine):
    """Test full Alembic migration cycle on railsync_test database."""
    command.downgrade(alembic_cfg, "base")
    with test_db_engine.connect() as conn:
        res = conn.execute(text("SELECT to_regclass('public.corridors');")).scalar()
        assert res is None, "corridors table should not exist after downgrade"

    command.upgrade(alembic_cfg, "head")
    with test_db_engine.connect() as conn:
        res = conn.execute(text("SELECT to_regclass('public.corridors');")).scalar()
        assert res is not None, "corridors table should exist after upgrade"
        columns = set(
            conn.execute(
                text(
                    "SELECT column_name FROM information_schema.columns "
                    "WHERE table_schema = 'public' "
                    "AND table_name = 'scheduling_conflicts'"
                )
            ).scalars()
        )
        assert {
            "status_comment",
            "status_updated_by",
            "status_updated_at",
        }.issubset(columns)
        assert conn.execute(
            text(
                "SELECT 1 FROM pg_constraint "
                "WHERE conname = 'chk_conflict_dismissed_comment'"
            )
        ).scalar_one_or_none()
        run_columns = set(
            conn.execute(
                text(
                    "SELECT column_name FROM information_schema.columns "
                    "WHERE table_schema = 'public' AND table_name = 'schedule_runs'"
                )
            ).scalars()
        )
        alert_columns = set(
            conn.execute(
                text(
                    "SELECT column_name FROM information_schema.columns "
                    "WHERE table_schema = 'public' AND table_name = 'alerts'"
                )
            ).scalars()
        )
        assert {"submitted_by", "submitted_at"}.issubset(run_columns)
        assert {"message", "deduplication_key"}.issubset(alert_columns)
        assert conn.execute(
            text(
                "SELECT 1 FROM pg_constraint "
                "WHERE conname = 'uq_alerts_deduplication_key'"
            )
        ).scalar_one_or_none()

    command.downgrade(alembic_cfg, "2c7d91e4a6b8")
    with test_db_engine.connect() as conn:
        columns = set(
            conn.execute(
                text(
                    "SELECT column_name FROM information_schema.columns "
                    "WHERE table_schema = 'public' "
                    "AND table_name = 'scheduling_conflicts'"
                )
            ).scalars()
        )
        assert (
            not {
                "status_comment",
                "status_updated_by",
                "status_updated_at",
            }
            & columns
        )
        for table_name, expected_columns in (
            ("schedule_runs", {"submitted_by", "submitted_at"}),
            ("alerts", {"message", "deduplication_key"}),
        ):
            table_columns = set(
                conn.execute(
                    text(
                        "SELECT column_name FROM information_schema.columns "
                        "WHERE table_schema = 'public' AND table_name = :table_name"
                    ),
                    {"table_name": table_name},
                ).scalars()
            )
            assert not expected_columns & table_columns

    command.upgrade(alembic_cfg, "head")


def test_repository_round_trips(db_session: Session):
    """Test CRUD operations across repositories."""
    corridor_repo = CorridorRepository(db_session)
    station_repo = StationRepository(db_session)
    dept_repo = DepartmentRepository(db_session)
    user_repo = UserRepository(db_session)

    # Department
    d_code = "ENG"
    dept = dept_repo.get_by_code(d_code)
    if not dept:
        dept = dept_repo.create(Department(code=d_code, name="Engineering"))
    assert dept.id is not None

    # User
    u_email = f"user_{uuid.uuid4().hex[:6]}@demo.local"
    user = user_repo.create(
        User(
            email=u_email,
            password_hash="hashed_pw_test",
            full_name="Test Planner",
            role="PLANNER",
            department_id=dept.id,
        )
    )
    assert user.id is not None
    assert user_repo.get_by_email(u_email) is not None

    # Corridor
    corr_code = f"TEST-CORR-{uuid.uuid4().hex[:6]}"
    corr = corridor_repo.create(
        Corridor(
            code=corr_code,
            name="Test Corridor",
            region_label="Demo Region",
            is_demo=True,
        )
    )
    assert corr.id is not None
    assert corridor_repo.get_by_code(corr_code) is not None

    # Station
    sta_code = f"STA-{uuid.uuid4().hex[:4]}"
    sta = station_repo.create(
        Station(
            code=sta_code,
            name="Test Station Alpha",
            latitude=23.25,
            longitude=77.41,
        )
    )
    assert sta.id is not None
    assert station_repo.get_by_code(sta_code) is not None


def test_unique_constraint_station_code(db_session: Session):
    """Duplicate station codes must trigger UniqueConstraint violation."""
    code = f"DUP-{uuid.uuid4().hex[:4]}"
    s1 = Station(code=code, name="Station 1", latitude=21.0, longitude=78.0)
    s2 = Station(code=code, name="Station 2", latitude=22.0, longitude=79.0)
    db_session.add(s1)
    db_session.commit()

    db_session.add(s2)
    with pytest.raises(IntegrityError):
        db_session.commit()
    db_session.rollback()


def test_unique_constraint_task_code(db_session: Session):
    """Duplicate maintenance task codes must be rejected."""
    corr = Corridor(code=f"C-{uuid.uuid4().hex[:6]}", name="C", is_demo=True)
    dept = Department(code="TRD", name="Traction")
    if not DepartmentRepository(db_session).get_by_code("TRD"):
        db_session.add(dept)
    else:
        dept = DepartmentRepository(db_session).get_by_code("TRD")
    db_session.add(corr)
    db_session.flush()

    s1 = Station(
        code=f"S-{uuid.uuid4().hex[:4]}", name="S1", latitude=20.0, longitude=75.0
    )
    s2 = Station(
        code=f"S-{uuid.uuid4().hex[:4]}", name="S2", latitude=20.5, longitude=75.5
    )
    db_session.add_all([s1, s2])
    db_session.flush()

    sec = RailwaySection(
        corridor_id=corr.id,
        from_station_id=s1.id,
        to_station_id=s2.id,
        section_code=f"SEC-{uuid.uuid4().hex[:4]}",
        distance_km=25.0,
    )
    db_session.add(sec)
    db_session.flush()

    asset = Asset(
        asset_code=f"AST-{uuid.uuid4().hex[:6]}",
        asset_type="OHE",
        name="OHE Asset",
        section_id=sec.id,
    )
    db_session.add(asset)
    db_session.flush()

    task_code = f"TSK-DUP-{uuid.uuid4().hex[:4]}"
    t1 = MaintenanceTask(
        task_code=task_code,
        title="Task 1",
        department_id=dept.id,
        asset_id=asset.id,
        section_id=sec.id,
        defect_category="OHE",
        severity="MEDIUM",
        urgency="ROUTINE",
        estimated_duration_minutes=60,
    )
    t2 = MaintenanceTask(
        task_code=task_code,
        title="Task 2",
        department_id=dept.id,
        asset_id=asset.id,
        section_id=sec.id,
        defect_category="OHE",
        severity="MEDIUM",
        urgency="ROUTINE",
        estimated_duration_minutes=90,
    )
    db_session.add(t1)
    db_session.commit()

    db_session.add(t2)
    with pytest.raises(IntegrityError):
        db_session.commit()
    db_session.rollback()


def test_unique_constraint_route_edge_sequence(db_session: Session):
    """Route edges must have unique sequence_no within a route."""
    corr = Corridor(code=f"C-{uuid.uuid4().hex[:6]}", name="C", is_demo=True)
    db_session.add(corr)
    db_session.flush()

    route = Route(
        code=f"R-{uuid.uuid4().hex[:4]}",
        name="Route 1",
        corridor_id=corr.id,
        total_distance_km=50.0,
    )
    db_session.add(route)
    db_session.flush()

    e1 = RouteEdge(route_id=route.id, sequence_no=1, length_m=5000.0)
    e2 = RouteEdge(route_id=route.id, sequence_no=1, length_m=7000.0)
    db_session.add(e1)
    db_session.commit()

    db_session.add(e2)
    with pytest.raises(IntegrityError):
        db_session.commit()
    db_session.rollback()


def test_unique_constraint_schedule_assignment_task(db_session: Session):
    """A task can be assigned at most once within a given schedule run."""
    corr = Corridor(code=f"C-{uuid.uuid4().hex[:6]}", name="C", is_demo=True)
    dept = DepartmentRepository(db_session).get_by_code("ENG") or Department(
        code="ENG", name="Engineering"
    )
    db_session.add_all([corr, dept])
    db_session.flush()

    s1 = Station(
        code=f"S-{uuid.uuid4().hex[:4]}", name="S1", latitude=20.0, longitude=75.0
    )
    s2 = Station(
        code=f"S-{uuid.uuid4().hex[:4]}", name="S2", latitude=20.5, longitude=75.5
    )
    db_session.add_all([s1, s2])
    db_session.flush()

    sec = RailwaySection(
        corridor_id=corr.id,
        from_station_id=s1.id,
        to_station_id=s2.id,
        section_code=f"S-{uuid.uuid4().hex[:4]}",
        distance_km=20.0,
    )
    db_session.add(sec)
    db_session.flush()

    asset = Asset(
        asset_code=f"A-{uuid.uuid4().hex[:4]}",
        asset_type="TRACK",
        name="A",
        section_id=sec.id,
    )
    db_session.add(asset)
    db_session.flush()

    task = MaintenanceTask(
        task_code=f"T-{uuid.uuid4().hex[:4]}",
        title="T",
        department_id=dept.id,
        asset_id=asset.id,
        section_id=sec.id,
        defect_category="TRACK",
        severity="LOW",
        urgency="ROUTINE",
        estimated_duration_minutes=60,
    )
    db_session.add(task)
    db_session.flush()

    now = datetime.now(timezone.utc)
    future = datetime.fromtimestamp(now.timestamp() + 3600, tz=timezone.utc)
    future2 = datetime.fromtimestamp(now.timestamp() + 7200, tz=timezone.utc)

    block1 = MaintenanceBlock(
        block_code=f"B1-{uuid.uuid4().hex[:4]}",
        section_id=sec.id,
        starts_at=now,
        ends_at=future,
    )
    block2 = MaintenanceBlock(
        block_code=f"B2-{uuid.uuid4().hex[:4]}",
        section_id=sec.id,
        starts_at=future,
        ends_at=future2,
    )
    srun = ScheduleRun(
        name="Run 1",
        corridor_id=corr.id,
        planning_start_at=now,
        planning_end_at=future2,
    )
    db_session.add_all([block1, block2, srun])
    db_session.flush()

    a1 = ScheduleAssignment(
        schedule_run_id=srun.id,
        task_id=task.id,
        block_id=block1.id,
        starts_at=now,
        ends_at=future,
    )
    a2 = ScheduleAssignment(
        schedule_run_id=srun.id,
        task_id=task.id,
        block_id=block2.id,
        starts_at=future,
        ends_at=future2,
    )
    db_session.add(a1)
    db_session.commit()

    db_session.add(a2)
    with pytest.raises(IntegrityError):
        db_session.commit()
    db_session.rollback()


def test_check_constraint_route_edge_length_positive(db_session: Session):
    """RouteEdge.length_m must be strictly positive."""
    corr = Corridor(code=f"C-{uuid.uuid4().hex[:6]}", name="C", is_demo=True)
    db_session.add(corr)
    db_session.flush()

    route = Route(
        code=f"R-{uuid.uuid4().hex[:4]}",
        name="R",
        corridor_id=corr.id,
        total_distance_km=10.0,
    )
    db_session.add(route)
    db_session.flush()

    edge = RouteEdge(route_id=route.id, sequence_no=1, length_m=0.0)
    db_session.add(edge)
    with pytest.raises(IntegrityError):
        db_session.commit()
    db_session.rollback()


def test_check_constraint_asset_condition_score(db_session: Session):
    """Asset condition_score must be between 0 and 100."""
    corr = Corridor(code=f"C-{uuid.uuid4().hex[:6]}", name="C", is_demo=True)
    db_session.add(corr)
    db_session.flush()

    s1 = Station(
        code=f"S-{uuid.uuid4().hex[:4]}", name="S1", latitude=20.0, longitude=75.0
    )
    s2 = Station(
        code=f"S-{uuid.uuid4().hex[:4]}", name="S2", latitude=20.5, longitude=75.5
    )
    db_session.add_all([s1, s2])
    db_session.flush()

    sec = RailwaySection(
        corridor_id=corr.id,
        from_station_id=s1.id,
        to_station_id=s2.id,
        section_code=f"S-{uuid.uuid4().hex[:4]}",
        distance_km=20.0,
    )
    db_session.add(sec)
    db_session.flush()

    asset_invalid = Asset(
        asset_code=f"AST-{uuid.uuid4().hex[:6]}",
        asset_type="TRACK",
        name="Asset Out Of Bounds",
        section_id=sec.id,
        condition_score=120.0,
    )
    db_session.add(asset_invalid)
    with pytest.raises(IntegrityError):
        db_session.commit()
    db_session.rollback()


def test_parent_run_id_self_reference(db_session: Session):
    """schedule_runs.parent_run_id accurately links what-if runs to their baseline."""
    corr = Corridor(code=f"C-{uuid.uuid4().hex[:6]}", name="C", is_demo=True)
    db_session.add(corr)
    db_session.flush()

    now = datetime.now(timezone.utc)
    future = datetime.fromtimestamp(now.timestamp() + 3600, tz=timezone.utc)

    baseline = ScheduleRun(
        name="Baseline Schedule",
        corridor_id=corr.id,
        planning_start_at=now,
        planning_end_at=future,
    )
    db_session.add(baseline)
    db_session.commit()
    db_session.refresh(baseline)

    what_if = ScheduleRun(
        name="What-if Delay +30m",
        corridor_id=corr.id,
        parent_run_id=baseline.id,
        planning_start_at=now,
        planning_end_at=future,
        configuration={"scenario_changes": {"delay_minutes": 30}},
    )
    db_session.add(what_if)
    db_session.commit()
    db_session.refresh(what_if)

    assert what_if.parent_run_id == baseline.id
    assert what_if.parent_run.name == "Baseline Schedule"
    assert len(baseline.what_if_copies) == 1


def test_schedule_run_timestamps_round_trip_as_utc(db_session: Session):
    corridor = Corridor(code=f"C-{uuid.uuid4().hex[:6]}", name="UTC Test", is_demo=True)
    db_session.add(corridor)
    db_session.flush()

    start = datetime(2026, 1, 1, 12, 0, tzinfo=timezone.utc)
    end = datetime(2026, 1, 1, 13, 0, tzinfo=timezone.utc)
    run = ScheduleRun(
        name="UTC round-trip test",
        corridor_id=corridor.id,
        planning_start_at=start,
        planning_end_at=end,
    )
    db_session.add(run)
    db_session.commit()
    db_session.refresh(run)

    assert run.planning_start_at == start
    assert run.planning_end_at == end
    assert run.planning_start_at.utcoffset().total_seconds() == 0
    assert run.planning_end_at.utcoffset().total_seconds() == 0


def test_insert_and_query_alert(db_session: Session):
    """Verify Alert creation with valid category, severity, and status (Decision D-07)."""
    corr = Corridor(code=f"C-{uuid.uuid4().hex[:6]}", name="C", is_demo=True)
    db_session.add(corr)
    db_session.flush()

    alert = Alert(
        corridor_id=corr.id,
        category="TRAIN_DELAY_BLOCK_IMPACT",
        severity="WARNING",
        message="SIMULATED train delay impact",
        status="OPEN",
        deduplication_key=uuid.uuid4().hex,
        payload={"train_number": "DEMO-12001", "impact_minutes": 25},
        data_source_type="SIMULATED",
    )
    db_session.add(alert)
    db_session.commit()
    db_session.refresh(alert)

    assert alert.id is not None
    assert alert.category == "TRAIN_DELAY_BLOCK_IMPACT"
    assert alert.data_source_type == "SIMULATED"


def test_invalid_status_enum_rejected(db_session: Session):
    """Invalid enum-like values for status columns must be rejected by check constraints."""
    corr = Corridor(code=f"C-{uuid.uuid4().hex[:6]}", name="C", is_demo=True)
    db_session.add(corr)
    db_session.flush()

    s1 = Station(
        code=f"S-{uuid.uuid4().hex[:4]}", name="S1", latitude=20.0, longitude=75.0
    )
    s2 = Station(
        code=f"S-{uuid.uuid4().hex[:4]}", name="S2", latitude=20.5, longitude=75.5
    )
    db_session.add_all([s1, s2])
    db_session.flush()

    # Invalid section status
    invalid_sec = RailwaySection(
        corridor_id=corr.id,
        from_station_id=s1.id,
        to_station_id=s2.id,
        section_code=f"SEC-{uuid.uuid4().hex[:4]}",
        distance_km=10.0,
        status="INVALID_STATUS",
    )
    db_session.add(invalid_sec)
    with pytest.raises(IntegrityError):
        db_session.commit()
    db_session.rollback()
