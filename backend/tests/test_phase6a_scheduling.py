"""Phase 6A scheduling-core tests; only the seeded pipeline uses PostgreSQL."""

from __future__ import annotations

import os
from datetime import datetime, time, timedelta, timezone

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, text
from sqlalchemy.orm import sessionmaker

from app.core.config import settings
from app.models.entities import (
    Corridor,
    Department,
    MaintenanceTask,
    RailwaySection,
    Resource,
    SimulationScenario,
    Train,
    TrainRun,
)
from app.scheduling.candidate_window_service import generate_candidate_windows
from app.scheduling.conflict_explainer import ConflictExplainer
from app.scheduling.data_loader import load_scheduling_problem
from app.scheduling.ortools_scheduler import (
    _SOLVER_STATUS_NAMES,
    OrtoolsScheduler,
    objective_term_coefficients,
)
from app.scheduling.resource_availability_service import build_availability_map
from app.scheduling.schedule_validator import ScheduleValidator
from app.scheduling.traffic_occupancy_service import build_occupancy_intervals
from app.scheduling.types import (
    Assignment,
    CandidateWindow,
    ObjectiveWeights,
    OccupancyInterval,
    ResourceAvailabilityInput,
    ResourceInput,
    RouteEdgeInput,
    SchedulingProblem,
    TaskInput,
    TrainRunInput,
)
from app.services.maintenance_service import KNOWN_EQUIPMENT, KNOWN_SKILLS
from scripts.seed_demo import seed_database

UTC = timezone.utc
PLANNING_START = datetime(2026, 1, 1, 8, tzinfo=UTC)
PLANNING_END = PLANNING_START + timedelta(hours=4)


def at(hour: int, minute: int = 0, day: int = 1) -> datetime:
    return datetime(2026, 1, day, hour, minute, tzinfo=UTC)


def make_task(
    task_id: str,
    section_id: str = "SEC-A",
    department_id: str = "ENG",
    duration: int = 60,
    *,
    score: float = 80,
    band: str = "HIGH",
    overdue: bool = False,
    skills: tuple[str, ...] = (),
    equipment: tuple[str, ...] = (),
    group: str | None = None,
    earliest: datetime | None = None,
    latest: datetime | None = None,
    asset_section_id: str | None = None,
) -> TaskInput:
    return TaskInput(
        task_id=task_id,
        section_id=section_id,
        department_id=department_id,
        duration_minutes=duration,
        priority_score=score,
        priority_band=band,
        is_overdue=overdue,
        required_skills=skills,
        required_equipment=equipment,
        compatible_group_key=group,
        earliest_start_at=earliest,
        latest_finish_at=latest,
        asset_section_id=asset_section_id or section_id,
    )


def make_window(
    section_id: str = "SEC-A",
    start: datetime = PLANNING_START,
    end: datetime = PLANNING_END,
    window_id: str = "WIN-A",
) -> CandidateWindow:
    return CandidateWindow(window_id, section_id, start, end)


def make_problem(
    tasks: tuple[TaskInput, ...],
    windows: tuple[CandidateWindow, ...] | None = None,
    *,
    occupancies: tuple[OccupancyInterval, ...] = (),
    resources: tuple[ResourceInput, ...] = (),
    availability: tuple[ResourceAvailabilityInput, ...] = (),
    compatible_pairs: frozenset[tuple[str, str]] = frozenset(),
    required: frozenset[str] = frozenset(),
    missing_traffic: frozenset[str] = frozenset(),
    weights: ObjectiveWeights | None = None,
    safety_buffer: int = 5,
) -> SchedulingProblem:
    return SchedulingProblem(
        planning_start_at=PLANNING_START,
        planning_end_at=PLANNING_END,
        tasks=tasks,
        candidate_windows=windows
        if windows is not None
        else tuple(
            make_window(section, window_id=f"WIN-{section}")
            for section in sorted({task.section_id for task in tasks})
        ),
        occupancies=occupancies,
        resources=resources,
        resource_availability=availability,
        compatible_department_pairs=compatible_pairs,
        required_task_ids=required,
        missing_traffic_section_ids=missing_traffic,
        safety_buffer_minutes=safety_buffer,
        objective_weights=weights or ObjectiveWeights(),
    )


