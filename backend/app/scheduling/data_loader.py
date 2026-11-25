"""Load SIMULATED seed rows for constraints, not Indian Railways rules."""

from __future__ import annotations

from datetime import datetime, timedelta
from time import perf_counter

from sqlalchemy.orm import Session

from app.connectors.simulated.forecast_sim import SimulatedForecastAdapter
from app.models.entities import (
    Asset,
    Department,
    MaintenanceTask,
    PriorityResult,
    RailwaySection,
    Resource,
    ResourceAvailability,
    Route,
    RouteEdge,
    SimulationScenario,
    Train,
    TrainRun,
)
from app.scheduling.candidate_window_service import generate_candidate_windows
from app.scheduling.resource_availability_service import build_availability_map
from app.scheduling.traffic_occupancy_service import build_occupancy_intervals
from app.scheduling.types import (
    DEFAULT_MIN_WINDOW_MINUTES,
    DEFAULT_SAFETY_BUFFER_MINUTES,
    ResourceAvailabilityInput,
    ResourceInput,
    RouteEdgeInput,
    SchedulingProblem,
    TaskInput,
    TrainRunInput,
)

_SEVERITY_SCORE = {"LOW": 25.0, "MEDIUM": 50.0, "HIGH": 75.0, "CRITICAL": 90.0}


