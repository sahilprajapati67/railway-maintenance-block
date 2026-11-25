"""CP-SAT solver for SIMPLIFIED DEMO CONSTRAINTS, not Indian Railways rules."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import timedelta
from itertools import product
from math import ceil, floor, isfinite
from time import perf_counter

from ortools.sat.python import cp_model

from app.core.config import settings
from app.scheduling.schedule_validator import ScheduleValidator
from app.scheduling.types import (
    Assignment,
    CandidateWindow,
    ObjectiveWeights,
    ResourceAvailabilityInput,
    ResourceInput,
    SchedulerResult,
    SchedulingProblem,
    TaskInput,
    ValidationResult,
)

_SOLVER_STATUS_NAMES = {
    cp_model.OPTIMAL: "OPTIMAL",
    cp_model.FEASIBLE: "FEASIBLE",
    cp_model.INFEASIBLE: "INFEASIBLE",
    cp_model.UNKNOWN: "UNKNOWN",
    cp_model.MODEL_INVALID: "MODEL_INVALID",
}


@dataclass
class _ResourceChoice:
    resource_ids: tuple[str, ...]
    availability_ranges: tuple[tuple[int, int], ...]
    selected: cp_model.IntVar


@dataclass
class _TaskWindow:
    task: TaskInput
    window: CandidateWindow
    start: cp_model.IntVar
    end: cp_model.IntVar
    present: cp_model.IntVar
    resource_choices: list[_ResourceChoice]


@dataclass
class _PairRelation:
    first_before: cp_model.IntVar
    second_before: cp_model.IntVar
    first_selected: cp_model.IntVar
    second_selected: cp_model.IntVar


def objective_term_coefficients(
    task: TaskInput,
    window: CandidateWindow,
    weights: ObjectiveWeights,
) -> dict[str, int]:
    """Return documented integer objective coefficients for one assignment."""
    return {
        "priority": round(task.priority_score * weights.score_scale) * weights.priority,
        "overdue_bonus": weights.overdue_bonus if task.is_overdue else 0,
        "critical_bonus": (
            weights.critical_bonus if task.priority_band.upper() == "CRITICAL" else 0
        ),
        "disruption": -weights.disruption * window.disruption_cost,
    }


def _minute_offset(value, origin, *, round_up: bool = False) -> int:
    seconds = (value - origin).total_seconds()
    return ceil(seconds / 60) if round_up else floor(seconds / 60)


def _validate_problem(problem: SchedulingProblem) -> str | None:
    if problem.planning_end_at <= problem.planning_start_at:
        return "Planning end must be after planning start"
    if (
        type(problem.safety_buffer_minutes) is not int
        or problem.safety_buffer_minutes < 0
    ):
        return "Safety buffer cannot be negative"
    task_ids = [task.task_id for task in problem.tasks]
    if len(task_ids) != len(set(task_ids)):
        return "Task IDs must be unique"
    if not problem.required_task_ids.issubset(set(task_ids)):
        return "Required task IDs must be present in the input tasks"
    if any(
        type(task.duration_minutes) is not int or task.duration_minutes <= 0
        for task in problem.tasks
    ):
        return "Task duration must be positive"
    if any(
        window.ends_at <= window.starts_at
        or window.starts_at < problem.planning_start_at
        or window.ends_at > problem.planning_end_at
        for window in problem.candidate_windows
    ):
        return "Candidate windows must have positive duration"
    if len({window.window_id for window in problem.candidate_windows}) != len(
        problem.candidate_windows
    ):
        return "Candidate window IDs must be unique"
    if any(
        type(task.priority_score) not in (int, float)
        or not isfinite(task.priority_score)
        or not 0 <= task.priority_score <= 100
        for task in problem.tasks
    ):
        return "Task priority score must be finite and between 0 and 100"
    if any(
        type(resource.capacity) is not int or resource.capacity <= 0
        for resource in problem.resources
    ):
        return "Resource capacity must be positive"
    if any(item.ends_at <= item.starts_at for item in problem.occupancies):
        return "Train occupancy intervals must have positive duration"
    if any(
        interval.ends_at <= interval.starts_at
        for interval in problem.resource_availability
    ):
        return "Resource availability intervals must have positive duration"
    weights = problem.objective_weights
    weight_values = (
        weights.priority,
        weights.disruption,
        weights.block_fragmentation,
        weights.overdue_bonus,
        weights.critical_bonus,
        weights.score_scale,
        weights.fragmentation_unit_minutes,
        weights.window_edge_proximity_minutes,
    )
    if any(type(value) is not int or value < 0 for value in weight_values):
        return "Objective coefficients and scales must be non-negative integers"
    if weights.score_scale == 0 or weights.fragmentation_unit_minutes == 0:
        return "Objective scaling units must be positive"
    if any(
        type(window.disruption_cost) is not int or window.disruption_cost < 0
        for window in problem.candidate_windows
    ):
        return "Candidate-window disruption cost must be a non-negative integer"
    if len({resource.resource_id for resource in problem.resources}) != len(
        problem.resources
    ):
        return "Resource IDs must be unique"
    resource_ids = {resource.resource_id for resource in problem.resources}
    if any(
        interval.resource_id not in resource_ids
        for interval in problem.resource_availability
    ):
        return "Availability records must reference known resources"
    return None


def _task_requirements(task: TaskInput) -> tuple[tuple[str, str], ...]:
    return tuple(
        [("CREW", skill) for skill in task.required_skills]
        + [("EQUIPMENT", item) for item in task.required_equipment]
    )


def _resource_bundles(
    task: TaskInput,
    window: CandidateWindow,
    problem: SchedulingProblem,
    availability_by_resource: dict[str, list[ResourceAvailabilityInput]],
) -> list[tuple[tuple[str, ...], tuple[tuple[int, int], ...]]]:
    requirements = _task_requirements(task)
    if not requirements:
        return [((), ())]

    choices_by_requirement: list[list[tuple[str, int, int]]] = []
    for resource_type, required_skill in requirements:
        candidates: list[tuple[str, int, int]] = []
        for resource in problem.resources:
            eligible_type = (
                resource.resource_type in {"EQUIPMENT", "VEHICLE"}
                if resource_type == "EQUIPMENT"
                else resource.resource_type == resource_type
            )
            if (
                not resource.is_available
                or resource.department_id != task.department_id
                or not eligible_type
                or required_skill not in resource.skills
            ):
                continue
            for available in availability_by_resource.get(resource.resource_id, []):
                if available.status != "AVAILABLE":
                    continue
                start_at = max(
                    window.starts_at,
                    available.starts_at,
                    task.earliest_start_at or problem.planning_start_at,
                )
                end_at = min(
                    window.ends_at,
                    available.ends_at,
                    task.latest_finish_at or problem.planning_end_at,
                )
                if (end_at - start_at).total_seconds() >= task.duration_minutes * 60:
                    start_minute = _minute_offset(
                        start_at, problem.planning_start_at, round_up=True
                    )
                    end_minute = _minute_offset(end_at, problem.planning_start_at)
                    if end_minute - start_minute >= task.duration_minutes:
                        candidates.append(
                            (resource.resource_id, start_minute, end_minute)
                        )
        if not candidates:
            return []
        choices_by_requirement.append(candidates)

    bundles = []
    for selected in product(*choices_by_requirement):
        resource_ids = tuple(choice[0] for choice in selected)
        if len(set(resource_ids)) != len(resource_ids):
            continue
        bundles.append(
            (
                resource_ids,
                tuple((choice[1], choice[2]) for choice in selected),
            )
        )
    return bundles


class OrtoolsScheduler:
    """Create and solve an integer CP-SAT model, then validate independently."""

    def solve(
        self,
        problem: SchedulingProblem,
        time_limit_seconds: float | None = None,
        max_time_limit_seconds: float | None = None,
        max_deterministic_time: float | None = None,
        random_seed: int = 42,
        stop_after_first_solution: bool = False,
        stability_reference: tuple[Assignment, ...] = (),
        solution_hints: tuple[Assignment, ...] | None = None,
        change_penalty: int = 0,
    ) -> SchedulerResult:
        input_error = _validate_problem(problem)
        if input_error:
            return SchedulerResult(
                solver_status="MODEL_INVALID",
                assignments=(),
                unassigned_task_ids=tuple(task.task_id for task in problem.tasks),
                solve_time_ms=0,
                objective_value=None,
                validation=ValidationResult(False),
            )

        request_limit = (
            settings.scheduler_time_limit_seconds
            if time_limit_seconds is None
            else time_limit_seconds
        )
        max_limit = (
            settings.scheduler_max_time_limit_seconds
            if max_time_limit_seconds is None
            else max_time_limit_seconds
        )
        if request_limit <= 0 or max_limit <= 0:
            return SchedulerResult(
                solver_status="MODEL_INVALID",
                assignments=(),
                unassigned_task_ids=tuple(task.task_id for task in problem.tasks),
                solve_time_ms=0,
                objective_value=None,
                validation=ValidationResult(False),
            )
        effective_limit = min(request_limit, max_limit)
        if type(change_penalty) is not int or change_penalty < 0:
            return SchedulerResult(
                solver_status="MODEL_INVALID",
                assignments=(),
                unassigned_task_ids=tuple(task.task_id for task in problem.tasks),
                solve_time_ms=0,
                objective_value=None,
                validation=ValidationResult(False),
            )
        model_build_started = perf_counter()
        model = cp_model.CpModel()
        horizon_minutes = max(
            1,
            ceil(
                (problem.planning_end_at - problem.planning_start_at).total_seconds()
                / 60
            ),
        )
        resources_by_id = {
            resource.resource_id: resource for resource in problem.resources
        }
        availability_by_resource: dict[str, list[ResourceAvailabilityInput]] = {}
        for available in problem.resource_availability:
            availability_by_resource.setdefault(available.resource_id, []).append(
                available
            )

        task_windows: list[_TaskWindow] = []
        task_windows_by_task: dict[str, list[_TaskWindow]] = {}
        window_presence: dict[str, list[cp_model.IntVar]] = {}
        resource_intervals: dict[str, list[cp_model.IntervalVar]] = {}
        resource_demands: dict[str, list[int]] = {}
        objective_terms = []
        for task in problem.tasks:
            assigned = model.NewBoolVar(f"assigned_{task.task_id}")
            if task.task_id in problem.required_task_ids:
                model.Add(assigned == 1)

            for window in problem.candidate_windows:
                if window.section_id != task.section_id:
                    continue
                window_start = _minute_offset(
                    window.starts_at, problem.planning_start_at, round_up=True
                )
                window_end = _minute_offset(window.ends_at, problem.planning_start_at)
                earliest = _minute_offset(
                    task.earliest_start_at or window.starts_at,
                    problem.planning_start_at,
                    round_up=True,
                )
                latest_end = _minute_offset(
                    task.latest_finish_at or window.ends_at,
                    problem.planning_start_at,
                )
                start_lb = max(window_start, earliest, 0)
                start_ub = min(
                    window_end - task.duration_minutes,
                    latest_end - task.duration_minutes,
                    horizon_minutes - task.duration_minutes,
                )
                if start_lb > start_ub:
                    continue

                bundles = _resource_bundles(
                    task,
                    window,
                    problem,
                    availability_by_resource,
                )
                if not bundles:
                    continue

                start = model.NewIntVar(
                    start_lb, start_ub, f"start_{task.task_id}_{len(task_windows)}"
                )
                end = model.NewIntVar(
                    start_lb + task.duration_minutes,
                    start_ub + task.duration_minutes,
                    f"end_{task.task_id}_{len(task_windows)}",
                )
                present = model.NewBoolVar(f"present_{task.task_id}_{window.window_id}")
                model.Add(end == start + task.duration_minutes)
                model.NewOptionalIntervalVar(
                    start,
                    task.duration_minutes,
                    end,
                    present,
                    f"section_{task.task_id}_{window.window_id}",
                )
                window_presence.setdefault(window.window_id, []).append(present)
                current = _TaskWindow(task, window, start, end, present, [])
                task_windows.append(current)
                task_windows_by_task.setdefault(task.task_id, []).append(current)

                choice_vars = []
                task_coefficients = objective_term_coefficients(
                    task, window, problem.objective_weights
                )
                assignment_reward = (
                    task_coefficients["priority"]
                    + task_coefficients["overdue_bonus"]
                    + task_coefficients["critical_bonus"]
                    + task_coefficients["disruption"]
                )
                objective_terms.append(assignment_reward * present)

                for bundle_index, (resource_ids, availability_ranges) in enumerate(
                    bundles
                ):
                    selected = model.NewBoolVar(
                        f"resources_{task.task_id}_{window.window_id}_{bundle_index}"
                    )
                    choice_vars.append(selected)
                    current.resource_choices.append(
                        _ResourceChoice(resource_ids, availability_ranges, selected)
                    )
                    for range_start, range_end in availability_ranges:
                        model.Add(start >= range_start).OnlyEnforceIf(selected)
                        model.Add(end <= range_end).OnlyEnforceIf(selected)
                    resource_interval = model.NewOptionalIntervalVar(
                        start,
                        task.duration_minutes,
                        end,
                        selected,
                        f"resource_interval_{task.task_id}_{window.window_id}_{bundle_index}",
                    )
                    for resource_id in resource_ids:
                        resource_intervals.setdefault(resource_id, []).append(
                            resource_interval
                        )
                        resource_demands.setdefault(resource_id, []).append(1)
                model.Add(sum(choice_vars) == present)

                edge_buffer = problem.objective_weights.window_edge_proximity_minutes
                if edge_buffer > 0:
                    near_start = model.NewBoolVar(
                        f"near_start_{task.task_id}_{window.window_id}"
                    )
                    near_end = model.NewBoolVar(
                        f"near_end_{task.task_id}_{window.window_id}"
                    )
                    model.Add(near_start <= present)
                    model.Add(near_end <= present)
                    start_distance = start - window_start
                    end_distance = window_end - end
                    model.Add(start_distance <= edge_buffer).OnlyEnforceIf(
                        [present, near_start]
                    )
                    model.Add(start_distance >= edge_buffer + 1).OnlyEnforceIf(
                        [present, near_start.Not()]
                    )
                    model.Add(end_distance <= edge_buffer).OnlyEnforceIf(
                        [present, near_end]
                    )
                    model.Add(end_distance >= edge_buffer + 1).OnlyEnforceIf(
                        [present, near_end.Not()]
                    )
                    objective_terms.append(
                        -problem.objective_weights.disruption * near_start
                    )
                    objective_terms.append(
                        -problem.objective_weights.disruption * near_end
                    )

                if window.disruption_cost:
                    objective_terms.append(
                        -problem.objective_weights.disruption
                        * window.disruption_cost
                        * present
                    )

            model.Add(
                sum(item.present for item in task_windows_by_task.get(task.task_id, []))
                == assigned
            )
            if change_penalty:
                baseline = next(
                    (
                        item
                        for item in stability_reference
                        if item.task_id == task.task_id
                    ),
                    None,
                )
                unchanged = model.NewBoolVar(f"unchanged_{task.task_id}")
                if baseline is None:
                    model.Add(unchanged + assigned == 1)
                else:
                    baseline_window = next(
                        (
                            item
                            for item in task_windows_by_task.get(task.task_id, [])
                            if (
                                item.window.window_id == baseline.window_id
                                or (
                                    item.window.section_id == baseline.section_id
                                    and item.window.starts_at
                                    <= baseline.starts_at
                                    < item.window.ends_at
                                )
                            )
                        ),
                        None,
                    )
                    if baseline_window is None:
                        model.Add(unchanged == 0)
                    else:
                        exact_start = model.NewBoolVar(f"baseline_start_{task.task_id}")
                        baseline_offset = _minute_offset(
                            baseline.starts_at,
                            problem.planning_start_at,
                            round_up=True,
                        )
                        model.Add(
                            baseline_window.start == baseline_offset
                        ).OnlyEnforceIf([baseline_window.present, exact_start])
                        model.Add(
                            baseline_window.start != baseline_offset
                        ).OnlyEnforceIf([baseline_window.present, exact_start.Not()])
                        model.Add(exact_start <= baseline_window.present)
                        model.Add(unchanged == exact_start)
                changed = model.NewBoolVar(f"changed_{task.task_id}")
                model.Add(changed + unchanged == 1)
                objective_terms.append(-change_penalty * changed)

        for window_id, presences in window_presence.items():
            used = model.NewBoolVar(f"window_used_{window_id}")
            model.AddMaxEquality(used, presences)
            objective_terms.append(
                -problem.objective_weights.block_fragmentation * used
            )

        for resource_id, intervals in resource_intervals.items():
            model.AddCumulative(
                intervals,
                resource_demands[resource_id],
                resources_by_id[resource_id].capacity,
            )

        task_windows_by_section: dict[str, list[_TaskWindow]] = {}
        for task_window in task_windows:
            task_windows_by_section.setdefault(task_window.task.section_id, []).append(
                task_window
            )

        pair_index = 0
        for section_windows in task_windows_by_section.values():
            section_windows.sort(
                key=lambda item: (
                    item.window.starts_at,
                    item.window.ends_at,
                    item.task.task_code or item.task.task_id,
                    item.window.window_id,
                )
            )
            for first_index, first in enumerate(section_windows):
                second_index = first_index + 1
                while second_index < len(section_windows):
                    second = section_windows[second_index]
                    if second.window.starts_at >= first.window.ends_at:
                        break
                    second_index += 1
                    if first.task.task_id == second.task.task_id:
                        continue
                    for first_choice_index, first_choice in enumerate(
                        first.resource_choices
                    ):
                        for second_choice_index, second_choice in enumerate(
                            second.resource_choices
                        ):
                            name = (
                                f"{pair_index}_{first_index}_{second_index}_"
                                f"{first_choice_index}_{second_choice_index}"
                            )
                            pair_index += 1
                            relation = self._add_pair_relation(
                                model,
                                first,
                                second,
                                first_choice,
                                second_choice,
                                resources_by_id,
                                problem.compatible_department_pairs,
                                name,
                            )
                            if first.window.window_id == second.window.window_id:
                                self._add_fragmentation_penalty(
                                    model,
                                    objective_terms,
                                    relation,
                                    first,
                                    second,
                                    problem.objective_weights,
                                    f"gap_{name}",
                                )

        for task_window in task_windows:
            for occupancy_index, occupancy in enumerate(problem.occupancies):
                if occupancy.section_id != task_window.task.section_id:
                    continue
                buffer = timedelta(minutes=problem.safety_buffer_minutes)
                blocked_start = max(
                    problem.planning_start_at,
                    occupancy.starts_at - buffer,
                )
                blocked_end = min(
                    problem.planning_end_at,
                    occupancy.ends_at + buffer,
                )
                if (
                    blocked_start >= blocked_end
                    or task_window.window.ends_at <= blocked_start
                    or blocked_end <= task_window.window.starts_at
                ):
                    continue
                fixed_start = _minute_offset(blocked_start, problem.planning_start_at)
                fixed_end = _minute_offset(
                    blocked_end, problem.planning_start_at, round_up=True
                )
                if fixed_start < fixed_end:
                    before_train = model.NewBoolVar(
                        f"before_train_{occupancy_index}_{task_window.task.task_id}_{task_window.window.window_id}"
                    )
                    after_train = model.NewBoolVar(
                        f"after_train_{occupancy_index}_{task_window.task.task_id}_{task_window.window.window_id}"
                    )
                    model.Add(task_window.end <= fixed_start).OnlyEnforceIf(
                        [task_window.present, before_train]
                    )
                    model.Add(task_window.start >= fixed_end).OnlyEnforceIf(
                        [task_window.present, after_train]
                    )
                    model.AddBoolOr(
                        [task_window.present.Not(), before_train, after_train]
                    )

        seed_assignments = self._greedy_seed_assignments(task_windows_by_task)
        if solution_hints is not None:
            baseline_by_task = {item.task_id: item for item in solution_hints}
            for task_id, windows in task_windows_by_task.items():
                baseline = baseline_by_task.get(task_id)
                if baseline is None:
                    seed_assignments.pop(task_id, None)
                    continue
                hint = None
                for task_window in windows:
                    if task_window.task.section_id != baseline.section_id:
                        continue
                    if task_window.window.window_id != baseline.window_id and not (
                        task_window.window.starts_at <= baseline.starts_at
                        and baseline.ends_at <= task_window.window.ends_at
                    ):
                        continue
                    if baseline.ends_at - baseline.starts_at != timedelta(
                        minutes=task_window.task.duration_minutes
                    ):
                        continue
                    start_minute = _minute_offset(
                        baseline.starts_at,
                        problem.planning_start_at,
                        round_up=True,
                    )
                    start_domain = task_window.start.Proto().domain
                    end_minute = start_minute + task_window.task.duration_minutes
                    if (
                        not start_domain[0] <= start_minute <= start_domain[-1]
                        or problem.planning_start_at + timedelta(minutes=start_minute)
                        != baseline.starts_at
                    ):
                        continue
                    selected_choice = next(
                        (
                            choice
                            for choice in task_window.resource_choices
                            if choice.resource_ids == baseline.resource_ids
                            and all(
                                range_start <= start_minute and end_minute <= range_end
                                for range_start, range_end in choice.availability_ranges
                            )
                        ),
                        None,
                    )
                    if selected_choice is None:
                        continue
                    hint = (task_window, selected_choice, start_minute)
                    break
                if hint is None:
                    seed_assignments.pop(task_id, None)
                else:
                    seed_assignments[task_id] = hint

        for task_window in task_windows:
            seed = seed_assignments.get(task_window.task.task_id)
            selected = seed is not None and seed[0] is task_window
            model.AddHint(task_window.present, int(selected))
            selected_choice = seed[1] if selected else None
            for choice in task_window.resource_choices:
                model.AddHint(choice.selected, int(choice is selected_choice))
            if selected and seed is not None:
                model.AddHint(task_window.start, seed[2])
                model.AddHint(
                    task_window.end, seed[2] + task_window.task.duration_minutes
                )

        model.Maximize(sum(objective_terms))
        validation_message = model.Validate()
        if validation_message:
            return SchedulerResult(
                solver_status="MODEL_INVALID",
                assignments=(),
                unassigned_task_ids=tuple(task.task_id for task in problem.tasks),
                solve_time_ms=0,
                objective_value=None,
                validation=ValidationResult(False),
                model_build_time_ms=round(
                    (perf_counter() - model_build_started) * 1000
                ),
            )
        model_build_time_ms = round((perf_counter() - model_build_started) * 1000)
        solver = cp_model.CpSolver()
        solver.parameters.max_time_in_seconds = effective_limit
        test_mode = settings.app_env.lower() in {"test", "testing"}
        deterministic_limit = max_deterministic_time
        if deterministic_limit is None and test_mode:
            deterministic_limit = settings.scheduler_test_max_deterministic_time
        if deterministic_limit is not None:
            if deterministic_limit <= 0:
                raise ValueError("max_deterministic_time must be positive")
            solver.parameters.max_deterministic_time = deterministic_limit
        solver.parameters.random_seed = (
            settings.scheduler_test_random_seed if test_mode else random_seed
        )
        solver.parameters.num_search_workers = 1
        solver.parameters.stop_after_first_solution = stop_after_first_solution
        started = perf_counter()
        status_value = solver.Solve(model)
        elapsed_ms = round((perf_counter() - started) * 1000)
        status = _SOLVER_STATUS_NAMES.get(int(status_value), "UNKNOWN")
        if status not in {"OPTIMAL", "FEASIBLE"}:
            return SchedulerResult(
                solver_status=status,
                assignments=(),
                unassigned_task_ids=tuple(task.task_id for task in problem.tasks),
                solve_time_ms=elapsed_ms,
                objective_value=None,
                validation=ValidationResult(False),
                model_build_time_ms=model_build_time_ms,
            )

        assignments: list[Assignment] = []
        for task_window in task_windows:
            if not solver.BooleanValue(task_window.present):
                continue
            selected_choice = next(
                choice
                for choice in task_window.resource_choices
                if solver.BooleanValue(choice.selected)
            )
            assignments.append(
                Assignment(
                    task_id=task_window.task.task_id,
                    section_id=task_window.task.section_id,
                    window_id=task_window.window.window_id,
                    starts_at=problem.planning_start_at
                    + timedelta(minutes=solver.Value(task_window.start)),
                    ends_at=problem.planning_start_at
                    + timedelta(minutes=solver.Value(task_window.end)),
                    resource_ids=selected_choice.resource_ids,
                )
            )
        assignments.sort(
            key=lambda item: (item.starts_at, item.section_id, item.task_id)
        )
        scheduled_ids = {assignment.task_id for assignment in assignments}
        unassigned = tuple(
            task.task_id for task in problem.tasks if task.task_id not in scheduled_ids
        )
        validation_started = perf_counter()
        validation = ScheduleValidator().validate(problem, assignments)
        validation_time_ms = round((perf_counter() - validation_started) * 1000)
        return SchedulerResult(
            solver_status=status,
            assignments=tuple(assignments),
            unassigned_task_ids=unassigned,
            solve_time_ms=elapsed_ms,
            objective_value=round(solver.ObjectiveValue()),
            validation=validation,
            model_build_time_ms=model_build_time_ms,
            validation_time_ms=validation_time_ms,
        )

    @staticmethod
    def _greedy_seed_assignments(task_windows_by_task):
        """Create a deterministic, conservative CP-SAT starting hint."""
        selected = {}
        section_intervals: dict[str, list[tuple[int, int]]] = {}
        resource_intervals: dict[str, list[tuple[int, int]]] = {}
        ordered_tasks = sorted(
            task_windows_by_task.items(),
            key=lambda item: (
                -item[1][0].task.priority_score,
                item[1][0].task.task_code or item[0],
            ),
        )
        for task_id, windows in ordered_tasks:
            for task_window in sorted(
                windows,
                key=lambda item: (
                    item.window.starts_at,
                    item.window.disruption_cost,
                    item.window.ends_at,
                    item.window.window_id,
                ),
            ):
                domain = task_window.start.Proto().domain
                start_lower = domain[0]
                start_upper = domain[-1]
                duration = task_window.task.duration_minutes
                for choice in task_window.resource_choices:
                    availability_start = max(
                        (start for start, _ in choice.availability_ranges),
                        default=start_lower,
                    )
                    availability_end = min(
                        (end for _, end in choice.availability_ranges),
                        default=start_upper + duration,
                    )
                    candidate_start = max(start_lower, availability_start)
                    candidate_end = min(
                        start_upper + duration,
                        availability_end,
                    )
                    while candidate_start + duration <= candidate_end:
                        candidate_finish = candidate_start + duration
                        conflicting_ends = [
                            end
                            for start, end in section_intervals.get(
                                task_window.task.section_id, ()
                            )
                            if candidate_start < end and start < candidate_finish
                        ]
                        for resource_id in choice.resource_ids:
                            conflicting_ends.extend(
                                end
                                for start, end in resource_intervals.get(
                                    resource_id, ()
                                )
                                if candidate_start < end and start < candidate_finish
                            )
                        if not conflicting_ends:
                            selected[task_id] = (
                                task_window,
                                choice,
                                candidate_start,
                            )
                            section_intervals.setdefault(
                                task_window.task.section_id, []
                            ).append((candidate_start, candidate_finish))
                            for resource_id in choice.resource_ids:
                                resource_intervals.setdefault(resource_id, []).append(
                                    (candidate_start, candidate_finish)
                                )
                            break
                        candidate_start = min(
                            end for end in conflicting_ends if end > candidate_start
                        )
                    if task_id in selected:
                        break
        return selected

    @staticmethod
    def _add_pair_relation(
        model: cp_model.CpModel,
        first: _TaskWindow,
        second: _TaskWindow,
        first_choice: _ResourceChoice,
        second_choice: _ResourceChoice,
        resources_by_id: dict[str, ResourceInput],
        compatible_department_pairs: frozenset[tuple[str, str]],
        name: str,
    ) -> _PairRelation:
        first_before = model.NewBoolVar(f"before_{name}")
        second_before = model.NewBoolVar(f"after_{name}")
        both_selected = [first_choice.selected, second_choice.selected]
        model.Add(first_before <= first_choice.selected)
        model.Add(first_before <= second_choice.selected)
        model.Add(second_before <= first_choice.selected)
        model.Add(second_before <= second_choice.selected)
        model.Add(first.end <= second.start).OnlyEnforceIf(
            [*both_selected, first_before]
        )
        model.Add(second.end <= first.start).OnlyEnforceIf(
            [*both_selected, second_before]
        )
        compatible_departments = (
            tuple(sorted((first.task.department_id, second.task.department_id)))
            in compatible_department_pairs
        )
        compatible_group = (
            first.task.compatible_group_key is not None
            and first.task.compatible_group_key == second.task.compatible_group_key
        )
        shared_exclusive_resource = any(
            resources_by_id[resource_id].capacity == 1
            for resource_id in set(first_choice.resource_ids)
            & set(second_choice.resource_ids)
        )
        may_overlap = (
            compatible_group
            and compatible_departments
            and not shared_exclusive_resource
        )
        if may_overlap:
            overlapping = model.NewBoolVar(f"overlap_{name}")
            model.Add(first.start <= second.end - 1).OnlyEnforceIf(
                [*both_selected, overlapping]
            )
            model.Add(second.start <= first.end - 1).OnlyEnforceIf(
                [*both_selected, overlapping]
            )
            model.AddBoolOr([first_before, second_before, overlapping]).OnlyEnforceIf(
                both_selected
            )
        else:
            model.AddBoolOr([first_before, second_before]).OnlyEnforceIf(both_selected)
        return _PairRelation(
            first_before,
            second_before,
            first_choice.selected,
            second_choice.selected,
        )

    @staticmethod
    def _add_fragmentation_penalty(
        model: cp_model.CpModel,
        objective_terms: list,
        relation: _PairRelation,
        first: _TaskWindow,
        second: _TaskWindow,
        weights: ObjectiveWeights,
        name: str,
    ) -> None:
        unit = weights.fragmentation_unit_minutes
        if unit <= 0:
            return
        max_gap = max(
            0,
            ceil((first.window.ends_at - first.window.starts_at).total_seconds() / 60),
        )
        for before, start, end, direction in (
            (relation.first_before, second.start, first.end, "first"),
            (relation.second_before, first.start, second.end, "second"),
        ):
            gap = model.NewIntVar(0, max_gap, f"{name}_{direction}_minutes")
            units = model.NewIntVar(0, max_gap // unit, f"{name}_{direction}_units")
            model.Add(gap == start - end).OnlyEnforceIf(
                [
                    relation.first_selected,
                    relation.second_selected,
                    before,
                ]
            )
            model.Add(gap == 0).OnlyEnforceIf(before.Not())
            model.Add(gap >= units * unit)
            model.Add(gap <= units * unit + unit - 1)
            objective_terms.append(-weights.block_fragmentation * units)