def test_occupancy_geometry_delay_buffer_and_midnight_crossing():
    planning_start = datetime(2026, 1, 1, 23, tzinfo=UTC)
    planning_end = planning_start + timedelta(hours=3)
    run = TrainRunInput(
        train_run_id="RUN-1",
        scheduled_start_at=datetime(2026, 1, 1, 23, 50, tzinfo=UTC),
        scheduled_end_at=datetime(2026, 1, 2, 0, 50, tzinfo=UTC),
        route_edges=(RouteEdgeInput("SEC-A", 60_000),),
        simulated_delay_minutes=20,
        speed_kmph=60,
        high_impact=True,
    )
    occupancy = build_occupancy_intervals(
        [run], planning_start, planning_end, safety_buffer_minutes=5
    )
    assert len(occupancy) == 1
    assert occupancy[0].starts_at == datetime(2026, 1, 2, 0, 10, tzinfo=UTC)
    assert occupancy[0].ends_at == datetime(2026, 1, 2, 1, 10, tzinfo=UTC)

    windows = generate_candidate_windows(
        ["SEC-A"],
        planning_start,
        planning_end,
        occupancy,
        safety_buffer_minutes=5,
        min_window_minutes=30,
    )
    assert windows[0].starts_at == planning_start
    assert windows[0].ends_at == datetime(2026, 1, 2, 0, 5, tzinfo=UTC)
    assert windows[1].starts_at == datetime(2026, 1, 2, 1, 15, tzinfo=UTC)
    assert windows[0].disruption_cost == 1
    assert windows[1].nearby_high_impact_train_ids == ("RUN-1",)


def test_candidate_windows_merge_occupancy_apply_minimum_and_hours():
    occupancies = (
        OccupancyInterval("SEC-A", at(9), at(9, 20), "R1"),
        OccupancyInterval("SEC-A", at(9, 15), at(9, 35), "R2"),
    )
    windows = generate_candidate_windows(
        ["SEC-A"],
        PLANNING_START,
        PLANNING_END,
        occupancies,
        safety_buffer_minutes=5,
        min_window_minutes=30,
        maintenance_hours=(time(8), time(12)),
    )
    assert len(windows) == 2
    assert windows[0].ends_at == at(8, 55)
    assert windows[1].starts_at == at(9, 40)
    assert windows[1].ends_at == at(12)
    assert all(
        window.ends_at - window.starts_at >= timedelta(minutes=30) for window in windows
    )

    short_only = generate_candidate_windows(
        ["SEC-A"],
        at(8),
        at(8, 29),
        [],
        min_window_minutes=30,
    )
    assert short_only == []


def test_candidate_windows_support_overnight_maintenance_hours():
    windows = generate_candidate_windows(
        ["SEC-A"],
        at(0),
        at(6),
        [],
        min_window_minutes=30,
        maintenance_hours=(time(22), time(4)),
    )
    assert len(windows) == 1
    assert windows[0].starts_at == at(0)
    assert windows[0].ends_at == at(4)


def test_resource_availability_merges_and_subtracts_blockouts():
    resource = ResourceInput("R1", "ENG", "CREW", 1, ("TRACK",))
    availability = build_availability_map(
        [resource],
        [
            ResourceAvailabilityInput("R1", at(8), at(10)),
            ResourceAvailabilityInput("R1", at(9, 30), at(11)),
            ResourceAvailabilityInput("R1", at(9), at(9, 45), "UNAVAILABLE"),
        ],
        PLANNING_START,
        PLANNING_END,
    )
    assert availability["R1"] == (
        ResourceAvailabilityInput("R1", at(8), at(9)),
        ResourceAvailabilityInput("R1", at(9, 45), at(11)),
    )
    with pytest.raises(ValueError, match="Unknown resource ID"):
        build_availability_map(
            [resource],
            [ResourceAvailabilityInput("R2", at(8), at(9))],
            PLANNING_START,
            PLANNING_END,
        )