def load_scheduling_problem(
    db: Session,
    corridor_id: str,
    planning_start_at: datetime,
    planning_end_at: datetime,
    *,
    as_of: datetime | None = None,
    safety_buffer_minutes: int = DEFAULT_SAFETY_BUFFER_MINUTES,
    min_window_minutes: int = DEFAULT_MIN_WINDOW_MINUTES,
    compatible_department_pairs: frozenset[tuple[str, str]] | None = None,
    scenario_name: str | None = None,
    repeat_daily_schedule: bool = False,
    task_ids: tuple[str, ...] | None = None,
    timings_ms: dict[str, int] | None = None,
) -> SchedulingProblem:
    """Load simulated demo rows and delegate pure calculations to services."""
    scenario_config = {}
    scenario_row = None
    if scenario_name is not None:
        scenario_row = (
            db.query(SimulationScenario)
            .filter(SimulationScenario.name == scenario_name)
            .one_or_none()
        )
        if scenario_row is None:
            raise ValueError(f"Unknown scheduling scenario pack: {scenario_name}")
        scenario_config = scenario_row.scenario_config or {}
    elif repeat_daily_schedule:
        scenario_row = (
            db.query(SimulationScenario)
            .filter(SimulationScenario.is_active.is_(True))
            .order_by(SimulationScenario.created_at.desc())
            .first()
        )

    delay_overrides = scenario_config.get("train_delay_overrides", {})
    if not isinstance(delay_overrides, dict) or any(
        type(minutes) is not int or minutes < 0 for minutes in delay_overrides.values()
    ):
        raise ValueError(
            "Scenario train_delay_overrides must map train numbers to non-negative integer minutes"
        )
    unavailable_resource_codes = scenario_config.get("unavailable_resource_codes", [])
    if not isinstance(unavailable_resource_codes, list) or any(
        not isinstance(code, str) for code in unavailable_resource_codes
    ):
        raise ValueError(
            "Scenario unavailable_resource_codes must be a list of resource codes"
        )
    travel_time_multiplier = scenario_config.get("travel_time_multiplier", 1.0)
    if type(travel_time_multiplier) not in (int, float) or travel_time_multiplier <= 0:
        raise ValueError("Scenario travel_time_multiplier must be positive")

    sections = (
        db.query(RailwaySection)
        .filter(RailwaySection.corridor_id == corridor_id)
        .order_by(RailwaySection.section_code)
        .all()
    )
    section_ids = {str(section.id) for section in sections}
    section_codes_by_id = {str(section.id): section.section_code for section in sections}
    routes = (
        db.query(Route)
        .filter(Route.corridor_id == corridor_id)
        .order_by(Route.code)
        .all()
    )
    route_ids = [route.id for route in routes]
    route_edges = (
        db.query(RouteEdge)
        .join(Route, Route.id == RouteEdge.route_id)
        .filter(
            RouteEdge.route_id.in_(route_ids),
            RouteEdge.section_id.is_not(None),
        )
        .order_by(Route.code, RouteEdge.sequence_no)
        .all()
        if route_ids
        else []
    )
    edges_by_route: dict[str, list[RouteEdgeInput]] = {}
    section_ids_with_route_edges: set[str] = set()
    for edge in route_edges:
        section_id = str(edge.section_id)
        edges_by_route.setdefault(str(edge.route_id), []).append(
            RouteEdgeInput(section_id=section_id, length_m=float(edge.length_m))
        )
        section_ids_with_route_edges.add(section_id)

    run_rows = (
        db.query(TrainRun)
        .join(Train, Train.id == TrainRun.train_id)
        .join(Route, Route.id == TrainRun.route_id)
        .filter(
            TrainRun.route_id.in_(route_ids),
            TrainRun.status != "CANCELLED",
            TrainRun.scheduled_start_at <= planning_end_at,
        )
        .order_by(
            TrainRun.scheduled_start_at,
            Train.train_number,
            Route.code,
            TrainRun.service_date,
        )
        .all()
        if route_ids
        else []
    )
    train_numbers = {
        run.train.train_number for run in run_rows if run.train is not None
    }
    unknown_train_numbers = set(delay_overrides) - train_numbers
    if unknown_train_numbers:
        raise ValueError(
            "Scenario train_delay_overrides reference unknown train numbers: "
            + ", ".join(sorted(unknown_train_numbers))
        )
    base_service_date = planning_start_at.date()
    train_runs = []
    forecast_adapter = SimulatedForecastAdapter(db)
    for run in run_rows:
        route_edges_for_run = tuple(edges_by_route.get(str(run.route_id), ()))
        if not route_edges_for_run:
            continue
        train_type = run.train.train_type if run.train else "DEMO"
        train_number = run.train.train_number if run.train else None
        duration = run.scheduled_end_at - run.scheduled_start_at
        forecast_delay = forecast_adapter.fetch_delay_forecast(
            str(run.id), corridor_id
        ).forecast_delay_minutes
        delay_minutes = delay_overrides.get(train_number, forecast_delay)
        run_input = TrainRunInput(
            train_run_id=str(run.id),
            scheduled_start_at=run.scheduled_start_at,
            scheduled_end_at=run.scheduled_start_at + duration * travel_time_multiplier,
            route_edges=route_edges_for_run,
            simulated_delay_minutes=delay_minutes,
            # SIMULATED train-type proxy used only for the disruption objective.
            high_impact=train_type in {"EXPRESS", "GOODS"},
            train_number=train_number,
        )
        if repeat_daily_schedule:
            target_date = planning_start_at.date()
            while (
                datetime.combine(
                    target_date, datetime.min.time(), planning_start_at.tzinfo
                )
                < planning_end_at
            ):
                date_offset = target_date - base_service_date
                train_runs.append(
                    TrainRunInput(
                        train_run_id=f"{run.id}:{target_date.isoformat()}",
                        scheduled_start_at=run_input.scheduled_start_at + date_offset,
                        scheduled_end_at=run_input.scheduled_end_at + date_offset,
                        route_edges=run_input.route_edges,
                        simulated_delay_minutes=run_input.simulated_delay_minutes,
                        high_impact=run_input.high_impact,
                        train_number=run_input.train_number,
                    )
                )
                target_date += timedelta(days=1)
        else:
            train_runs.append(run_input)

    occupancy_started = perf_counter()
    occupancies = build_occupancy_intervals(
        train_runs,
        planning_start_at,
        planning_end_at,
        safety_buffer_minutes,
    )
    train_numbers_by_run_id = {
        item.train_run_id: item.train_number or ""
        for item in train_runs
    }
    occupancies = tuple(
        sorted(
            occupancies,
            key=lambda item: (
                section_codes_by_id[item.section_id],
                item.starts_at,
                item.ends_at,
                train_numbers_by_run_id.get(item.train_run_id, ""),
            ),
        )
    )
    raw_train_runs = tuple(train_runs)
    if timings_ms is not None:
        timings_ms["occupancy_generation_ms"] = round(
            (perf_counter() - occupancy_started) * 1000
        )
    windows_started = perf_counter()
    candidate_windows = generate_candidate_windows(
        section_ids,
        planning_start_at,
        planning_end_at,
        occupancies,
        safety_buffer_minutes,
        min_window_minutes,
    )
    candidate_windows = tuple(
        sorted(
            candidate_windows,
            key=lambda item: (
                section_codes_by_id[item.section_id],
                item.starts_at,
                item.ends_at,
            ),
        )
    )
    if timings_ms is not None:
        timings_ms["window_generation_ms"] = round(
            (perf_counter() - windows_started) * 1000
        )

    task_query = db.query(MaintenanceTask).filter(
        MaintenanceTask.section_id.in_(section_ids),
        MaintenanceTask.status.in_(("OPEN", "ASSESSED")),
    )
    if task_ids is not None:
        task_query = task_query.filter(MaintenanceTask.id.in_(task_ids))
    task_rows = (
        task_query.order_by(MaintenanceTask.task_code).all() if section_ids else []
    )
    task_ids = [task.id for task in task_rows]
    assets_by_id = (
        {
            str(asset.id): asset
            for asset in db.query(Asset)
            .filter(Asset.id.in_([task.asset_id for task in task_rows]))
            .all()
        }
        if task_rows
        else {}
    )
    priority_rows = (
        db.query(PriorityResult)
        .filter(PriorityResult.task_id.in_(task_ids))
        .order_by(PriorityResult.created_at.desc())
        .all()
        if task_ids
        else []
    )
    priority_by_task = {}
    for result in priority_rows:
        priority_by_task.setdefault(
            str(result.task_id),
            (float(result.score), result.priority_band),
        )

    scoring_time = as_of or planning_start_at
    tasks = tuple(
        TaskInput(
            task_id=str(task.id),
            section_id=str(task.section_id),
            department_id=str(task.department_id),
            duration_minutes=task.estimated_duration_minutes,
            priority_score=priority_by_task.get(
                str(task.id),
                (
                    _SEVERITY_SCORE.get(task.severity, 50.0),
                    task.severity,
                ),
            )[0],
            priority_band=priority_by_task.get(
                str(task.id),
                (
                    _SEVERITY_SCORE.get(task.severity, 50.0),
                    task.severity,
                ),
            )[1],
            is_overdue=bool(task.due_at and task.due_at < scoring_time),
            required_skills=tuple(task.required_skills or ()),
            required_equipment=tuple(task.required_equipment or ()),
            compatible_group_key=task.compatible_group_key,
            earliest_start_at=task.earliest_start_at,
            latest_finish_at=task.latest_finish_at,
            asset_section_id=(
                str(assets_by_id[str(task.asset_id)].section_id)
                if str(task.asset_id) in assets_by_id
                else None
            ),
            due_at=task.due_at,
            reported_at=task.reported_at,
            task_code=task.task_code,
            asset_id=str(task.asset_id),
        )
        for task in task_rows
    )

    resource_rows = db.query(Resource).order_by(Resource.resource_code).all()
    resource_codes = {resource.resource_code for resource in resource_rows}
    unknown_resource_codes = set(unavailable_resource_codes) - resource_codes
    if unknown_resource_codes:
        raise ValueError(
            "Scenario unavailable_resource_codes reference unknown resources: "
            + ", ".join(sorted(unknown_resource_codes))
        )
    resources = tuple(
        ResourceInput(
            resource_id=str(resource.id),
            department_id=str(resource.department_id),
            resource_type=resource.resource_type,
            capacity=resource.capacity,
            skills=tuple(resource.skills or ()),
            is_available=(
                resource.is_available
                and resource.resource_code not in unavailable_resource_codes
            ),
        )
        for resource in resource_rows
    )
    resource_ids = [resource.id for resource in resource_rows]
    availability_rows = (
        db.query(ResourceAvailability)
        .join(Resource, Resource.id == ResourceAvailability.resource_id)
        .filter(ResourceAvailability.resource_id.in_(resource_ids))
        .order_by(
            Resource.resource_code,
            ResourceAvailability.available_from,
            ResourceAvailability.available_to,
            ResourceAvailability.availability_status,
        )
        .all()
        if resource_ids
        else []
    )
    raw_availability_records = tuple(
        ResourceAvailabilityInput(
            resource_id=str(item.resource_id),
            starts_at=item.available_from,
            ends_at=item.available_to,
            status=item.availability_status,
        )
        for item in availability_rows
    )
    if repeat_daily_schedule:
        daily_availability_records = []
        target_date = planning_start_at.date()
        while (
            datetime.combine(target_date, datetime.min.time(), planning_start_at.tzinfo)
            < planning_end_at
        ):
            date_offset = target_date - base_service_date
            daily_availability_records.extend(
                ResourceAvailabilityInput(
                    resource_id=item.resource_id,
                    starts_at=item.starts_at + date_offset,
                    ends_at=item.ends_at + date_offset,
                    status=item.status,
                )
                for item in raw_availability_records
            )
            target_date += timedelta(days=1)
        availability_records = tuple(daily_availability_records)
    else:
        availability_records = raw_availability_records
    availability_map = build_availability_map(
        resources,
        availability_records,
        planning_start_at,
        planning_end_at,
    )
    resource_codes_by_id = {
        str(resource.id): resource.resource_code for resource in resource_rows
    }
    normalized_availability = tuple(
        sorted(
            (
                interval
                for intervals in availability_map.values()
                for interval in intervals
            ),
            key=lambda item: (
                resource_codes_by_id[item.resource_id],
                item.starts_at,
                item.ends_at,
            ),
        )
    )

    if compatible_department_pairs is None:
        department_ids_by_code = {
            department.code: str(department.id)
            for department in db.query(Department).order_by(Department.code).all()
        }
        configured_pairs = scenario_config.get("compatible_department_pairs", [])
        if not isinstance(configured_pairs, list):
            raise ValueError("Scenario compatible_department_pairs must be a list")
        try:
            compatible_pairs = frozenset(
                tuple(
                    sorted(
                        (department_ids_by_code[first], department_ids_by_code[second])
                    )
                )
                for first, second in configured_pairs
            )
        except (KeyError, TypeError, ValueError) as error:
            raise ValueError(
                "Scenario compatibility pairs must reference known department codes"
            ) from error
    else:
        compatible_pairs = compatible_department_pairs

    return SchedulingProblem(
        planning_start_at=planning_start_at,
        planning_end_at=planning_end_at,
        tasks=tasks,
        candidate_windows=tuple(candidate_windows),
        occupancies=tuple(occupancies),
        resources=resources,
        resource_availability=normalized_availability,
        compatible_department_pairs=compatible_pairs,
        missing_traffic_section_ids=frozenset(
            section_ids - section_ids_with_route_edges
        ),
        safety_buffer_minutes=safety_buffer_minutes,
        section_ids=frozenset(section_ids),
        min_window_minutes=min_window_minutes,
        raw_train_runs=raw_train_runs,
    )
