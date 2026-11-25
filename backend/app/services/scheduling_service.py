"""Persistence and orchestration for SIMPLIFIED DEMO scheduling constraints."""

from __future__ import annotations

import json
import uuid
from collections import defaultdict
from copy import deepcopy
from dataclasses import asdict, replace
from datetime import date, datetime, time, timedelta
from importlib.metadata import PackageNotFoundError, version
from time import monotonic
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session, joinedload

from app.core.config import settings
from app.ml.features import extract_features
from app.ml.rules import score_task
from app.models.base import utc_now
from app.models.entities import (
    Asset,
    AuditLog,
    Corridor,
    MaintenanceBlock,
    MaintenanceTask,
    PriorityResult,
    RailwaySection,
    ScheduleAssignment,
    ScheduleRun,
    SchedulingConflict,
    SimulationScenario,
)
from app.scheduling.candidate_window_service import generate_candidate_windows
from app.scheduling.conflict_explainer import ConflictExplainer
from app.scheduling.data_loader import load_scheduling_problem
from app.scheduling.metrics import calculate_schedule_metrics
from app.scheduling.ortools_scheduler import OrtoolsScheduler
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
    SchedulerResult,
    SchedulingProblem,
    TaskInput,
    TrainRunInput,
    ValidationResult,
)
from app.schemas.schemas import ScheduleRunRequest, WhatIfRequest
from app.services.priority_service import PriorityService

DEMO_DISCLAIMER = "Proposed demo schedule — requires authorised operational review."
_CATEGORY_FOR_MISSING_TRAFFIC = "Missing route/traffic data"


class SchedulingServiceError(Exception):
    def __init__(
        self,
        status_code: int,
        code: str,
        message: str,
        details: list[str] | None = None,
    ) -> None:
        super().__init__(message)
        self.status_code = status_code
        self.code = code
        self.message = message
        self.details = details or []


def _jsonable(value: Any) -> Any:
    if isinstance(value, (datetime, date)):
        return value.isoformat()
    if isinstance(value, uuid.UUID):
        return str(value)
    if hasattr(value, "__dataclass_fields__"):
        return {key: _jsonable(item) for key, item in asdict(value).items()}
    if isinstance(value, dict):
        return {str(key): _jsonable(item) for key, item in value.items()}
    if isinstance(value, (set, frozenset)):
        return [_jsonable(item) for item in sorted(value, key=str)]
    if isinstance(value, (list, tuple)):
        return [_jsonable(item) for item in value]
    return value


def _parse_datetime(value: str | datetime | None) -> datetime | None:
    if value is None or isinstance(value, datetime):
        return value
    return datetime.fromisoformat(value)


def _publish_alerts(alerts: list[dict[str, Any]]) -> None:
    if not alerts:
        return
    from app.websocket.operations import manager

    for alert in alerts:
        manager.publish_alert(alert)


def problem_from_snapshot(snapshot: dict[str, Any]) -> SchedulingProblem:
    """Rebuild the exact saved validator inputs, without reading live task data."""
    data = snapshot["problem"]
    tasks = tuple(
        TaskInput(
            task_id=item["task_id"],
            section_id=item["section_id"],
            department_id=item["department_id"],
            duration_minutes=item["duration_minutes"],
            priority_score=item["priority_score"],
            priority_band=item["priority_band"],
            is_overdue=item["is_overdue"],
            required_skills=tuple(item["required_skills"]),
            required_equipment=tuple(item["required_equipment"]),
            compatible_group_key=item["compatible_group_key"],
            earliest_start_at=_parse_datetime(item["earliest_start_at"]),
            latest_finish_at=_parse_datetime(item["latest_finish_at"]),
            asset_section_id=item["asset_section_id"],
            due_at=_parse_datetime(item.get("due_at")),
            reported_at=_parse_datetime(item.get("reported_at")),
            task_code=item.get("task_code", ""),
            asset_id=item.get("asset_id"),
        )
        for item in data["tasks"]
    )
    windows = tuple(
        CandidateWindow(
            window_id=item["window_id"],
            section_id=item["section_id"],
            starts_at=_parse_datetime(item["starts_at"]),
            ends_at=_parse_datetime(item["ends_at"]),
            disruption_cost=item["disruption_cost"],
            nearby_high_impact_train_ids=tuple(item["nearby_high_impact_train_ids"]),
        )
        for item in data["candidate_windows"]
    )
    occupancies = tuple(
        OccupancyInterval(
            section_id=item["section_id"],
            starts_at=_parse_datetime(item["starts_at"]),
            ends_at=_parse_datetime(item["ends_at"]),
            train_run_id=item["train_run_id"],
            high_impact=item["high_impact"],
        )
        for item in data["occupancies"]
    )
    resources = tuple(
        ResourceInput(
            resource_id=item["resource_id"],
            department_id=item["department_id"],
            resource_type=item["resource_type"],
            capacity=item["capacity"],
            skills=tuple(item["skills"]),
            is_available=item["is_available"],
        )
        for item in data["resources"]
    )
    availability = tuple(
        ResourceAvailabilityInput(
            resource_id=item["resource_id"],
            starts_at=_parse_datetime(item["starts_at"]),
            ends_at=_parse_datetime(item["ends_at"]),
            status=item["status"],
        )
        for item in data["resource_availability"]
    )
    raw_train_runs = tuple(
        TrainRunInput(
            train_run_id=item["train_run_id"],
            scheduled_start_at=_parse_datetime(item["scheduled_start_at"]),
            scheduled_end_at=_parse_datetime(item["scheduled_end_at"]),
            route_edges=tuple(
                RouteEdgeInput(
                    section_id=edge["section_id"],
                    length_m=edge["length_m"],
                )
                for edge in item["route_edges"]
            ),
            simulated_delay_minutes=item.get("simulated_delay_minutes", 0),
            speed_kmph=item.get("speed_kmph"),
            high_impact=item.get("high_impact", False),
            train_number=item.get("train_number"),
        )
        for item in data.get("raw_train_runs", [])
    )
    weights = ObjectiveWeights(**data["objective_weights"])
    return SchedulingProblem(
        planning_start_at=_parse_datetime(data["planning_start_at"]),
        planning_end_at=_parse_datetime(data["planning_end_at"]),
        tasks=tasks,
        candidate_windows=windows,
        occupancies=occupancies,
        resources=resources,
        resource_availability=availability,
        compatible_department_pairs=frozenset(
            tuple(pair) for pair in data["compatible_department_pairs"]
        ),
        required_task_ids=frozenset(data["required_task_ids"]),
        missing_traffic_section_ids=frozenset(data["missing_traffic_section_ids"]),
        safety_buffer_minutes=data["safety_buffer_minutes"],
        objective_weights=weights,
        section_ids=frozenset(
            data.get(
                "section_ids",
                [item.section_id for item in (*tasks, *windows, *occupancies)],
            )
        ),
        min_window_minutes=data.get("min_window_minutes", 30),
        raw_train_runs=raw_train_runs,
    )