def test_normal_case_schedules_multiple_tasks_and_validates():
    tasks = (
        make_task("T1", score=95),
        make_task("T2", score=80),
        make_task("T3", section_id="SEC-B", score=60, duration=45),
    )
    windows = (
        make_window("SEC-A", window_id="WA"),
        make_window("SEC-B", window_id="WB"),
    )
    problem = make_problem(tasks, windows)
    result = OrtoolsScheduler().solve(problem, time_limit_seconds=3)

    assert result.solver_status in {"OPTIMAL", "FEASIBLE"}
    assert len(result.assignments) == 3
    assert result.validation.is_valid
    assert ScheduleValidator().validate(problem, result.assignments).violations == ()


def test_delay_shifts_candidate_window_and_task_assignment():
    def problem_for(delay: int) -> SchedulingProblem:
        run = TrainRunInput(
            train_run_id="RUN",
            scheduled_start_at=at(8),
            scheduled_end_at=at(9),
            route_edges=(RouteEdgeInput("SEC-A", 60_000),),
            simulated_delay_minutes=delay,
            speed_kmph=60,
        )
        occupancy = build_occupancy_intervals([run], PLANNING_START, PLANNING_END)
        windows = generate_candidate_windows(
            ["SEC-A"],
            PLANNING_START,
            PLANNING_END,
            occupancy,
            safety_buffer_minutes=5,
            min_window_minutes=30,
        )
        return make_problem(
            (make_task("T1", duration=60),),
            tuple(windows),
            occupancies=tuple(occupancy),
            weights=ObjectiveWeights(window_edge_proximity_minutes=0),
        )

    on_time = problem_for(0)
    delayed = problem_for(60)
    on_time_result = OrtoolsScheduler().solve(on_time, time_limit_seconds=3)
    delayed_result = OrtoolsScheduler().solve(delayed, time_limit_seconds=3)
    assert (
        on_time_result.assignments[0].starts_at
        < delayed_result.assignments[0].starts_at
    )
    assert on_time_result.assignments[0].starts_at == at(9, 5)
    assert delayed_result.assignments[0].starts_at == at(10, 5)
    assert delayed_result.validation.is_valid


def test_resource_shortage_leaves_task_unassigned_with_specific_reason():
    task = make_task("T1", skills=("TRACK_TAMPING",), score=100, band="CRITICAL")
    problem = make_problem((task,))
    result = OrtoolsScheduler().solve(problem, time_limit_seconds=3)
    explained = ConflictExplainer().explain(result.validation, result, problem)

    assert result.unassigned_task_ids == ("T1",)
    assert explained["unassigned_reasons"][0]["reason_code"] == "RESOURCE_UNAVAILABLE"
    assert explained["unassigned_reasons"][0]["suggestion_type"] == "HEURISTIC"
    assert (
        "SIMPLIFIED DEMO CONSTRAINTS"
        in explained["unassigned_reasons"][0]["explanation"]
    )
    assert (
        "not Indian Railways rules" in explained["unassigned_reasons"][0]["explanation"]
    )


