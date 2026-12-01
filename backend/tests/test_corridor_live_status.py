"""Unit tests for corridor live status derivation."""

import uuid
from datetime import datetime, timezone
from unittest.mock import MagicMock, patch

from app.models.entities import Corridor, RailwaySection
from app.services.corridor_status_service import (
    _section_midpoint,
    derive_corridor_status,
)


def test_section_midpoint_calculation():
    geo = {
        "type": "LineString",
        "coordinates": [[77.0, 23.0], [77.5, 23.5], [78.0, 24.0]]
    }
    mid = _section_midpoint(geo)
    assert mid == [23.5, 77.5]

    # Empty or invalid geo
    assert _section_midpoint(None) == [23.1, 77.9]
    assert _section_midpoint({"type": "Point"}) == [23.1, 77.9]


def test_derive_corridor_status_precedence_and_mapping():
    """Verify precedence rules: ACTIVE_MAINTENANCE > OCCUPIED > PLANNED_MAINTENANCE > RESTRICTED > NORMAL."""
    cid = uuid.uuid4()
    mock_corridor = Corridor(id=cid, code="NDLS-CNB", name="Delhi Kanpur Mainline")

    s1_id = uuid.uuid4()
    s2_id = uuid.uuid4()
    s3_id = uuid.uuid4()
    s4_id = uuid.uuid4()
    s5_id = uuid.uuid4()

    sec1 = RailwaySection(id=s1_id, corridor_id=cid, section_code="SEC-01", status="OPERATIONAL", geometry=None)
    sec2 = RailwaySection(id=s2_id, corridor_id=cid, section_code="SEC-02", status="OPERATIONAL", geometry=None)
    sec3 = RailwaySection(id=s3_id, corridor_id=cid, section_code="SEC-03", status="OPERATIONAL", geometry=None)
    sec4 = RailwaySection(id=s4_id, corridor_id=cid, section_code="SEC-04", status="RESTRICTED", geometry=None)
    sec5 = RailwaySection(id=s5_id, corridor_id=cid, section_code="SEC-05", status="OPERATIONAL", geometry=None)

    db = MagicMock()
    # db.get(Corridor, ...) returns mock_corridor
    db.get.side_effect = lambda model, obj_id: mock_corridor if model == Corridor else None

    # db.execute for sections
    exec_sections_mock = MagicMock()
    exec_sections_mock.scalars.return_value.all.return_value = [sec1, sec2, sec3, sec4, sec5]

    # Configure blocks
    t_start_active = datetime(2026, 11, 22, 9, 0, tzinfo=timezone.utc)
    t_end_active = datetime(2026, 11, 22, 11, 0, tzinfo=timezone.utc)

    t_start_planned = datetime(2026, 11, 22, 12, 0, tzinfo=timezone.utc)
    t_end_planned = datetime(2026, 11, 22, 14, 0, tzinfo=timezone.utc)

    b1 = MagicMock()
    b1.id = uuid.uuid4()
    b1.block_code = "BLK-01"
    b1.section_id = s1_id
    b1.starts_at = t_start_active
    b1.ends_at = t_end_active
    b1.status = "APPROVED"
    b1.task = MagicMock()
    b1.task.id = uuid.uuid4()
    b1.task.task_code = "TSK-01"
    b1.task.title = "Track Renewal North"
    b1.task.asset_id = None
    b1.task.asset = None
    b1.task.department = MagicMock()
    b1.task.department.code = "ENG"
    b1.task.department.name = "Engineering"
    b1.task.priority_band = "HIGH"
    b1.task.priority_score = 85.0
    b1.task.severity = "HIGH"
    b1.task.work_type = "Track Renewal"

    b2 = MagicMock()
    b2.id = uuid.uuid4()
    b2.block_code = "BLK-02"
    b2.section_id = s3_id
    b2.starts_at = t_start_planned
    b2.ends_at = t_end_planned
    b2.status = "APPROVED"
    b2.task = MagicMock()
    b2.task.id = uuid.uuid4()
    b2.task.task_code = "TSK-02"
    b2.task.title = "Signal Overhaul"
    b2.task.asset_id = None
    b2.task.asset = None
    b2.task.department = MagicMock()
    b2.task.department.code = "S&T"
    b2.task.department.name = "Signal & Telecom"
    b2.task.priority_band = "MEDIUM"
    b2.task.priority_score = 70.0
    b2.task.severity = "MEDIUM"
    b2.task.work_type = "Signal Overhaul"

    # db.execute for schedule run
    mock_run = MagicMock()
    mock_run.id = uuid.uuid4()
    mock_run.name = "Run 1"
    exec_run_mock = MagicMock()
    exec_run_mock.scalars.return_value.first.return_value = mock_run

    # db.execute for assignments
    assign1 = MagicMock()
    assign1.block = b1
    assign1.task = b1.task
    assign1.task_id = b1.task.id

    assign2 = MagicMock()
    assign2.block = b2
    assign2.task = b2.task
    assign2.task_id = b2.task.id

    exec_priority_mock = MagicMock()
    priority1 = MagicMock()
    priority1.task_id = b1.task.id
    priority1.priority_band = "HIGH"
    priority1.score = 85.0
    priority2 = MagicMock()
    priority2.task_id = b2.task.id
    priority2.priority_band = "MEDIUM"
    priority2.score = 70.0
    exec_priority_mock.scalars.return_value.all.return_value = [priority1, priority2]

    exec_assignments_mock = MagicMock()
    exec_assignments_mock.scalars.return_value.all.return_value = [assign1, assign2]

    # Configure db.execute calls in order:
    # 1: sections query
    # 2: schedule_run APPROVED query (returns mock_run)
    # 3: assignments query
    # 4: train_runs query
    exec_trainruns_mock = MagicMock()
    exec_trainruns_mock.scalars.return_value.all.return_value = []

    db.execute.side_effect = [
        exec_sections_mock,
        exec_run_mock,
        exec_assignments_mock,
        exec_priority_mock,
        exec_trainruns_mock,
    ]

    sim_time = datetime(2026, 11, 22, 10, 0, tzinfo=timezone.utc)

    # Mock a train run with route and snapshot
    tr_mock = MagicMock()
    tr_mock.route = MagicMock()
    tr_mock.train = MagicMock()
    tr_mock.train.train_number = "12004"
    tr_mock.scheduled_start_at = datetime(2026, 11, 22, 9, 30, tzinfo=timezone.utc)
    tr_mock.scheduled_end_at = datetime(2026, 11, 22, 11, 30, tzinfo=timezone.utc)
    exec_trainruns_mock.scalars.return_value.all.return_value = [tr_mock]

    with patch("app.services.corridor_status_service.get_simulation_engine") as mock_engine_getter:
        mock_engine = MagicMock()
        mock_snapshot = MagicMock()
        mock_snapshot.speed_kmph = 85.0
        mock_snapshot.progress_m = 15000.0
        mock_engine.snapshot_at.return_value = mock_snapshot

        mock_edge = MagicMock()
        mock_edge.section_id = s2_id
        mock_engine._edge_for_distance.return_value = mock_edge
        mock_engine_getter.return_value = mock_engine

        result = derive_corridor_status(db, cid, at=sim_time)

    assert result.data_status == "DERIVED"
    assert result.provenance_note == "DERIVED from simulation and the latest proposal"
    assert len(result.sections) == 5

    status_map = {s.section_id: s for s in result.sections}

    # sec1: block is active (10:00 between 09:00 and 11:00) -> ACTIVE_MAINTENANCE
    assert status_map[s1_id].status == "ACTIVE_MAINTENANCE"
    assert b1.id in status_map[s1_id].active_block_ids

    # sec2: train T-101 is on it -> OCCUPIED
    assert status_map[s2_id].status == "OCCUPIED"
    assert "12004" in status_map[s2_id].train_ids

    # sec3: block is planned in future (12:00 > 10:00) -> PLANNED_MAINTENANCE
    assert status_map[s3_id].status == "PLANNED_MAINTENANCE"

    # sec4: section status is RESTRICTED in DB -> RESTRICTED
    assert status_map[s4_id].status == "RESTRICTED"

    # sec5: nothing active -> NORMAL
    assert status_map[s5_id].status == "NORMAL"

    # Worksites check
    assert len(result.maintenance_worksites) == 2
    ws1 = next(w for w in result.maintenance_worksites if w.task_code == "TSK-01")
    assert ws1.is_active is True
    assert ws1.department_code == "ENG"

    ws2 = next(w for w in result.maintenance_worksites if w.task_code == "TSK-02")
    assert ws2.is_active is False
    assert ws2.department_code == "S&T"