class SchedulingService:
    """Run the solver synchronously behind an API-independent service seam."""

    def __init__(self, db: Session, scheduler: OrtoolsScheduler | None = None) -> None:
        self.db = db
        self.scheduler = scheduler or OrtoolsScheduler()

    def create_run(
        self,
        request: ScheduleRunRequest,
        actor_id: uuid.UUID,
        *,
        run_name: str | None = None,
        solver_name: str = "CP-SAT",
        data_source_type: str = "MIXED",
        audit_action: str = "SCHEDULE_RUN_CREATED",
        parent_run_id: uuid.UUID | None = None,
    ) -> dict:
        total_started = monotonic()
        timings_ms: dict[str, int] = {}
        created_alerts: list[dict[str, Any]] = []
        if self.db.in_transaction():
            self.db.rollback()
        with self.db.begin():
            corridor = self.db.get(Corridor, request.corridor_id)
            if corridor is None:
                raise SchedulingServiceError(404, "NOT_FOUND", "Corridor not found")

            scenario = self._scenario(request.scenario_id)
            effective_limit = min(
                request.time_limit_seconds or settings.scheduler_time_limit_seconds,
                settings.scheduler_max_time_limit_seconds,
            )
            solver_budget = max(0.01, effective_limit * 0.75)
            input_started = monotonic()
            window_count_problem = load_scheduling_problem(
                self.db,
                str(corridor.id),
                request.planning_start_at,
                request.planning_end_at,
                as_of=scenario.simulation_start_at,
                scenario_name=scenario.name,
                repeat_daily_schedule=request.planning_horizon != "DAY",
                task_ids=tuple(str(item) for item in request.task_ids)
                if request.task_ids
                else None,
                timings_ms=timings_ms,
            )
            input_load_total_ms = round((monotonic() - input_started) * 1000)
            timings_ms["input_load_ms"] = max(
                0,
                input_load_total_ms
                - timings_ms.get("occupancy_generation_ms", 0)
                - timings_ms.get("window_generation_ms", 0),
            )
            if request.task_ids:
                loaded_ids = {task.task_id for task in window_count_problem.tasks}
                missing = sorted(set(map(str, request.task_ids)) - loaded_ids)
                if missing:
                    raise SchedulingServiceError(
                        404,
                        "TASKS_NOT_FOUND",
                        "One or more selected tasks are missing, ineligible, or outside this corridor",
                        missing,
                    )

            priority_started = monotonic()
            task_rows = self._task_rows(window_count_problem)
            priorities = self._priority_values(
                task_rows,
                window_count_problem,
                scenario.simulation_start_at,
            )
            problem = replace(
                window_count_problem,
                tasks=tuple(
                    replace(
                        task,
                        priority_score=priorities[task.task_id]["score"],
                        priority_band=priorities[task.task_id]["priority_band"],
                    )
                    for task in window_count_problem.tasks
                ),
            )
            priority_sources = {
                task_id: {
                    "score": item["score"],
                    "priority_band": item["priority_band"],
                    "source": item["source"],
                    "model_version": item["model_version"],
                }
                for task_id, item in priorities.items()
            }
            timings_ms["priority_preparation_ms"] = round(
                (monotonic() - priority_started) * 1000
            )

            weights = self._objective_weights(request.objective_weights)
            problem = replace(problem, objective_weights=weights)
            candidate_pairs = self._candidate_pairs(problem)
            solver_mode = "SINGLE_MODEL"
            if candidate_pairs > settings.max_candidate_pairs:
                if request.planning_horizon == "DAY":
                    raise SchedulingServiceError(
                        400,
                        "HORIZON_TOO_LARGE",
                        "A single DAY exceeds the configured candidate-pair limit",
                    )
                if (
                    self._largest_daily_pair_count(problem)
                    > settings.max_candidate_pairs
                ):
                    raise SchedulingServiceError(
                        400,
                        "HORIZON_TOO_LARGE",
                        "A single DAY exceeds the configured candidate-pair limit",
                    )
                solver_mode = "TIME_DECOMPOSED"

            result = (
                self._solve_decomposed(
                    problem,
                    solver_budget,
                    scenario.seed,
                )
                if solver_mode == "TIME_DECOMPOSED"
                else self.scheduler.solve(
                    problem,
                    time_limit_seconds=solver_budget,
                    max_time_limit_seconds=settings.scheduler_max_time_limit_seconds,
                    random_seed=scenario.seed,
                )
            )
            timings_ms["model_build_ms"] = result.model_build_time_ms
            timings_ms["validation_ms"] = result.validation_time_ms
            timings_ms["algorithm_time_ms"] = result.algorithm_time_ms
            raw_status = result.solver_status
            persisted_status = self._persisted_status(result)
            validation_status = (
                "VALID"
                if result.is_valid
                else "INVALID"
                if result.validation.violations or raw_status == "MODEL_INVALID"
                else "NOT_RUN"
            )
            solver_version = (
                self._solver_version() if solver_name == "CP-SAT" else "not-applicable"
            )
            configuration = {
                "objective_weights": _jsonable(weights),
                "requested_time_limit_seconds": request.time_limit_seconds,
                "effective_time_limit_seconds": effective_limit,
                "solver_budget_seconds": round(solver_budget, 3),
                "planning_horizon": request.planning_horizon,
                "seed": scenario.seed,
                "solver_name": solver_name,
                "solver_version": solver_version,
                "candidate_pair_limit": settings.max_candidate_pairs,
                "candidate_pairs": candidate_pairs,
                "solver_mode": solver_mode,
                "time_budget_policy": (
                    "75% of the capped request limit; shared across chronological "
                    "time chunks when decomposed"
                ),
                "timings_ms": timings_ms,
                "algorithm_time_ms": result.algorithm_time_ms,
            }
            problem_snapshot = _jsonable(problem)
            asset_rows = (
                self.db.execute(
                    select(Asset)
                    .join(RailwaySection, Asset.section_id == RailwaySection.id)
                    .options(joinedload(Asset.section))
                    .where(RailwaySection.corridor_id == corridor.id)
                )
                .scalars()
                .all()
            )
            snapshot = {
                "problem": problem_snapshot,
                "assets": [
                    {
                        "asset_id": str(asset.id),
                        "section_id": str(asset.section_id),
                        "status": asset.section.status,
                        "condition_score": (
                            float(asset.condition_score)
                            if asset.condition_score is not None
                            else None
                        ),
                        "data_source_type": asset.data_source_type,
                    }
                    for asset in asset_rows
                ],
                "priorities": priority_sources,
                "scenario": {
                    "id": str(scenario.id),
                    "name": scenario.name,
                    "seed": scenario.seed,
                    "simulation_start_at": scenario.simulation_start_at.isoformat(),
                    "scenario_config": scenario.scenario_config or {},
                    "data_source_type": "SIMULATED",
                },
                "task_alert_context": {
                    task_id: {
                        "task_code": task_rows[task_id].task_code,
                        "severity": task_rows[task_id].severity,
                        "urgency": task_rows[task_id].urgency,
                        "status": task_rows[task_id].status,
                        "due_at": (
                            task_rows[task_id].due_at.isoformat()
                            if task_rows[task_id].due_at
                            else None
                        ),
                    }
                    for task_id in task_rows
                },
                "solver_status_raw": raw_status,
                "solver_result": result.as_dict(),
                "provenance": {
                    "tasks": "SIMULATED or MANUAL_DEMO, from persisted task rows",
                    "repeated_timetable": request.planning_horizon != "DAY",
                    "timetable_repetition": (
                        "SIMULATED/DERIVED"
                        if request.planning_horizon != "DAY"
                        else None
                    ),
                    "forecast_adapter": "SIMULATED",
                    "windows_and_occupancy": "DERIVED",
                },
            }
            run, response = self._persist_run_records(
                problem=problem,
                result=result,
                snapshot=snapshot,
                configuration=configuration,
                corridor_id=corridor.id,
                parent_run_id=parent_run_id,
                planning_start_at=request.planning_start_at,
                planning_end_at=request.planning_end_at,
                planning_horizon=request.planning_horizon,
                actor_id=actor_id,
                run_name=run_name
                or f"{scenario.name} {request.planning_horizon} schedule",
                solver_name=solver_name,
                solver_version=solver_version,
                data_source_type=data_source_type,
                audit_action=audit_action,
                persisted_status=persisted_status,
                validation_status=validation_status,
            )
            run_id = run.id
            from app.services.alert_service import AlertService

            created_alerts = AlertService(self.db).evaluate_run(run_id)
        self._record_total_time(run_id, total_started, timings_ms, response)
        _publish_alerts(created_alerts)
        return response

    def _persist_run_records(
        self,
        *,
        problem: SchedulingProblem,
        result: SchedulerResult,
        snapshot: dict[str, Any],
        configuration: dict[str, Any],
        corridor_id: uuid.UUID,
        parent_run_id: uuid.UUID | None,
        planning_start_at: datetime,
        planning_end_at: datetime,
        planning_horizon: str,
        actor_id: uuid.UUID,
        run_name: str,
        solver_name: str,
        solver_version: str,
        data_source_type: str,
        audit_action: str,
        persisted_status: str | None = None,
        validation_status: str | None = None,
    ) -> tuple[ScheduleRun, dict[str, Any]]:
        persistence_started = monotonic()
        persisted_status = persisted_status or self._persisted_status(result)
        validation_status = validation_status or (
            "VALID"
            if result.is_valid
            else "INVALID"
            if result.validation.violations or result.solver_status == "MODEL_INVALID"
            else "NOT_RUN"
        )
        run = ScheduleRun(
            name=run_name,
            corridor_id=corridor_id,
            parent_run_id=parent_run_id,
            planning_start_at=planning_start_at,
            planning_end_at=planning_end_at,
            status=persisted_status,
            validation_status=validation_status,
            review_status="NONE",
            solver_name=solver_name,
            solver_version=solver_version,
            objective_value=result.objective_value,
            solve_time_ms=result.solve_time_ms,
            data_source_type=data_source_type,
            input_snapshot=snapshot,
            configuration=configuration,
            created_by=actor_id,
        )
        self.db.add(run)
        self.db.flush()
        timeline_snapshot = self._timeline_snapshot(
            problem,
            snapshot.get("timeline", {}).get("sections"),
            run.created_at,
            planning_horizon,
            run.id,
            snapshot.get("priorities", {}),
            snapshot.get("provenance", {}),
        )
        snapshot = {**snapshot, "timeline": timeline_snapshot}
        run.input_snapshot = snapshot

        assignments_by_window: dict[str, list[Assignment]] = defaultdict(list)
        for assignment in result.assignments:
            assignments_by_window[assignment.window_id].append(assignment)
        window_by_id = {
            window.window_id: window for window in problem.candidate_windows
        }
        blocks_by_window: dict[str, MaintenanceBlock] = {}
        for index, (window_id, assigned) in enumerate(
            sorted(assignments_by_window.items()), start=1
        ):
            window = window_by_id[window_id]
            block = MaintenanceBlock(
                block_code=f"SCH-{str(run.id)[:8]}-{index:04d}",
                section_id=uuid.UUID(window.section_id),
                starts_at=min(item.starts_at for item in assigned),
                ends_at=max(item.ends_at for item in assigned),
                block_type="PROPOSED",
                status="PROPOSED",
                source_schedule_run_id=run.id,
                data_source_type="DERIVED",
            )
            self.db.add(block)
            blocks_by_window[window_id] = block
        self.db.flush()

        task_by_id = {task.task_id: task for task in problem.tasks}
        for assignment in result.assignments:
            self.db.add(
                ScheduleAssignment(
                    schedule_run_id=run.id,
                    task_id=uuid.UUID(assignment.task_id),
                    block_id=blocks_by_window[assignment.window_id].id,
                    starts_at=assignment.starts_at,
                    ends_at=assignment.ends_at,
                    assigned_resource_ids=list(assignment.resource_ids),
                    assignment_score=task_by_id[assignment.task_id].priority_score,
                    validation_status=("VALID" if result.is_valid else "INVALID"),
                )
            )

        explanation_started = monotonic()
        explained = ConflictExplainer().explain(
            result.validation,
            result,
            problem,
        )
        configuration.setdefault("timings_ms", {})[
            "addability_checks_ms"
        ] = explained["timings_ms"]["addability_checks_ms"]
        conflict_items = self._conflict_items(explained, problem)
        conflict_persistence_started = monotonic()
        self._persist_conflicts(run.id, conflict_items)
        configuration.setdefault("timings_ms", {})["conflict_explanation_ms"] = round(
            (conflict_persistence_started - explanation_started) * 1000
        )
        configuration.setdefault("timings_ms", {})["conflict_persistence_ms"] = round(
            (monotonic() - conflict_persistence_started) * 1000
        )
        self.db.add(
            AuditLog(
                actor_user_id=actor_id,
                action=audit_action,
                entity_type="ScheduleRun",
                entity_id=run.id,
                before_data=None,
                after_data={
                    "status": persisted_status,
                    "validation_status": validation_status,
                    "scheduled_task_count": len(result.assignments),
                    "unassigned_task_count": len(result.unassigned_task_ids),
                    "planning_horizon": planning_horizon,
                    "data_status": data_source_type,
                },
            )
        )
        self.db.flush()
        timings_ms = configuration.setdefault("timings_ms", {})
        timings_ms["persistence_ms"] = round((monotonic() - persistence_started) * 1000)
        configuration = {**configuration, "timings_ms": timings_ms}
        run.configuration = configuration
        self.db.flush()
        return (
            run,
            self._run_response(run, result=result, conflicts=conflict_items),
        )

    def _record_total_time(
        self,
        run_id: uuid.UUID,
        total_started: float,
        timings_ms: dict[str, int],
        response: dict[str, Any],
    ) -> None:
        total_time_ms = round((monotonic() - total_started) * 1000)
        if self.db.in_transaction():
            self.db.rollback()
        with self.db.begin():
            run = self.db.get(ScheduleRun, run_id)
            if run is None:
                raise SchedulingServiceError(
                    500, "RUN_TIMING_PERSISTENCE_FAILED", "Created run disappeared"
                )
            configuration = dict(run.configuration or {})
            saved_timings = dict(configuration.get("timings_ms", {}))
            saved_timings.update(timings_ms)
            saved_timings["total_time_ms"] = total_time_ms
            configuration["timings_ms"] = saved_timings
            run.configuration = configuration
            run.total_time_ms = total_time_ms
        response["total_time_ms"] = total_time_ms
        response["timings_ms"] = dict(timings_ms)

    def _scenario(self, scenario_id: uuid.UUID | None) -> SimulationScenario:
        if scenario_id is not None:
            scenario = self.db.get(SimulationScenario, scenario_id)
            if scenario is None:
                raise SchedulingServiceError(
                    404, "NOT_FOUND", "Simulation scenario not found"
                )
            return scenario
        scenario = self.db.execute(
            select(SimulationScenario)
            .where(SimulationScenario.is_active.is_(True))
            .order_by(SimulationScenario.created_at.desc())
        ).scalar_one_or_none()
        if scenario is None:
            raise SchedulingServiceError(
                409, "NO_ACTIVE_SCENARIO", "No active simulation scenario"
            )
        return scenario

    def _task_rows(self, problem: SchedulingProblem) -> dict[str, MaintenanceTask]:
        task_ids = [uuid.UUID(task.task_id) for task in problem.tasks]
        if not task_ids:
            return {}
        return {
            str(task.id): task
            for task in self.db.execute(
                select(MaintenanceTask)
                .options(joinedload(MaintenanceTask.asset))
                .where(MaintenanceTask.id.in_(task_ids))
            )
            .scalars()
            .all()
        }

    def _priority_values(
        self,
        task_rows: dict[str, MaintenanceTask],
        problem: SchedulingProblem,
        as_of: datetime,
    ) -> dict[str, dict[str, Any]]:
        task_ids = [uuid.UUID(task_id) for task_id in task_rows]
        latest_rows = (
            self.db.execute(
                select(PriorityResult)
                .where(PriorityResult.task_id.in_(task_ids))
                .order_by(PriorityResult.created_at.desc(), PriorityResult.id.desc())
            )
            .scalars()
            .all()
            if task_ids
            else []
        )
        latest: dict[str, PriorityResult] = {}
        for row in latest_rows:
            latest.setdefault(str(row.task_id), row)
        priority_service = PriorityService(self.db)
        task_inputs = {task.task_id: task for task in problem.tasks}
        results: dict[str, dict[str, Any]] = {}
        for task_id, task in task_rows.items():
            persisted = latest.get(task_id)
            if persisted is not None:
                results[task_id] = {
                    "score": float(persisted.score),
                    "priority_band": persisted.priority_band,
                    "source": "LATEST_PRIORITY_RESULT",
                    "model_version": persisted.model_version,
                }
                continue
            asset = task.asset
            features = extract_features(
                {
                    "severity": task.severity,
                    "urgency": task.urgency,
                    "due_at": task.due_at,
                    "estimated_duration_minutes": task.estimated_duration_minutes,
                },
                {
                    "criticality": asset.criticality,
                    "condition_score": (
                        float(asset.condition_score)
                        if asset.condition_score is not None
                        else None
                    ),
                },
                as_of,
                priority_service.impact_count(task.section_id, as_of),
                settings.priority_overdue_cap_days,
            )
            scored = score_task(features, settings.priority_rule_weights)
            results[task_id] = {
                "score": float(scored["score"]),
                "priority_band": scored["priority_band"],
                "source": "RULE_BASED_ON_DEMAND",
                "model_version": "priority-rules-v1",
                "features": features,
            }
            if task_id not in task_inputs:
                raise SchedulingServiceError(
                    500, "SCHEDULING_INPUT_ERROR", "Task priority input is missing"
                )
        return results

    @staticmethod
    def _objective_weights(requested) -> ObjectiveWeights:
        priority = requested.priority
        overdue_bonus = (
            requested.overdue_bonus
            if requested.overdue_bonus is not None
            else round(priority * 0.1)
        )
        critical_bonus = (
            requested.critical_bonus
            if requested.critical_bonus is not None
            else round(priority * 0.1)
        )
        if overdue_bonus > priority or critical_bonus > priority:
            raise SchedulingServiceError(
                422,
                "VALIDATION_ERROR",
                "Overdue and critical bonus weights cannot exceed priority weight",
            )
        return ObjectiveWeights(
            priority=priority,
            disruption=requested.disruption,
            block_fragmentation=requested.block_fragmentation,
            overdue_bonus=overdue_bonus,
            critical_bonus=critical_bonus,
        )

    @staticmethod
    def _candidate_pairs(problem: SchedulingProblem) -> int:
        return sum(
            1
            for task in problem.tasks
            for window in problem.candidate_windows
            if task.section_id == window.section_id
        )

    @staticmethod
    def _day_chunks(start: datetime, end: datetime) -> list[tuple[datetime, datetime]]:
        chunks = []
        cursor = start
        while cursor < end:
            next_day = datetime.combine(
                cursor.date() + timedelta(days=1),
                time.min,
                cursor.tzinfo,
            )
            chunk_end = min(end, next_day)
            chunks.append((cursor, chunk_end))
            cursor = chunk_end
        return chunks

    def _largest_daily_pair_count(self, problem: SchedulingProblem) -> int:
        largest = 0
        for start, end in self._day_chunks(
            problem.planning_start_at, problem.planning_end_at
        ):
            day_windows = [
                window
                for window in problem.candidate_windows
                if window.starts_at < end and start < window.ends_at
            ]
            pairs = sum(
                1
                for task in problem.tasks
                for window in day_windows
                if task.section_id == window.section_id
            )
            largest = max(largest, pairs)
        return largest

    def _solve_decomposed(
        self,
        problem: SchedulingProblem,
        time_limit_seconds: float,
        random_seed: int,
        stability_reference: tuple[Assignment, ...] = (),
        change_penalty: int = 0,
        solution_hints: tuple[Assignment, ...] | None = None,
    ) -> SchedulerResult:
        chunks = self._day_chunks(problem.planning_start_at, problem.planning_end_at)
        started = monotonic()
        assignments: list[Assignment] = []
        assigned_task_ids: set[str] = set()
        solver_statuses: list[str] = []
        solve_time_ms = 0
        model_build_time_ms = 0
        validation_time_ms = 0
        objective_value = 0
        child_to_parent: dict[str, str] = {}
        for index, (day_start, day_end) in enumerate(chunks):
            remaining_seconds = time_limit_seconds - (monotonic() - started)
            if remaining_seconds <= 0:
                solver_statuses.append("UNKNOWN")
                break
            windows = []
            for window in problem.candidate_windows:
                start = max(window.starts_at, day_start)
                end = min(window.ends_at, day_end)
                if start >= end:
                    continue
                child_id = f"{window.window_id}@{day_start.date().isoformat()}"
                child_to_parent[child_id] = window.window_id
                windows.append(
                    CandidateWindow(
                        window_id=child_id,
                        section_id=window.section_id,
                        starts_at=start,
                        ends_at=end,
                        disruption_cost=window.disruption_cost,
                        nearby_high_impact_train_ids=window.nearby_high_impact_train_ids,
                    )
                )
            if not windows:
                continue
            remaining_tasks = tuple(
                task for task in problem.tasks if task.task_id not in assigned_task_ids
            )
            if not remaining_tasks:
                break
            remaining_task_ids = {task.task_id for task in remaining_tasks}
            day_problem = replace(
                problem,
                planning_start_at=day_start,
                planning_end_at=day_end,
                tasks=remaining_tasks,
                candidate_windows=tuple(windows),
                occupancies=tuple(
                    item
                    for item in problem.occupancies
                    if item.starts_at < day_end and day_start < item.ends_at
                ),
                resource_availability=tuple(
                    item
                    for item in problem.resource_availability
                    if item.starts_at < day_end and day_start < item.ends_at
                ),
                required_task_ids=frozenset(),
            )
            daily_reference = tuple(
                replace(
                    item,
                    window_id=next(
                        (
                            window.window_id
                            for window in windows
                            if child_to_parent[window.window_id] == item.window_id
                            and window.starts_at <= item.starts_at
                            and window.ends_at >= item.ends_at
                        ),
                        item.window_id,
                    ),
                )
                for item in stability_reference
                if item.task_id in remaining_task_ids
            )
            days_left = max(1, len(chunks) - index)
            per_day_limit = max(
                0.01,
                min(
                    remaining_seconds,
                    remaining_seconds / days_left,
                ),
            )
            daily_result = self.scheduler.solve(
                day_problem,
                time_limit_seconds=per_day_limit,
                max_time_limit_seconds=settings.scheduler_max_time_limit_seconds,
                random_seed=random_seed,
                stop_after_first_solution=True,
                stability_reference=daily_reference,
                change_penalty=change_penalty,
                solution_hints=(
                    daily_reference if solution_hints is not None else None
                ),
            )
            solve_time_ms += daily_result.solve_time_ms
            model_build_time_ms += daily_result.model_build_time_ms
            validation_time_ms += daily_result.validation_time_ms
            solver_statuses.append(daily_result.solver_status)
            if daily_result.solver_status == "MODEL_INVALID":
                return SchedulerResult(
                    solver_status="MODEL_INVALID",
                    assignments=(),
                    unassigned_task_ids=tuple(task.task_id for task in problem.tasks),
                    solve_time_ms=solve_time_ms,
                    objective_value=None,
                    validation=ValidationResult(False),
                    model_build_time_ms=model_build_time_ms,
                    validation_time_ms=validation_time_ms,
                )
            if daily_result.solver_status not in {"OPTIMAL", "FEASIBLE"}:
                continue
            objective_value += daily_result.objective_value or 0
            for assignment in daily_result.assignments:
                parent_window_id = child_to_parent[assignment.window_id]
                assignments.append(replace(assignment, window_id=parent_window_id))
                assigned_task_ids.add(assignment.task_id)

        assignments.sort(
            key=lambda item: (item.starts_at, item.section_id, item.task_id)
        )
        unassigned = tuple(
            task.task_id
            for task in problem.tasks
            if task.task_id not in assigned_task_ids
        )
        if "UNKNOWN" in solver_statuses and not assignments:
            status = "UNKNOWN"
        else:
            status = "FEASIBLE"
        validation_started = monotonic()
        validation = ScheduleValidator().validate(problem, assignments)
        validation_time_ms += round((monotonic() - validation_started) * 1000)
        return SchedulerResult(
            solver_status=status,
            assignments=tuple(assignments),
            unassigned_task_ids=unassigned,
            solve_time_ms=solve_time_ms,
            objective_value=objective_value,
            validation=validation,
            model_build_time_ms=model_build_time_ms,
            validation_time_ms=validation_time_ms,
        )

    @staticmethod
    def _persisted_status(result: SchedulerResult) -> str:
        if result.solver_status == "MODEL_INVALID":
            return "FAILED"
        if result.solver_status in {"OPTIMAL", "FEASIBLE"} and not result.is_valid:
            return "FAILED"
        return result.solver_status

    @staticmethod
    def _solver_version() -> str:
        try:
            return version("ortools")
        except PackageNotFoundError:
            return "unknown"

    @staticmethod
    def _conflict_items(
        explained: dict[str, Any],
        problem: SchedulingProblem,
    ) -> list[dict[str, Any]]:
        items = list(explained["conflicts"])
        items.extend(
            {
                **reason,
                "task_ids": reason.get("task_ids")
                or ([reason["task_id"]] if reason.get("task_id") else []),
                "conflict_type": "UNASSIGNED_TASK",
                "severity": "CRITICAL",
                "train_run_ids": [],
                "status": "OPEN",
            }
            for reason in explained["unassigned_reasons"]
        )
        for section_id in sorted(problem.missing_traffic_section_ids):
            items.append(
                {
                    "conflict_type": "MISSING_ROUTE_TRAFFIC",
                    "reason_code": "UNKNOWN",
                    "category": _CATEGORY_FOR_MISSING_TRAFFIC,
                    "severity": "WARNING",
                    "task_ids": [],
                    "train_run_ids": [],
                    "section_id": section_id,
                    "starts_at": None,
                    "ends_at": None,
                    "description": (
                        "SIMPLIFIED DEMO CONSTRAINTS (not Indian Railways rules): "
                        "Route/traffic data is missing for this section."
                    ),
                    "suggested_resolution": (
                        "Heuristic: review the simulated route and traffic inputs."
                    ),
                    "suggestion_type": "HEURISTIC",
                    "status": "OPEN",
                }
            )
        return items

    @staticmethod
    def _conflict_stable_key(item: dict[str, Any] | SchedulingConflict) -> tuple:
        def value(name: str):
            return item.get(name) if isinstance(item, dict) else getattr(item, name)

        return (
            value("conflict_type") or "",
            value("reason_code") or "",
            value("category") or "",
            tuple(sorted(str(item_id) for item_id in (value("task_ids") or []))),
            tuple(sorted(str(run_id) for run_id in (value("train_run_ids") or []))),
            str(value("section_id") or ""),
        )

    def _persist_conflicts(
        self,
        run_id: uuid.UUID,
        items: list[dict[str, Any]],
    ) -> None:
        for item in items:
            section_id = item.get("section_id")
            starts_at = _parse_datetime(item.get("starts_at"))
            ends_at = _parse_datetime(item.get("ends_at"))
            self.db.add(
                SchedulingConflict(
                    schedule_run_id=run_id,
                    conflict_type=item.get("conflict_type", "UNKNOWN"),
                    reason_code=item.get("reason_code", "UNKNOWN"),
                    category=item.get("category", "Missing route/traffic data"),
                    severity=item.get("severity", "WARNING"),
                    task_ids=[str(value) for value in item.get("task_ids", [])],
                    train_run_ids=[
                        str(value) for value in item.get("train_run_ids", [])
                    ],
                    section_id=uuid.UUID(str(section_id)) if section_id else None,
                    starts_at=starts_at,
                    ends_at=ends_at,
                    description=item.get("description", ""),
                    suggested_resolution=item.get("suggested_resolution"),
                    status=item.get("status", "OPEN"),
                    status_comment=item.get("status_comment"),
                    status_updated_by=item.get("status_updated_by"),
                    status_updated_at=item.get("status_updated_at"),
                )
            )

    @staticmethod
    def _run_response(
        run: ScheduleRun,
        result: SchedulerResult | None = None,
        conflicts: list[dict[str, Any]] | None = None,
    ) -> dict[str, Any]:
        conflicts = conflicts or []
        hard_violations = (
            result.validation.as_dict()["hard_constraint_violations"]
            if result is not None
            else sum(
                item.conflict_type != "UNASSIGNED_TASK" and item.severity == "CRITICAL"
                for item in run.conflicts
            )
        )
        if result is None:
            scheduled_count = len(run.assignments)
            unassigned_count = sum(
                item.conflict_type == "UNASSIGNED_TASK" for item in run.conflicts
            )
            solver_status = (run.input_snapshot or {}).get(
                "solver_status_raw", run.status
            )
            solve_time_ms = run.solve_time_ms
        else:
            scheduled_count = len(result.assignments)
            unassigned_count = len(result.unassigned_task_ids)
            solver_status = result.solver_status
            solve_time_ms = result.solve_time_ms
        is_valid = (
            result.is_valid
            if result is not None
            else run.validation_status == "VALID"
            and run.status in {"OPTIMAL", "FEASIBLE"}
        )
        warnings = [item for item in conflicts if item.get("severity") == "WARNING"]
        if not conflicts:
            warnings = [
                {
                    "conflict_type": item.conflict_type,
                    "description": item.description,
                    "category": item.category,
                }
                for item in run.conflicts
                if item.severity == "WARNING"
            ]
        return {
            "schedule_run_id": run.id,
            "name": run.name,
            "status": run.status,
            "solver_status": solver_status,
            "solver_name": run.solver_name,
            "solve_time_ms": solve_time_ms,
            "total_time_ms": run.total_time_ms,
            "scheduled_task_count": scheduled_count,
            "unassigned_task_count": unassigned_count,
            "validation": {
                "is_valid": is_valid,
                "hard_constraint_violations": hard_violations,
                "warnings": warnings,
            },
            "validation_status": run.validation_status,
            "review_status": run.review_status,
            "data_status": run.data_source_type,
            "data_source_type": run.data_source_type,
            "demo_disclaimer": DEMO_DISCLAIMER,
        }

    def list_runs(
        self,
        page: int,
        page_size: int,
        corridor_id: uuid.UUID | None = None,
    ) -> dict[str, Any]:
        statement = select(ScheduleRun)
        count_statement = select(func.count()).select_from(ScheduleRun)
        if corridor_id is not None:
            statement = statement.where(ScheduleRun.corridor_id == corridor_id)
            count_statement = count_statement.where(
                ScheduleRun.corridor_id == corridor_id
            )
        total = self.db.scalar(count_statement) or 0
        rows = (
            self.db.execute(
                statement.order_by(ScheduleRun.created_at.desc())
                .offset((page - 1) * page_size)
                .limit(page_size)
            )
            .scalars()
            .all()
        )
        return {
            "items": [self._run_response(row) for row in rows],
            "page": page,
            "page_size": page_size,
            "total": total,
        }

    def get_run(self, run_id: uuid.UUID) -> dict[str, Any]:
        run = self._require_run(run_id)
        response = self._run_response(run)
        response["configuration"] = run.configuration
        response["created_at"] = run.created_at
        return response

    def get_timeline(
        self,
        run_id: uuid.UUID,
        from_at: datetime | None = None,
        to_at: datetime | None = None,
    ) -> dict[str, Any]:
        run = self._require_run(run_id)
        snapshot = run.input_snapshot or {}
        timeline = snapshot.get("timeline")
        if not isinstance(timeline, dict):
            raise SchedulingServiceError(
                409,
                "SNAPSHOT_INVALID",
                "Stored run snapshot does not contain timeline inputs",
            )
        range_start = _parse_datetime(timeline["planning_start_at"])
        range_end = _parse_datetime(timeline["planning_end_at"])
        requested_start = from_at or range_start
        requested_end = to_at or range_end
        if (
            requested_start.tzinfo is None
            or requested_start.utcoffset() is None
            or requested_end.tzinfo is None
            or requested_end.utcoffset() is None
            or requested_start < range_start
            or requested_end > range_end
            or requested_end <= requested_start
        ):
            raise SchedulingServiceError(
                422,
                "INVALID_TIMELINE_RANGE",
                "Timeline from/to must be timezone-aware, ordered, and within the run range",
            )

        response = {
            **timeline,
            "candidate_windows": [
                window
                for window in timeline["candidate_windows"]
                if _parse_datetime(window["starts_at"]) < requested_end
                and requested_start < _parse_datetime(window["ends_at"])
            ],
            "occupancies": [
                occupancy
                for occupancy in timeline["occupancies"]
                if _parse_datetime(occupancy["buffered_starts_at"]) < requested_end
                and requested_start < _parse_datetime(occupancy["buffered_ends_at"])
            ],
        }
        response["from_at"] = requested_start.isoformat()
        response["to_at"] = requested_end.isoformat()
        if timeline["planning_horizon"] == "MONTH":
            payload_size = len(
                json.dumps(response, separators=(",", ":")).encode("utf-8")
            )
            if payload_size > 2 * 1024 * 1024:
                raise SchedulingServiceError(
                    413,
                    "TIMELINE_TOO_LARGE",
                    "MONTH timeline response exceeds the 2 MiB limit; request a smaller from/to range",
                )
        return response

    def _timeline_snapshot(
        self,
        problem: SchedulingProblem,
        stored_sections: list[dict[str, Any]] | None,
        snapshot_created_at: datetime,
        planning_horizon: str,
        run_id: uuid.UUID,
        priorities: dict[str, Any],
        provenance: dict[str, Any],
    ) -> dict[str, Any]:
        if stored_sections is None:
            section_rows = (
                self.db.execute(
                    select(RailwaySection)
                    .options(
                        joinedload(RailwaySection.from_station),
                        joinedload(RailwaySection.to_station),
                    )
                    .where(
                        RailwaySection.id.in_(
                            [uuid.UUID(item) for item in problem.section_ids]
                        )
                    )
                    .order_by(RailwaySection.section_code)
                )
                .scalars()
                .all()
            )
            stored_sections = [
                {
                    "id": str(section.id),
                    "code": section.section_code,
                    "name": (
                        f"{section.from_station.name} — {section.to_station.name}"
                    ),
                    "display_order": index,
                }
                for index, section in enumerate(section_rows)
            ]

        train_numbers = {
            train_run.train_run_id: train_run.train_number
            for train_run in problem.raw_train_runs
        }
        buffer = timedelta(minutes=problem.safety_buffer_minutes)
        return {
            "schedule_run_id": str(run_id),
            "planning_start_at": problem.planning_start_at.isoformat(),
            "planning_end_at": problem.planning_end_at.isoformat(),
            "planning_horizon": planning_horizon,
            "snapshot_created_at": snapshot_created_at.isoformat(),
            "sections": stored_sections,
            "candidate_windows": _jsonable(problem.candidate_windows),
            "occupancies": [
                {
                    "section_id": occupancy.section_id,
                    "train_run_id": occupancy.train_run_id,
                    "train_number": train_numbers.get(occupancy.train_run_id)
                    or train_numbers.get(occupancy.train_run_id.split(":", 1)[0]),
                    "raw_starts_at": occupancy.starts_at.isoformat(),
                    "raw_ends_at": occupancy.ends_at.isoformat(),
                    "buffered_starts_at": (occupancy.starts_at - buffer).isoformat(),
                    "buffered_ends_at": (occupancy.ends_at + buffer).isoformat(),
                    "high_impact": occupancy.high_impact,
                }
                for occupancy in problem.occupancies
            ],
            "high_impact_definition": (
                "SIMULATED prioritisation proxy: true for EXPRESS or GOODS train "
                "types; false otherwise. It is not an operational severity or safety assessment."
            ),
            "priorities": priorities,
            "data_status": "SIMULATED",
            "provenance": {
                "candidate_windows": provenance.get("windows_and_occupancy", "DERIVED"),
                "occupancies": "SIMULATED/DERIVED",
                "timetable_repetition": provenance.get("timetable_repetition"),
            },
        }

    def list_assignments(
        self,
        run_id: uuid.UUID,
        page: int,
        page_size: int,
    ) -> dict[str, Any]:
        run = self._require_run(run_id)
        statement = (
            select(ScheduleAssignment)
            .options(
                joinedload(ScheduleAssignment.task),
                joinedload(ScheduleAssignment.block),
            )
            .where(ScheduleAssignment.schedule_run_id == run_id)
        )
        total = (
            self.db.scalar(
                select(func.count())
                .select_from(ScheduleAssignment)
                .where(ScheduleAssignment.schedule_run_id == run_id)
            )
            or 0
        )
        rows = (
            self.db.execute(
                statement.order_by(ScheduleAssignment.starts_at)
                .offset((page - 1) * page_size)
                .limit(page_size)
            )
            .scalars()
            .unique()
            .all()
        )
        window_ids_by_task = {
            item["task_id"]: item["window_id"]
            for item in (run.input_snapshot or {})
            .get("solver_result", {})
            .get("assignments", [])
        }
        return {
            "schedule_run_name": run.name,
            "solver_name": run.solver_name,
            "data_source_type": run.data_source_type,
            "items": [
                {
                    "id": row.id,
                    "task_id": row.task_id,
                    "task_code": row.task.task_code,
                    "title": row.task.title,
                    "section_id": row.block.section_id,
                    "block_id": row.block_id,
                    "window_id": window_ids_by_task.get(str(row.task_id)),
                    "starts_at": row.starts_at,
                    "ends_at": row.ends_at,
                    "assigned_resource_ids": row.assigned_resource_ids or [],
                    "validation_status": row.validation_status,
                    "data_source_type": row.block.data_source_type,
                }
                for row in rows
            ],
            "page": page,
            "page_size": page_size,
            "total": total,
            "data_status": "MIXED",
        }

    @staticmethod
    def _conflict_status_payload(conflict: SchedulingConflict) -> dict[str, Any]:
        return {
            "id": conflict.id,
            "schedule_run_id": conflict.schedule_run_id,
            "conflict_type": conflict.conflict_type,
            "reason_code": conflict.reason_code,
            "category": conflict.category,
            "severity": conflict.severity,
            "task_ids": conflict.task_ids or [],
            "train_run_ids": conflict.train_run_ids or [],
            "section_id": conflict.section_id,
            "starts_at": conflict.starts_at,
            "ends_at": conflict.ends_at,
            "description": conflict.description,
            "suggested_resolution": conflict.suggested_resolution,
            "status": conflict.status,
            "status_comment": conflict.status_comment,
            "status_updated_by": conflict.status_updated_by,
            "status_updated_at": conflict.status_updated_at,
            "triage_only": True,
        }

    def update_conflict_status(
        self,
        conflict_id: uuid.UUID,
        status: str,
        comment: str | None,
        actor_id: uuid.UUID,
    ) -> dict[str, Any]:
        if self.db.in_transaction():
            self.db.rollback()
        with self.db.begin():
            conflict = self.db.scalar(
                select(SchedulingConflict)
                .where(SchedulingConflict.id == conflict_id)
                .with_for_update()
            )
            if conflict is None:
                raise SchedulingServiceError(
                    404, "NOT_FOUND", "Scheduling conflict not found"
                )
            run = self.db.scalar(
                select(ScheduleRun)
                .where(ScheduleRun.id == conflict.schedule_run_id)
                .with_for_update()
            )
            if run is None:
                raise SchedulingServiceError(404, "NOT_FOUND", "Schedule run not found")
            if conflict.status == status:
                return self._conflict_status_payload(conflict)
            if run.review_status == "APPROVED":
                raise SchedulingServiceError(
                    409,
                    "APPROVED_RUN_CONFLICT_STATUS",
                    "Conflict status cannot be changed for an APPROVED run",
                )
            if (
                status == "DISMISSED"
                and conflict.severity == "CRITICAL"
                and conflict.conflict_type != "UNASSIGNED_TASK"
            ):
                raise SchedulingServiceError(
                    409,
                    "HARD_CONFLICT_CANNOT_BE_DISMISSED",
                    "Hard validator violations cannot be dismissed",
                )

            before_data = {
                "status": conflict.status,
                "comment": conflict.status_comment,
            }
            conflict.status = status
            conflict.status_comment = comment
            conflict.status_updated_by = actor_id
            conflict.status_updated_at = utc_now()
            self.db.add(
                AuditLog(
                    actor_user_id=actor_id,
                    action="SCHEDULING_CONFLICT_STATUS_CHANGED",
                    entity_type="SchedulingConflict",
                    entity_id=conflict.id,
                    before_data=before_data,
                    after_data={
                        "status": conflict.status,
                        "comment": conflict.status_comment,
                    },
                )
            )
            self.db.flush()
            return self._conflict_status_payload(conflict)

    def list_conflicts(
        self,
        run_id: uuid.UUID,
        page: int,
        page_size: int,
        *,
        unassigned_only: bool = False,
        category: str | None = None,
        severity: str | None = None,
        status: str | None = None,
    ) -> dict[str, Any]:
        run = self._require_run(run_id)
        statement = select(SchedulingConflict).where(
            SchedulingConflict.schedule_run_id == run_id
        )
        count_statement = (
            select(func.count())
            .select_from(SchedulingConflict)
            .where(SchedulingConflict.schedule_run_id == run_id)
        )
        if unassigned_only:
            statement = statement.where(
                SchedulingConflict.conflict_type == "UNASSIGNED_TASK"
            )
            count_statement = count_statement.where(
                SchedulingConflict.conflict_type == "UNASSIGNED_TASK"
            )
        for field, value in (
            (SchedulingConflict.category, category),
            (SchedulingConflict.severity, severity),
            (SchedulingConflict.status, status),
        ):
            if value is not None:
                statement = statement.where(field == value)
                count_statement = count_statement.where(field == value)
        total = self.db.scalar(count_statement) or 0
        rows = (
            self.db.execute(
                statement.order_by(SchedulingConflict.created_at)
                .offset((page - 1) * page_size)
                .limit(page_size)
            )
            .scalars()
            .all()
        )
        return {
            "schedule_run_name": run.name,
            "solver_name": run.solver_name,
            "data_source_type": run.data_source_type,
            "items": [
                {
                    "id": row.id,
                    "conflict_type": row.conflict_type,
                    "reason_code": row.reason_code,
                    "category": row.category,
                    "severity": row.severity,
                    "task_ids": row.task_ids or [],
                    "train_run_ids": row.train_run_ids or [],
                    "section_id": row.section_id,
                    "starts_at": row.starts_at,
                    "ends_at": row.ends_at,
                    "description": row.description,
                    "suggested_resolution": row.suggested_resolution,
                    "status": row.status,
                    "status_comment": row.status_comment,
                    "status_updated_by": row.status_updated_by,
                    "status_updated_at": row.status_updated_at,
                    "triage_only": True,
                }
                for row in rows
            ],
            "page": page,
            "page_size": page_size,
            "total": total,
            "data_status": "SIMULATED",
        }

    def create_what_if(
        self,
        baseline_run_id: uuid.UUID,
        request: WhatIfRequest,
        actor_id: uuid.UUID,
    ) -> dict[str, Any]:
        total_started = monotonic()
        timings_ms: dict[str, int] = {}
        created_alerts: list[dict[str, Any]] = []
        if self.db.in_transaction():
            self.db.rollback()
        with self.db.begin():
            baseline = self._require_run(baseline_run_id)
            if (
                baseline.status not in {"OPTIMAL", "FEASIBLE"}
                or baseline.validation_status != "VALID"
                or not baseline.input_snapshot
            ):
                raise SchedulingServiceError(
                    409,
                    "BASELINE_NOT_VALID",
                    "What-if requires a valid stored baseline schedule",
                )
            snapshot = deepcopy(baseline.input_snapshot)
            try:
                original_problem = problem_from_snapshot(snapshot)
            except (KeyError, TypeError, ValueError) as error:
                raise SchedulingServiceError(
                    409,
                    "SNAPSHOT_INVALID",
                    "Stored scheduling snapshot cannot be used for what-if",
                ) from error
            baseline_assignments = self._stored_assignments(baseline, original_problem)
            problem = original_problem
            task_by_id = {task.task_id: task for task in problem.tasks}
            resource_ids = {item.resource_id for item in problem.resources}
            section_ids = set(problem.section_ids)
            raw_train_runs = list(problem.raw_train_runs)
            resource_availability = list(problem.resource_availability)
            candidate_windows = list(problem.candidate_windows)
            tasks = dict(task_by_id)
            window_closures = []
            delay_changed = False
            priority_changes = {}
            planning_start = baseline.planning_start_at
            planning_end = baseline.planning_end_at

            for change in request.changes:
                if change.kind == "TRAIN_DELAY_ADJUSTMENT":
                    matching = [
                        index
                        for index, item in enumerate(raw_train_runs)
                        if item.train_run_id == change.train_run_id
                        or item.train_run_id.split(":", 1)[0] == change.train_run_id
                    ]
                    if not matching:
                        raise SchedulingServiceError(
                            422,
                            "INVALID_SCENARIO_CHANGE",
                            f"Train run {change.train_run_id} is not in the stored snapshot",
                        )
                    for index in matching:
                        updated_delay = (
                            raw_train_runs[index].simulated_delay_minutes
                            + change.delta_minutes
                        )
                        if updated_delay < 0:
                            raise SchedulingServiceError(
                                422,
                                "INVALID_SCENARIO_CHANGE",
                                "Train delay cannot become negative",
                            )
                        raw_train_runs[index] = replace(
                            raw_train_runs[index],
                            simulated_delay_minutes=updated_delay,
                        )
                    delay_changed = True
                elif change.kind in {
                    "TASK_DURATION_CHANGE",
                    "TASK_PRIORITY_CHANGE",
                }:
                    task_id = str(change.task_id)
                    if task_id not in tasks:
                        raise SchedulingServiceError(
                            422,
                            "INVALID_SCENARIO_CHANGE",
                            f"Task {task_id} is not in the stored snapshot",
                        )
                    if change.kind == "TASK_DURATION_CHANGE":
                        tasks[task_id] = replace(
                            tasks[task_id], duration_minutes=change.duration_minutes
                        )
                    else:
                        tasks[task_id] = replace(
                            tasks[task_id], priority_score=change.priority_score
                        )
                        priority_changes[task_id] = change.priority_score
                elif change.kind == "RESOURCE_UNAVAILABLE":
                    resource_id = str(change.resource_id)
                    if resource_id not in resource_ids:
                        raise SchedulingServiceError(
                            422,
                            "INVALID_SCENARIO_CHANGE",
                            f"Resource {resource_id} is not in the stored snapshot",
                        )
                    self._validate_change_range(
                        change.from_, change.to, planning_start, planning_end
                    )
                    resource_availability = self._subtract_resource_availability(
                        resource_availability,
                        resource_id,
                        change.from_,
                        change.to,
                    )
                elif change.kind == "WINDOW_CLOSED":
                    section_id = str(change.section_id)
                    if section_id not in section_ids:
                        raise SchedulingServiceError(
                            422,
                            "INVALID_SCENARIO_CHANGE",
                            f"Section {section_id} is not in the stored snapshot",
                        )
                    self._validate_change_range(
                        change.from_, change.to, planning_start, planning_end
                    )
                    window_closures.append((section_id, change.from_, change.to))

            occupancies = list(problem.occupancies)
            if delay_changed:
                occupancy_started = monotonic()
                occupancies = build_occupancy_intervals(
                    raw_train_runs,
                    planning_start,
                    planning_end,
                    problem.safety_buffer_minutes,
                )
                timings_ms["occupancy_generation_ms"] = round(
                    (monotonic() - occupancy_started) * 1000
                )
                window_started = monotonic()
                candidate_windows = generate_candidate_windows(
                    section_ids,
                    planning_start,
                    planning_end,
                    occupancies,
                    problem.safety_buffer_minutes,
                    problem.min_window_minutes,
                )
                timings_ms["window_generation_ms"] = round(
                    (monotonic() - window_started) * 1000
                )
            for section_id, close_start, close_end in window_closures:
                candidate_windows = self._close_windows(
                    candidate_windows,
                    section_id,
                    close_start,
                    close_end,
                    problem.min_window_minutes,
                )

            problem = replace(
                problem,
                tasks=tuple(tasks[task.task_id] for task in problem.tasks),
                occupancies=tuple(occupancies),
                candidate_windows=tuple(candidate_windows),
                resource_availability=tuple(resource_availability),
                raw_train_runs=tuple(raw_train_runs),
            )
            for task_id, score in priority_changes.items():
                source = snapshot.setdefault("priorities", {}).get(task_id, {})
                snapshot["priorities"][task_id] = {
                    **source,
                    "score": score,
                    "source": "WHAT_IF_OVERRIDE",
                }

            effective_limit = float(
                baseline.configuration.get(
                    "effective_time_limit_seconds",
                    settings.scheduler_time_limit_seconds,
                )
            )
            solver_budget = float(
                baseline.configuration.get(
                    "solver_budget_seconds", effective_limit * 0.75
                )
            )
            seed = int(
                baseline.configuration.get(
                    "seed", snapshot.get("scenario", {}).get("seed", 42)
                )
            )
            planning_horizon = baseline.configuration.get("planning_horizon", "DAY")
            candidate_limit = int(
                baseline.configuration.get(
                    "candidate_pair_limit", settings.max_candidate_pairs
                )
            )
            candidate_pairs = self._candidate_pairs(problem)
            solver_mode = "SINGLE_MODEL"
            if candidate_pairs > candidate_limit:
                if planning_horizon == "DAY" or (
                    self._largest_daily_pair_count(problem) > candidate_limit
                ):
                    raise SchedulingServiceError(
                        400,
                        "HORIZON_TOO_LARGE",
                        "A single DAY exceeds the configured candidate-pair limit",
                    )
                solver_mode = "TIME_DECOMPOSED"

            change_penalty = (
                request.change_penalty if request.change_penalty is not None else 10_000
            )
            solve_started = monotonic()
            result = (
                self._solve_decomposed(
                    problem,
                    solver_budget,
                    seed,
                    baseline_assignments,
                    change_penalty,
                    solution_hints=baseline_assignments,
                )
                if solver_mode == "TIME_DECOMPOSED"
                else self.scheduler.solve(
                    problem,
                    time_limit_seconds=solver_budget,
                    max_time_limit_seconds=settings.scheduler_max_time_limit_seconds,
                    random_seed=seed,
                    stability_reference=baseline_assignments,
                    solution_hints=baseline_assignments,
                    change_penalty=change_penalty,
                )
            )
            timings_ms["model_build_ms"] = result.model_build_time_ms
            timings_ms["validation_ms"] = result.validation_time_ms
            timings_ms["algorithm_time_ms"] = result.algorithm_time_ms
            timings_ms["input_load_ms"] = 0
            timings_ms["priority_preparation_ms"] = 0
            timings_ms["what_if_preparation_ms"] = round(
                (solve_started - total_started) * 1000
            )
            snapshot["problem"] = _jsonable(problem)
            snapshot["solver_status_raw"] = result.solver_status
            snapshot["solver_result"] = result.as_dict()
            snapshot["scenario_changes"] = [
                change.model_dump(mode="json", by_alias=True)
                for change in request.changes
            ]
            configuration = deepcopy(baseline.configuration or {})
            configuration.update(
                {
                    "solver_name": "CP-SAT",
                    "solver_version": self._solver_version(),
                    "seed": seed,
                    "effective_time_limit_seconds": effective_limit,
                    "solver_budget_seconds": round(solver_budget, 3),
                    "planning_horizon": planning_horizon,
                    "candidate_pair_limit": candidate_limit,
                    "candidate_pairs": candidate_pairs,
                    "solver_mode": solver_mode,
                    "scenario_changes": snapshot["scenario_changes"],
                    "change_penalty": change_penalty,
                    "change_penalty_defaulted": request.change_penalty is None,
                    "stability_notice": (
                        "The change penalty can prefer a minimally changed "
                        "schedule over one with a higher raw objective."
                    ),
                    "timings_ms": timings_ms,
                }
            )
            response_run, response = self._persist_run_records(
                problem=problem,
                result=result,
                snapshot=snapshot,
                configuration=configuration,
                corridor_id=baseline.corridor_id,
                parent_run_id=baseline.id,
                planning_start_at=planning_start,
                planning_end_at=planning_end,
                planning_horizon=planning_horizon,
                actor_id=actor_id,
                run_name=f"what-if of {baseline.name}"[:160],
                solver_name="CP-SAT",
                solver_version=self._solver_version(),
                data_source_type=baseline.data_source_type,
                audit_action="SCHEDULE_WHAT_IF_CREATED",
            )
            response["parent_run_id"] = baseline.id
            response["stability_notice"] = configuration["stability_notice"]
            run_id = response_run.id
            from app.services.alert_service import AlertService

            created_alerts = AlertService(self.db).evaluate_run(run_id)
        self._record_total_time(run_id, total_started, timings_ms, response)
        _publish_alerts(created_alerts)
        return response

    @staticmethod
    def _validate_change_range(
        starts_at: datetime,
        ends_at: datetime,
        planning_start: datetime,
        planning_end: datetime,
    ) -> None:
        if starts_at < planning_start or ends_at > planning_end or ends_at <= starts_at:
            raise SchedulingServiceError(
                422,
                "INVALID_SCENARIO_CHANGE",
                "Change interval must be contained in the planning horizon",
            )

    @staticmethod
    def _subtract_resource_availability(
        availability: list[ResourceAvailabilityInput],
        resource_id: str,
        starts_at: datetime,
        ends_at: datetime,
    ) -> list[ResourceAvailabilityInput]:
        updated = []
        for item in availability:
            if (
                item.resource_id != resource_id
                or item.status != "AVAILABLE"
                or item.ends_at <= starts_at
                or item.starts_at >= ends_at
            ):
                updated.append(item)
                continue
            if item.starts_at < starts_at:
                updated.append(replace(item, ends_at=min(starts_at, item.ends_at)))
            if ends_at < item.ends_at:
                updated.append(replace(item, starts_at=max(ends_at, item.starts_at)))
        return updated

    @staticmethod
    def _close_windows(
        windows: list[CandidateWindow],
        section_id: str,
        starts_at: datetime,
        ends_at: datetime,
        min_window_minutes: int,
    ) -> list[CandidateWindow]:
        updated = []
        for window in windows:
            if (
                window.section_id != section_id
                or window.ends_at <= starts_at
                or window.starts_at >= ends_at
            ):
                updated.append(window)
                continue
            for index, (left, right) in enumerate(
                (
                    (window.starts_at, min(starts_at, window.ends_at)),
                    (max(ends_at, window.starts_at), window.ends_at),
                )
            ):
                if right - left >= timedelta(minutes=min_window_minutes):
                    updated.append(
                        replace(
                            window,
                            window_id=f"{window.window_id}:closed:{index}",
                            starts_at=left,
                            ends_at=right,
                        )
                    )
        return updated

    def _stored_assignments(
        self, run: ScheduleRun, problem: SchedulingProblem
    ) -> tuple[Assignment, ...]:
        rows = (
            self.db.execute(
                select(ScheduleAssignment)
                .options(joinedload(ScheduleAssignment.block))
                .where(ScheduleAssignment.schedule_run_id == run.id)
            )
            .scalars()
            .unique()
            .all()
        )
        result_by_task = {
            str(item["task_id"]): item
            for item in (run.input_snapshot or {})
            .get("solver_result", {})
            .get("assignments", [])
        }
        assignments = []
        for row in rows:
            section_id = (
                str(row.block.section_id)
                if row.block is not None
                else next(
                    (
                        window.section_id
                        for window in problem.candidate_windows
                        if window.starts_at <= row.starts_at
                        and window.ends_at >= row.ends_at
                    ),
                    "",
                )
            )
            saved = result_by_task.get(str(row.task_id), {})
            window_id = saved.get("window_id")
            if window_id is None:
                window_id = next(
                    (
                        window.window_id
                        for window in problem.candidate_windows
                        if window.section_id == section_id
                        and window.starts_at <= row.starts_at
                        and window.ends_at >= row.ends_at
                    ),
                    "__stored_assignment__",
                )
            assignments.append(
                Assignment(
                    task_id=str(row.task_id),
                    section_id=section_id,
                    window_id=window_id,
                    starts_at=row.starts_at,
                    ends_at=row.ends_at,
                    resource_ids=tuple(row.assigned_resource_ids or ()),
                )
            )
        return tuple(assignments)

    def compare_runs(self, run_id: uuid.UUID, other_id: uuid.UUID) -> dict[str, Any]:
        baseline = self._require_run(run_id)
        other = self._require_run(other_id)
        if baseline.corridor_id != other.corridor_id:
            raise SchedulingServiceError(
                409,
                "CORRIDOR_MISMATCH",
                "Schedule runs from different corridors cannot be compared",
            )
        first = self._assignment_payloads(run_id)
        second = self._assignment_payloads(other_id)
        first_by_task = {item["task_id"]: item for item in first}
        second_by_task = {item["task_id"]: item for item in second}
        first_ids, second_ids = set(first_by_task), set(second_by_task)
        newly_scheduled = sorted(second_ids - first_ids)
        newly_unassigned = sorted(first_ids - second_ids)
        moved = []
        resource_changes = []
        for task_id in sorted(first_ids & second_ids):
            old, new = first_by_task[task_id], second_by_task[task_id]
            if (
                old["starts_at"] != new["starts_at"]
                or old["section_id"] != new["section_id"]
            ):
                moved.append(
                    {
                        "task_id": task_id,
                        "old_start": old["starts_at"],
                        "new_start": new["starts_at"],
                        "old_section_id": old["section_id"],
                        "new_section_id": new["section_id"],
                    }
                )
            if set(old["resource_ids"]) != set(new["resource_ids"]):
                resource_changes.append(
                    {
                        "task_id": task_id,
                        "old_resource_ids": old["resource_ids"],
                        "new_resource_ids": new["resource_ids"],
                    }
                )
        first_conflicts = self._conflict_count(run_id)
        second_conflicts = self._conflict_count(other_id)
        first_config = baseline.configuration or {}
        second_config = other.configuration or {}
        weights_differ = first_config.get("objective_weights") != second_config.get(
            "objective_weights"
        ) or first_config.get("change_penalty") != second_config.get("change_penalty")
        return {
            "baseline_run_id": baseline.id,
            "other_run_id": other.id,
            "baseline_name": baseline.name,
            "other_name": other.name,
            "baseline_solver_name": baseline.solver_name,
            "other_solver_name": other.solver_name,
            "newly_scheduled_task_ids": newly_scheduled,
            "newly_unassigned_task_ids": newly_unassigned,
            "moved_tasks": moved,
            "resource_changes": resource_changes,
            "conflict_count_delta": second_conflicts - first_conflicts,
            "objective_delta": (
                float(other.objective_value or 0) - float(baseline.objective_value or 0)
            ),
            "baseline_status": baseline.status,
            "other_status": other.status,
            "different_seed": first_config.get("seed") != second_config.get("seed"),
            "different_weights": weights_differ,
            "different_horizon": (
                first_config.get("planning_horizon")
                != second_config.get("planning_horizon")
            ),
            "data_status": "SIMULATED",
        }

    def _assignment_payloads(self, run_id: uuid.UUID) -> list[dict[str, Any]]:
        rows = (
            self.db.execute(
                select(ScheduleAssignment)
                .options(joinedload(ScheduleAssignment.block))
                .where(ScheduleAssignment.schedule_run_id == run_id)
            )
            .scalars()
            .unique()
            .all()
        )
        return [
            {
                "task_id": str(row.task_id),
                "section_id": str(row.block.section_id),
                "block_id": str(row.block_id),
                "starts_at": row.starts_at.isoformat(),
                "ends_at": row.ends_at.isoformat(),
                "resource_ids": list(row.assigned_resource_ids or []),
            }
            for row in rows
        ]

    def _conflict_count(self, run_id: uuid.UUID) -> int:
        return int(
            self.db.scalar(
                select(func.count())
                .select_from(SchedulingConflict)
                .where(SchedulingConflict.schedule_run_id == run_id)
            )
            or 0
        )

    def get_metrics(self, run_id: uuid.UUID) -> dict[str, Any]:
        run = self._require_run(run_id)
        assignments = self._assignment_payloads(run_id)
        conflict_rows = (
            self.db.execute(
                select(SchedulingConflict).where(
                    SchedulingConflict.schedule_run_id == run_id
                )
            )
            .scalars()
            .all()
        )
        conflicts = [
            {
                "conflict_type": item.conflict_type,
                "severity": item.severity,
                "reason_code": item.reason_code,
            }
            for item in conflict_rows
        ]
        block_ids = {item["block_id"] for item in assignments}
        block_rows = (
            self.db.execute(
                select(MaintenanceBlock).where(MaintenanceBlock.id.in_(block_ids))
            )
            .scalars()
            .all()
            if block_ids
            else []
        )
        blocks = [
            {
                "section_id": str(item.section_id),
                "starts_at": item.starts_at,
                "ends_at": item.ends_at,
            }
            for item in block_rows
        ]
        return {
            "schedule_run_id": run.id,
            "name": run.name,
            "solver_name": run.solver_name,
            "metrics": calculate_schedule_metrics(
                snapshot=run.input_snapshot or {},
                assignments=assignments,
                conflicts=conflicts,
                blocks=blocks,
                planning_start_at=run.planning_start_at,
                planning_end_at=run.planning_end_at,
                solve_time_ms=run.solve_time_ms,
            ),
            "data_status": run.data_source_type,
        }

    def validate_run(self, run_id: uuid.UUID, actor_id: uuid.UUID) -> dict[str, Any]:
        if self.db.in_transaction():
            self.db.rollback()
        with self.db.begin():
            run = self._require_run(run_id)
            try:
                problem = problem_from_snapshot(run.input_snapshot or {})
            except (KeyError, TypeError, ValueError) as error:
                raise SchedulingServiceError(
                    409,
                    "SNAPSHOT_INVALID",
                    "Stored scheduling snapshot cannot be validated",
                ) from error
            assignment_rows = (
                self.db.execute(
                    select(ScheduleAssignment)
                    .options(
                        joinedload(ScheduleAssignment.task),
                        joinedload(ScheduleAssignment.block),
                    )
                    .where(ScheduleAssignment.schedule_run_id == run_id)
                )
                .scalars()
                .unique()
                .all()
            )
            assignments = []
            for row in assignment_rows:
                section_id = str(row.block.section_id)
                window = next(
                    (
                        item
                        for item in problem.candidate_windows
                        if item.section_id == section_id
                        and item.starts_at <= row.starts_at
                        and item.ends_at >= row.ends_at
                    ),
                    None,
                )
                assignments.append(
                    Assignment(
                        task_id=str(row.task_id),
                        section_id=section_id,
                        window_id=window.window_id if window else "__missing_window__",
                        starts_at=row.starts_at,
                        ends_at=row.ends_at,
                        resource_ids=tuple(row.assigned_resource_ids or ()),
                    )
                )
            validation = ScheduleValidator().validate(problem, assignments)
            old_validation_status = run.validation_status
            old_run_status = run.status
            run.validation_status = "VALID" if validation.is_valid else "INVALID"
            raw_status = (run.input_snapshot or {}).get("solver_status_raw", run.status)
            if not validation.is_valid:
                run.status = "FAILED"
            elif raw_status in {"OPTIMAL", "FEASIBLE"}:
                run.status = raw_status
            for row in assignment_rows:
                row.validation_status = "VALID" if validation.is_valid else "INVALID"
            assigned_ids = {item.task_id for item in assignments}
            result = SchedulerResult(
                solver_status=(run.input_snapshot or {}).get(
                    "solver_status_raw", run.status
                ),
                assignments=tuple(assignments),
                unassigned_task_ids=tuple(
                    task.task_id
                    for task in problem.tasks
                    if task.task_id not in assigned_ids
                ),
                solve_time_ms=run.solve_time_ms or 0,
                objective_value=(
                    int(run.objective_value)
                    if run.objective_value is not None
                    else None
                ),
                validation=validation,
            )
            explained = ConflictExplainer().explain(validation, result, problem)
            items = self._conflict_items(explained, problem)
            existing_conflicts = (
                self.db.execute(
                    select(SchedulingConflict)
                    .where(SchedulingConflict.schedule_run_id == run_id)
                    .order_by(SchedulingConflict.created_at, SchedulingConflict.id)
                )
                .scalars()
                .all()
            )
            preserved_by_key: dict[tuple, list[SchedulingConflict]] = defaultdict(list)
            for existing in existing_conflicts:
                preserved_by_key[self._conflict_stable_key(existing)].append(existing)
            for item in items:
                matches = preserved_by_key.get(self._conflict_stable_key(item))
                if matches:
                    prior = matches.pop(0)
                    item.update(
                        status=prior.status,
                        status_comment=prior.status_comment,
                        status_updated_by=prior.status_updated_by,
                        status_updated_at=prior.status_updated_at,
                    )
            self.db.execute(
                SchedulingConflict.__table__.delete().where(
                    SchedulingConflict.schedule_run_id == run_id
                )
            )
            self._persist_conflicts(run_id, items)
            self.db.add(
                AuditLog(
                    actor_user_id=actor_id,
                    action="SCHEDULE_RUN_VALIDATED",
                    entity_type="ScheduleRun",
                    entity_id=run.id,
                    before_data={
                        "status": old_run_status,
                        "validation_status": old_validation_status,
                    },
                    after_data={
                        "status": run.status,
                        "validation_status": run.validation_status,
                        "hard_constraint_violations": validation.as_dict()[
                            "hard_constraint_violations"
                        ],
                    },
                )
            )
            self.db.flush()
            return self._run_response(run, result=result, conflicts=items)

    def save_draft(self, run_id: uuid.UUID, actor_id: uuid.UUID) -> dict[str, Any]:
        if self.db.in_transaction():
            self.db.rollback()
        with self.db.begin():
            run = self._require_run(run_id)
            if (
                run.status not in {"OPTIMAL", "FEASIBLE"}
                or run.validation_status != "VALID"
            ):
                raise SchedulingServiceError(
                    409,
                    "RUN_NOT_DRAFTABLE",
                    "Only a valid OPTIMAL or FEASIBLE run can be saved as draft",
                )
            old_review_status = run.review_status
            run.review_status = "DRAFT"
            self.db.add(
                AuditLog(
                    actor_user_id=actor_id,
                    action="SCHEDULE_RUN_SAVED_AS_DRAFT",
                    entity_type="ScheduleRun",
                    entity_id=run.id,
                    before_data={"review_status": old_review_status},
                    after_data={"review_status": "DRAFT"},
                )
            )
            self.db.flush()
            return self._run_response(run)

    def _require_run(self, run_id: uuid.UUID) -> ScheduleRun:
        run = self.db.get(ScheduleRun, run_id)
        if run is None:
            raise SchedulingServiceError(404, "NOT_FOUND", "Schedule run not found")
        return run