def test_compatible_tasks_can_overlap_but_incompatible_tasks_cannot():
    only_hour = make_window("SEC-A", at(8), at(9), "ONLY")
    compatible_tasks = (
        make_task("ENG-1", department_id="ENG", duration=60, group="PAIR"),
        make_task("TRD-1", department_id="TRD", duration=60, group="PAIR"),
    )
    compatible_problem = make_problem(
        compatible_tasks,
        (only_hour,),
        compatible_pairs=frozenset({("ENG", "TRD")}),
    )
    compatible_result = OrtoolsScheduler().solve(
        compatible_problem, time_limit_seconds=3
    )
    assert len(compatible_result.assignments) == 2
    assert (
        compatible_result.assignments[0].starts_at
        == compatible_result.assignments[1].starts_at
    )
    assert compatible_result.validation.is_valid

    incompatible_tasks = (
        make_task("ENG-2", department_id="ENG", duration=60),
        make_task("TRD-2", department_id="TRD", duration=60),
    )
    two_hours = make_window("SEC-A", at(8), at(10), "TWO-HOURS")
    incompatible_problem = make_problem(incompatible_tasks, (two_hours,))
    incompatible_result = OrtoolsScheduler().solve(
        incompatible_problem, time_limit_seconds=3
    )
    first, second = incompatible_result.assignments
    assert first.ends_at <= second.starts_at or second.ends_at <= first.starts_at
    assert incompatible_result.validation.is_valid


def test_resource_bundle_assignment_and_capacity_constraint():
    tasks = (
        make_task("T1", section_id="SEC-A", skills=("TRACK",)),
        make_task("T2", section_id="SEC-B", skills=("TRACK",)),
    )
    windows = (
        make_window("SEC-A", window_id="WA"),
        make_window("SEC-B", window_id="WB"),
    )
    resource = ResourceInput("CREW", "ENG", "CREW", 1, ("TRACK",))
    availability = (ResourceAvailabilityInput("CREW", PLANNING_START, PLANNING_END),)
    problem = make_problem(
        tasks,
        windows,
        resources=(resource,),
        availability=availability,
    )
    result = OrtoolsScheduler().solve(problem, time_limit_seconds=3)
    assert len(result.assignments) == 2
    assert all(item.resource_ids == ("CREW",) for item in result.assignments)
    assert (
        result.assignments[0].ends_at <= result.assignments[1].starts_at
        or result.assignments[1].ends_at <= result.assignments[0].starts_at
    )
    assert result.validation.is_valid


def test_resource_availability_windows_constrain_solver_start():
    task = make_task("T1", skills=("TRACK",))
    resource = ResourceInput("CREW", "ENG", "CREW", 1, ("TRACK",))
    problem = make_problem(
        (task,),
        resources=(resource,),
        availability=(ResourceAvailabilityInput("CREW", at(10), at(11)),),
    )
    result = OrtoolsScheduler().solve(problem, time_limit_seconds=3)
    assert result.solver_status in {"OPTIMAL", "FEASIBLE"}
    assert len(result.assignments) == 1
    assert result.assignments[0].starts_at >= at(10)
    assert result.assignments[0].ends_at <= at(11)
    assert result.validation.is_valid


def test_required_infeasible_case_returns_no_valid_schedule():
    task = make_task("REQUIRED", skills=("MISSING_SKILL",))
    problem = make_problem((task,), required=frozenset({"REQUIRED"}))
    result = OrtoolsScheduler().solve(problem, time_limit_seconds=3)
    assert result.solver_status == "INFEASIBLE"
    assert result.assignments == ()
    assert result.is_valid is False
    assert result.validation.is_valid is False
    assert result.validation.as_dict()["is_valid"] is False


def test_invalid_integer_objective_input_maps_to_model_invalid():
    problem = make_problem(
        (make_task("T1"),),
        weights=ObjectiveWeights(priority=100.5),
    )
    result = OrtoolsScheduler().solve(problem, time_limit_seconds=3)
    assert result.solver_status == "MODEL_INVALID"
    assert result.is_valid is False


def test_solver_status_mapping_and_integer_objective_coefficients():
    assert set(_SOLVER_STATUS_NAMES.values()) == {
        "OPTIMAL",
        "FEASIBLE",
        "INFEASIBLE",
        "UNKNOWN",
        "MODEL_INVALID",
    }
    coefficients = objective_term_coefficients(
        make_task("T1", score=87.25, band="CRITICAL", overdue=True),
        make_window(),
        ObjectiveWeights(),
    )
    assert all(type(value) is int for value in coefficients.values())
    assert coefficients["priority"] == 872_500
    assert coefficients["overdue_bonus"] == 10
    assert coefficients["critical_bonus"] == 10


def test_same_input_and_seed_produce_identical_assignments():
    problem = make_problem(
        (make_task("T1", score=90), make_task("T2", score=70)),
    )
    scheduler = OrtoolsScheduler()
    first = scheduler.solve(problem, time_limit_seconds=3, random_seed=42)
    second = scheduler.solve(problem, time_limit_seconds=3, random_seed=42)
    assert first.solver_status == second.solver_status
    assert first.objective_value == second.objective_value
    assert first.assignments == second.assignments


@pytest.mark.parametrize(
    ("violation_code", "problem_factory", "assignments_factory"),
    [
        (
            "INTERVAL_BOUNDARY",
            lambda: make_problem((make_task("T1"),)),
            lambda: (Assignment("T1", "SEC-A", "WIN-SEC-A", at(9), at(9)),),
        ),
        (
            "WINDOW_FIT",
            lambda: make_problem((make_task("T1"),)),
            lambda: (Assignment("T1", "SEC-A", "WIN-SEC-A", at(7), at(8)),),
        ),
        (
            "SECTION_CONFLICT",
            lambda: make_problem(
                (make_task("T1"), make_task("T2")),
                (make_window(window_id="WIN-SEC-A"),),
            ),
            lambda: (
                Assignment("T1", "SEC-A", "WIN-SEC-A", at(9), at(10)),
                Assignment("T2", "SEC-A", "WIN-SEC-A", at(9), at(10)),
            ),
        ),
        (
            "INCOMPATIBLE_TASKS",
            lambda: make_problem(
                (
                    make_task("T1", department_id="ENG", group="PAIR"),
                    make_task("T2", department_id="TRD", group="PAIR"),
                ),
                (make_window(window_id="WIN-SEC-A"),),
            ),
            lambda: (
                Assignment("T1", "SEC-A", "WIN-SEC-A", at(9), at(10)),
                Assignment("T2", "SEC-A", "WIN-SEC-A", at(9), at(10)),
            ),
        ),
        (
            "TRAIN_OCCUPANCY",
            lambda: make_problem(
                (make_task("T1"),),
                occupancies=(OccupancyInterval("SEC-A", at(9), at(10), "RUN"),),
            ),
            lambda: (Assignment("T1", "SEC-A", "WIN-SEC-A", at(9, 4), at(10, 4)),),
        ),
        (
            "TASK_SECTION_MISMATCH",
            lambda: make_problem(
                (make_task("T1", asset_section_id="SEC-B"),),
            ),
            lambda: (Assignment("T1", "SEC-A", "WIN-SEC-A", at(9), at(10)),),
        ),
        (
            "EARLIEST_START",
            lambda: make_problem(
                (make_task("T1", earliest=at(9, 30)),),
            ),
            lambda: (Assignment("T1", "SEC-A", "WIN-SEC-A", at(9), at(10)),),
        ),
        (
            "LATEST_FINISH",
            lambda: make_problem(
                (make_task("T1", latest=at(9, 30)),),
            ),
            lambda: (Assignment("T1", "SEC-A", "WIN-SEC-A", at(9), at(10)),),
        ),
        (
            "DUPLICATE_TASK_ASSIGNMENT",
            lambda: make_problem((make_task("T1"),)),
            lambda: (
                Assignment("T1", "SEC-A", "WIN-SEC-A", at(8), at(9)),
                Assignment("T1", "SEC-A", "WIN-SEC-A", at(10), at(11)),
            ),
        ),
        (
            "DURATION_MISMATCH",
            lambda: make_problem((make_task("T1", duration=60),)),
            lambda: (Assignment("T1", "SEC-A", "WIN-SEC-A", at(9), at(9, 30)),),
        ),
    ],
)
def test_validator_catches_injected_violation_types(
    violation_code, problem_factory, assignments_factory
):
    result = ScheduleValidator().validate(problem_factory(), assignments_factory())
    assert result.is_valid is False
    assert violation_code in {item.code for item in result.violations}


def test_validator_catches_resource_eligibility_availability_and_capacity():
    task1 = make_task("T1", section_id="SEC-A", skills=("TRACK",))
    task2 = make_task("T2", section_id="SEC-B", skills=("TRACK",))
    resource = ResourceInput("CREW", "ENG", "CREW", 1, ("TRACK",))
    windows = (
        make_window("SEC-A", window_id="WA"),
        make_window("SEC-B", window_id="WB"),
    )
    base = make_problem(
        (task1, task2),
        windows,
        resources=(resource,),
        availability=(ResourceAvailabilityInput("CREW", at(10), at(12)),),
    )
    assignments = (
        Assignment("T1", "SEC-A", "WA", at(9), at(10), ("CREW",)),
        Assignment("T2", "SEC-B", "WB", at(9), at(10), ("CREW",)),
    )
    result = ScheduleValidator().validate(base, assignments)
    codes = {item.code for item in result.violations}
    assert "RESOURCE_UNAVAILABLE" in codes
    assert "RESOURCE_CAPACITY" in codes

    wrong_department = ResourceInput("OTHER", "TRD", "CREW", 1, ("TRACK",))
    bad_eligibility_problem = make_problem(
        (task1,),
        resources=(wrong_department,),
        availability=(ResourceAvailabilityInput("OTHER", at(8), at(12)),),
    )
    bad_eligibility = ScheduleValidator().validate(
        bad_eligibility_problem,
        (Assignment("T1", "SEC-A", "WIN-SEC-A", at(9), at(10), ("OTHER",)),),
    )
    assert "RESOURCE_ELIGIBILITY" in {item.code for item in bad_eligibility.violations}


def test_conflict_explainer_reports_joint_causes_without_overclaiming():
    task = make_task("T1", skills=("TRACK",))
    problem = make_problem(
        (task,),
        windows=(make_window("SEC-A", at(8), at(8, 45), "SHORT"),),
    )
    result = OrtoolsScheduler().solve(problem, time_limit_seconds=3)
    explained = ConflictExplainer().explain(result.validation, result, problem)
    unassigned = explained["unassigned_reasons"][0]
    assert unassigned["reason_code"] == "UNKNOWN"
    assert len(unassigned["candidate_causes"]) >= 2
    assert "no single cause" in unassigned["explanation"].lower()


def test_time_limited_feasible_addable_task_reports_solver_limit_reached():
    first_task = make_task("T1", section_id="SEC-A", duration=60, score=100)
    delayed_task = make_task("T2", section_id="SEC-B", duration=60, score=0)
    problem = make_problem(
        (first_task, delayed_task),
        windows=(
            make_window("SEC-A", at(8), at(10), "WA"),
            make_window("SEC-B", at(8), at(10), "WB"),
        ),
    )
    limited_result = OrtoolsScheduler().solve(
        problem,
        time_limit_seconds=0.1,
        stop_after_first_solution=True,
    )
    assert limited_result.solver_status == "FEASIBLE"
    assert limited_result.unassigned_task_ids == ("T2",)
    assert ConflictExplainer._can_add_alone(
        delayed_task, problem, limited_result.assignments
    ) is True
    explanation = ConflictExplainer().explain(
        limited_result.validation,
        limited_result,
        problem,
    )

    assert explanation["unassigned_reasons"][0]["reason_code"] == (
        "SOLVER_LIMIT_REACHED"
    )


@pytest.fixture(scope="module")
def seeded_scheduling_session():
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


def test_seeded_task_requirements_match_resource_skill_vocabulary(
    seeded_scheduling_session,
):
    session = seeded_scheduling_session
    departments = {
        str(department.id): department.code
        for department in session.query(Department).all()
    }
    resources = session.query(Resource).all()
    tasks = (
        session.query(MaintenanceTask)
        .filter(MaintenanceTask.task_code.like("TSK-2026-%"))
        .all()
    )
    assert len(tasks) == 25
    for task in tasks:
        department_code = departments[str(task.department_id)]
        for skill in task.required_skills or []:
            assert skill in KNOWN_SKILLS
            assert any(
                resource.department_id == task.department_id
                and resource.resource_type == "CREW"
                and skill in (resource.skills or [])
                for resource in resources
            ), f"{task.task_code} requires unknown crew skill {skill}"
        for equipment in task.required_equipment or []:
            assert equipment in KNOWN_EQUIPMENT
            assert any(
                resource.department_id == task.department_id
                and resource.resource_type in {"EQUIPMENT", "VEHICLE"}
                and equipment in (resource.skills or [])
                for resource in resources
            ), f"{task.task_code} requires unknown equipment {equipment}"
        assert department_code in {"ENG", "TRD", "SNT"}


@pytest.mark.parametrize(
    ("scenario_name", "min_scheduled", "max_scheduled"),
    [
        ("normal_operations", 15, 23),
        ("train_delay_disruption", 12, 23),
        ("resource_shortage", 8, 17),
        ("peak_traffic", 12, 23),
        ("cross_department_shared_block", 15, 23),
    ],
)
def test_seeded_scenario_packs_produce_valid_explainable_schedules(
    seeded_scheduling_session, scenario_name, min_scheduled, max_scheduled
):
    session = seeded_scheduling_session
    corridor = seeded_scheduling_session.query(Corridor).first()
    planning_start = datetime.now(UTC).replace(
        hour=0, minute=0, second=0, microsecond=0
    )
    problem = load_scheduling_problem(
        seeded_scheduling_session,
        str(corridor.id),
        planning_start,
        planning_start + timedelta(days=1),
        scenario_name=scenario_name,
    )
    scenario = (
        session.query(SimulationScenario)
        .filter(SimulationScenario.name == scenario_name)
        .one()
    )
    result = OrtoolsScheduler().solve(
        problem,
        time_limit_seconds=10 if scenario_name == "normal_operations" else 4,
        random_seed=scenario.seed,
    )
    explained = ConflictExplainer().explain(result.validation, result, problem)
    unassigned_reasons = explained["unassigned_reasons"]
    print(
        f"scenario={scenario_name} solve_time_ms={result.solve_time_ms} "
        f"status={result.solver_status} "
        f"scheduled={len(result.assignments)} "
        f"unassigned={len(result.unassigned_task_ids)}"
    )
    assert problem.tasks
    assert problem.occupancies
    assert result.solver_status in {"OPTIMAL", "FEASIBLE"}
    assert min_scheduled <= len(result.assignments) <= max_scheduled
    assert (
        ScheduleValidator()
        .validate(problem, result.assignments)
        .as_dict()["hard_constraint_violations"]
        == 0
    )
    assert result.is_valid
    assert len(unassigned_reasons) == len(result.unassigned_task_ids)
    assert all(item["reason_code"] for item in unassigned_reasons)

    seeded_rows = {
        str(task.id): task
        for task in session.query(MaintenanceTask)
        .filter(MaintenanceTask.task_code.like("TSK-2026-%"))
        .all()
    }
    duration_limited_id = next(
        task_id
        for task_id, task in seeded_rows.items()
        if task.title == "Ballast Cleaning Machine Run"
    )
    limited_reason = next(
        item for item in unassigned_reasons if item["task_id"] == duration_limited_id
    )
    assert limited_reason["reason_code"] == "DURATION_EXCEEDS_WINDOW"
    assert duration_limited_id not in {item.task_id for item in result.assignments}

    if scenario_name == "resource_shortage":
        assert any(
            seeded_rows[item["task_id"]].severity in {"HIGH", "CRITICAL"}
            and "RESOURCE_UNAVAILABLE" in item["candidate_causes"]
            for item in unassigned_reasons
        )

    if scenario_name in {"normal_operations", "cross_department_shared_block"}:
        department_codes = {
            str(department.id): department.code
            for department in session.query(Department).all()
        }
        shared_task_ids = {
            str(task.id)
            for task in seeded_rows.values()
            if task.task_code in {"TSK-2026-100", "TSK-2026-101"}
        }
        shared_assignments = [
            assignment
            for assignment in result.assignments
            if assignment.task_id in shared_task_ids
        ]
        assert len(shared_assignments) == 2
        first, second = shared_assignments
        assert first.section_id == second.section_id
        assert first.starts_at < second.ends_at
        assert second.starts_at < first.ends_at
        assert (
            seeded_rows[first.task_id].compatible_group_key
            == seeded_rows[second.task_id].compatible_group_key
        )
        assert {
            department_codes[str(seeded_rows[first.task_id].department_id)],
            department_codes[str(seeded_rows[second.task_id].department_id)],
        } == {"ENG", "TRD"}

    if scenario_name == "cross_department_shared_block":
        department_ids = {
            department.code: str(department.id)
            for department in session.query(Department).all()
        }
        assert problem.compatible_department_pairs == {
            tuple(sorted((department_ids["ENG"], department_ids["TRD"])))
        }

    if scenario_name == "train_delay_disruption":
        normal_problem = load_scheduling_problem(
            session,
            str(corridor.id),
            planning_start,
            planning_start + timedelta(days=1),
            scenario_name="normal_operations",
        )
        normal_result = OrtoolsScheduler().solve(
            normal_problem, time_limit_seconds=4, random_seed=42
        )
        assert problem.occupancies != normal_problem.occupancies
        assert sum(
            (window.ends_at - window.starts_at).total_seconds()
            for window in problem.candidate_windows
        ) < sum(
            (window.ends_at - window.starts_at).total_seconds()
            for window in normal_problem.candidate_windows
        )
        assert result.assignments != normal_result.assignments

    if scenario_name == "normal_operations":
        department_codes = {
            str(department.id): department.code
            for department in session.query(Department).all()
        }
        resource_codes = {
            str(resource.id): resource.resource_code
            for resource in session.query(Resource).all()
        }
        print(
            "NORMAL_OPERATIONS_SCHEDULE task | section | start | end | resources | department"
        )
        for assignment in result.assignments:
            row = seeded_rows[assignment.task_id]
            section = session.get(RailwaySection, assignment.section_id)
            print(
                f"{row.task_code} | {section.section_code} | "
                f"{assignment.starts_at.isoformat()} | {assignment.ends_at.isoformat()} | "
                f"{','.join(resource_codes[item] for item in assignment.resource_ids)} | "
                f"{department_codes[str(row.department_id)]}"
            )
        print("NORMAL_OPERATIONS_UNASSIGNED task | reason")
        for item in unassigned_reasons:
            row = seeded_rows[item["task_id"]]
            print(f"{row.task_code} | {item['reason_code']}")


def test_seed_keeps_live_operations_train_rows_stable(seeded_scheduling_session):
    runs = (
        seeded_scheduling_session.query(TrainRun)
        .join(Train)
        .filter(Train.is_simulated.is_(True))
        .order_by(TrainRun.scheduled_start_at)
        .all()
    )
    assert len(runs) == 10
    assert all(
        later.scheduled_start_at - earlier.scheduled_start_at == timedelta(minutes=5)
        for earlier, later in zip(runs, runs[1:])
    )
