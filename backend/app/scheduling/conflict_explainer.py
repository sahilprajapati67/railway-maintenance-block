"""Explanations for SIMPLIFIED DEMO CONSTRAINTS, not Indian Railways rules."""

from __future__ import annotations

from datetime import datetime, timedelta
from itertools import product
from math import ceil, floor
from time import monotonic

from app.scheduling.schedule_validator import ScheduleValidator
from app.scheduling.types import (
    Assignment,
    SchedulerResult,
    SchedulingProblem,
    TaskInput,
    ValidationResult,
)

_REASON_DETAILS = {
    "NO_CANDIDATE_WINDOW": (
        "No candidate maintenance window is available in the planning range.",
        "Heuristic: widen the planning range or review the configured maintenance hours.",
        "Duration/window mismatch",
    ),
    "TRAIN_OCCUPANCY": (
        "Simulated train occupancy and its configured buffer may block the available time.",
        "Heuristic: review the simulated timetable, delay inputs, or planning range.",
        "Train occupancy overlap",
    ),
    "RESOURCE_UNAVAILABLE": (
        "An eligible department resource or availability interval may be missing.",
        "Heuristic: review required skills/equipment and simulated resource availability.",
        "Crew/resource over-allocation",
    ),
    "DURATION_EXCEEDS_WINDOW": (
        "The task may not fit wholly inside any available candidate window.",
        "Heuristic: review task duration or consider a wider planning range.",
        "Duration/window mismatch",
    ),
    "SECTION_CONFLICT": (
        "Other work may occupy the same section at a conflicting time.",
        "Heuristic: review task timing or the section assignment.",
        "Track section overlap",
    ),
    "INCOMPATIBLE_TASKS": (
        "The tasks may not share a section interval under the configured compatibility rules.",
        "Heuristic: review the department-pair configuration, worksite compatibility, or task timing.",
        "Incompatible departmental task pairing",
    ),
    "SOLVER_LIMIT_REACHED": (
        "The solver stopped at its configured time limit before finding a conclusive placement.",
        "Heuristic: retry with a larger permitted time limit or a smaller input set.",
        "Duration/window mismatch",
    ),
    "OPTIMISER_TRADEOFF": (
        "The task had an individually feasible placement, but the proven global optimum left it unassigned.",
        "Heuristic: review its priority, objective weights, and competing assignments.",
        "Objective trade-off",
    ),
    "UNKNOWN": (
        "The available evidence does not establish one exact blocking cause.",
        "Heuristic: review traffic, windows, resources, and section interactions together.",
        "Missing route/traffic data",
    ),
}
_ADDABILITY_CHECK_SECONDS = 0.05


class ConflictExplainer:
    """Classify hard violations and unassigned tasks without asserting certainty."""

    def explain(
        self,
        validation_result: ValidationResult | dict,
        solver_result: SchedulerResult | dict,
        problem: SchedulingProblem,
    ) -> dict:
        violations = (
            validation_result.violations
            if isinstance(validation_result, ValidationResult)
            else validation_result.get("violations", [])
        )
        validation_is_valid = (
            validation_result.is_valid
            if isinstance(validation_result, ValidationResult)
            else validation_result.get("is_valid", False)
        )
        if isinstance(solver_result, SchedulerResult):
            assignments = solver_result.assignments
            unassigned_ids = solver_result.unassigned_task_ids
            solver_status = solver_result.solver_status
        else:
            assignments = solver_result.get("assignments", [])
            unassigned_ids = solver_result.get("unassigned_task_ids", [])
            solver_status = solver_result.get("solver_status", "UNKNOWN")

        conflicts = [self._conflict_from_violation(item) for item in violations]
        tasks_by_id = {task.task_id: task for task in problem.tasks}
        unassigned_reasons = []
        addability_check_ms = 0.0
        for task_id in unassigned_ids:
            task = tasks_by_id.get(task_id)
            if task is None:
                reason_code = "UNKNOWN"
                candidates = []
            else:
                candidates = self._candidate_causes(task, problem, assignments)
                addable = None
                if validation_is_valid and solver_status in {"OPTIMAL", "FEASIBLE"}:
                    check_started = monotonic()
                    addable = self._can_add_alone(task, problem, assignments)
                    addability_check_ms += (monotonic() - check_started) * 1000
                if addable is None:
                    reason_code = "UNKNOWN"
                    candidates = candidates or ["UNKNOWN"]
                elif addable and solver_status == "OPTIMAL":
                    raise RuntimeError(
                        "OPTIMAL schedule omitted task "
                        f"{task.task_id} although it can be added without "
                        "changing existing assignments"
                    )
                elif addable:
                    reason_code = "SOLVER_LIMIT_REACHED"
                    candidates = ["SOLVER_LIMIT_REACHED"]
                else:
                    check_started = monotonic()
                    individually_addable = self._can_add_alone(task, problem, ())
                    addability_check_ms += (monotonic() - check_started) * 1000
                    if individually_addable is None:
                        reason_code = "UNKNOWN"
                        candidates = candidates or ["UNKNOWN"]
                    elif not individually_addable:
                        candidates = candidates or ["UNKNOWN"]
                        reason_code = (
                            candidates[0] if len(candidates) == 1 else "UNKNOWN"
                        )
                    elif solver_status == "OPTIMAL":
                        reason_code = "OPTIMISER_TRADEOFF"
                        candidates = ["OPTIMISER_TRADEOFF"]
                    else:
                        reason_code = "UNKNOWN"
                        candidates = candidates or ["UNKNOWN"]
            explanation, resolution, category = _REASON_DETAILS[reason_code]
            if reason_code == "UNKNOWN" and candidates and candidates != ["UNKNOWN"]:
                contributing = ", ".join(sorted(set(candidates)))
                explanation = (
                    "Multiple constraints may contribute; no single cause can be "
                    f"established ({contributing})."
                )
            elif (
                reason_code == "UNKNOWN"
                and task_id in problem.missing_traffic_section_ids
            ):
                explanation = "Required route/traffic input is missing; the blocking cause cannot be established."
                category = "Missing route/traffic data"
            unassigned_reasons.append(
                {
                    "task_id": task_id,
                    "reason_code": reason_code,
                    "category": category,
                    "explanation": (
                        "SIMPLIFIED DEMO CONSTRAINTS (not Indian Railways rules): "
                        f"{explanation}"
                    ),
                    "suggested_resolution": resolution,
                    "suggestion_type": "HEURISTIC",
                    "candidate_causes": sorted(set(candidates)),
                }
            )
        return {
            "conflicts": conflicts,
            "unassigned_reasons": unassigned_reasons,
            "data_status": "SIMULATED",
            "timings_ms": {
                "addability_checks_ms": round(addability_check_ms),
            },
        }

    @staticmethod
    def _conflict_from_violation(violation) -> dict:
        if isinstance(violation, dict):
            code = violation["code"]
            message = violation["message"]
            task_ids = violation.get("task_ids", [])
            section_id = violation.get("section_id")
            starts_at = violation.get("starts_at")
            ends_at = violation.get("ends_at")
            train_run_id = violation.get("train_run_id")
            resource_id = violation.get("resource_id")
            hard = violation.get("hard", True)
        else:
            code = violation.code
            message = violation.message
            task_ids = list(violation.task_ids)
            section_id = violation.section_id
            starts_at = violation.starts_at.isoformat() if violation.starts_at else None
            ends_at = violation.ends_at.isoformat() if violation.ends_at else None
            train_run_id = violation.train_run_id
            resource_id = violation.resource_id
            hard = violation.hard
        if "not Indian Railways rules" not in message:
            if "SIMPLIFIED DEMO CONSTRAINTS" in message:
                message = message.replace(
                    "SIMPLIFIED DEMO CONSTRAINTS",
                    "SIMPLIFIED DEMO CONSTRAINTS (not Indian Railways rules)",
                    1,
                )
            else:
                message = (
                    "SIMPLIFIED DEMO CONSTRAINTS (not Indian Railways rules): "
                    f"{message}"
                )

        reason_code = {
            "TRAIN_OCCUPANCY": "TRAIN_OCCUPANCY",
            "SECTION_CONFLICT": "SECTION_CONFLICT",
            "INCOMPATIBLE_TASKS": "INCOMPATIBLE_TASKS",
            "RESOURCE_CAPACITY": "RESOURCE_UNAVAILABLE",
            "RESOURCE_UNAVAILABLE": "RESOURCE_UNAVAILABLE",
            "RESOURCE_ELIGIBILITY": "RESOURCE_UNAVAILABLE",
            "WINDOW_FIT": "DURATION_EXCEEDS_WINDOW",
            "DURATION_MISMATCH": "DURATION_EXCEEDS_WINDOW",
            "EARLIEST_START": "DURATION_EXCEEDS_WINDOW",
            "LATEST_FINISH": "DURATION_EXCEEDS_WINDOW",
            "INTERVAL_BOUNDARY": "DURATION_EXCEEDS_WINDOW",
        }.get(code, "UNKNOWN")
        _, resolution, category = _REASON_DETAILS[reason_code]
        return {
            "conflict_type": code,
            "reason_code": reason_code,
            "category": category,
            "severity": "CRITICAL" if hard else "WARNING",
            "task_ids": task_ids,
            "train_run_ids": [train_run_id] if train_run_id else [],
            "resource_id": resource_id,
            "section_id": section_id,
            "starts_at": starts_at,
            "ends_at": ends_at,
            "description": message,
            "suggested_resolution": resolution,
            "suggestion_type": "HEURISTIC",
        }

    @staticmethod
    def _candidate_causes(
        task: TaskInput,
        problem: SchedulingProblem,
        assignments: tuple[Assignment, ...] | list[dict],
    ) -> list[str]:
        causes: list[str] = []
        if task.section_id in problem.missing_traffic_section_ids:
            causes.append("UNKNOWN")

        windows = [
            window
            for window in problem.candidate_windows
            if window.section_id == task.section_id
        ]
        feasible_windows = []
        for window in windows:
            start = max(window.starts_at, task.earliest_start_at or window.starts_at)
            end = min(window.ends_at, task.latest_finish_at or window.ends_at)
            if end - start >= timedelta(minutes=task.duration_minutes):
                feasible_windows.append(window)
        if not windows:
            raw_occupancy = [
                item
                for item in problem.occupancies
                if item.section_id == task.section_id
            ]
            if raw_occupancy:
                causes.append("TRAIN_OCCUPANCY")
            else:
                causes.append("NO_CANDIDATE_WINDOW")
        elif not feasible_windows:
            causes.append("DURATION_EXCEEDS_WINDOW")

        if windows:
            resource_windows = feasible_windows or None
            if not ConflictExplainer._has_resources(task, problem, resource_windows):
                causes.append("RESOURCE_UNAVAILABLE")

        for assignment in assignments:
            if isinstance(assignment, dict):
                other_task_id = assignment.get("task_id")
                other_section_id = assignment.get("section_id")
                other_start = assignment.get("starts_at")
                other_end = assignment.get("ends_at")
                other_resources = set(assignment.get("resource_ids", []))
            else:
                other_task_id = assignment.task_id
                other_section_id = assignment.section_id
                other_start = assignment.starts_at
                other_end = assignment.ends_at
                other_resources = set(assignment.resource_ids)
            if other_task_id == task.task_id:
                continue
            if isinstance(other_start, str):
                other_start = datetime.fromisoformat(other_start)
                other_end = datetime.fromisoformat(other_end)
            if other_section_id == task.section_id:
                other_task = next(
                    (item for item in problem.tasks if item.task_id == other_task_id),
                    None,
                )
                if other_task and any(
                    _intervals_overlap(
                        window.starts_at,
                        window.ends_at,
                        other_start,
                        other_end,
                    )
                    for window in feasible_windows
                ):
                    dept_pair = tuple(
                        sorted((task.department_id, other_task.department_id))
                    )
                    sharing_allowed = (
                        task.compatible_group_key is not None
                        and task.compatible_group_key == other_task.compatible_group_key
                        and dept_pair in problem.compatible_department_pairs
                    )
                    shared_exclusive_resource = any(
                        resource.resource_id in other_resources
                        and resource.capacity == 1
                        for resource in problem.resources
                    )
                    if sharing_allowed and not shared_exclusive_resource:
                        pass
                    elif (
                        task.compatible_group_key is not None
                        and task.compatible_group_key == other_task.compatible_group_key
                    ):
                        causes.append("INCOMPATIBLE_TASKS")
                    else:
                        causes.append("SECTION_CONFLICT")
            if (
                feasible_windows
                and any(
                    resource_id in other_resources
                    for resource_id in ConflictExplainer._eligible_resource_ids(
                        task, problem
                    )
                )
                and any(
                    _intervals_overlap(
                        window.starts_at,
                        window.ends_at,
                        other_start,
                        other_end,
                    )
                    for window in feasible_windows
                )
            ):
                causes.append("RESOURCE_UNAVAILABLE")
        return causes

    @staticmethod
    def _can_add_alone(
        task: TaskInput,
        problem: SchedulingProblem,
        assignments: tuple[Assignment, ...] | list[dict],
    ) -> bool | None:
        deadline = monotonic() + _ADDABILITY_CHECK_SECONDS

        def time_budget_exhausted() -> bool:
            return monotonic() >= deadline

        normalized = []
        for item in assignments:
            if isinstance(item, Assignment):
                normalized.append(item)
                continue
            try:
                normalized.append(
                    Assignment(
                        task_id=str(item["task_id"]),
                        section_id=str(item["section_id"]),
                        window_id=str(item["window_id"]),
                        starts_at=ConflictExplainer._parse_datetime(item["starts_at"]),
                        ends_at=ConflictExplainer._parse_datetime(item["ends_at"]),
                        resource_ids=tuple(
                            item.get("resource_ids")
                            or item.get("assigned_resource_ids")
                            or ()
                        ),
                    )
                )
            except (KeyError, TypeError, ValueError):
                return None

        validator = ScheduleValidator()
        if not validator.validate(problem, normalized).is_valid:
            return None

        requirements = [("CREW", skill) for skill in task.required_skills] + [
            ("EQUIPMENT", equipment) for equipment in task.required_equipment
        ]
        resources_by_requirement = []
        for requirement_type, required_skill in requirements:
            choices = []
            for resource in problem.resources:
                type_matches = (
                    resource.resource_type in {"EQUIPMENT", "VEHICLE"}
                    if requirement_type == "EQUIPMENT"
                    else resource.resource_type == requirement_type
                )
                if (
                    resource.is_available
                    and resource.department_id == task.department_id
                    and type_matches
                    and required_skill in resource.skills
                ):
                    choices.append(resource.resource_id)
            if not choices:
                return False
            resources_by_requirement.append(choices)

        if requirements and any(not choices for choices in resources_by_requirement):
            return False

        minute = timedelta(minutes=1)

        def minute_offset(value: datetime, round_up: bool) -> int:
            raw = (value - problem.planning_start_at).total_seconds() / 60
            return ceil(raw) if round_up else floor(raw)

        def add_boundary(offsets: set[int], value: datetime) -> None:
            raw = (value - problem.planning_start_at).total_seconds() / 60
            for rounded in {floor(raw), ceil(raw)}:
                offsets.update((rounded - 1, rounded, rounded + 1))

        for window in problem.candidate_windows:
            if time_budget_exhausted():
                return None
            if window.section_id != task.section_id:
                continue
            resource_bundles = (
                product(*resources_by_requirement) if requirements else ((),)
            )
            start_at = max(
                window.starts_at,
                task.earliest_start_at or problem.planning_start_at,
                problem.planning_start_at,
            )
            finish_at = min(
                window.ends_at,
                task.latest_finish_at or problem.planning_end_at,
                problem.planning_end_at,
            )
            duration = timedelta(minutes=task.duration_minutes)
            if finish_at - start_at < duration:
                continue
            base_lower = minute_offset(start_at, round_up=True)
            base_upper = minute_offset(finish_at - duration, round_up=False)
            if base_lower > base_upper:
                continue

            for resource_ids in resource_bundles:
                if time_budget_exhausted():
                    return None
                if len(set(resource_ids)) != len(resource_ids):
                    continue
                available_ranges = [(base_lower, base_upper)]
                for resource_id in resource_ids:
                    if time_budget_exhausted():
                        return None
                    resource_ranges = []
                    for availability in problem.resource_availability:
                        if time_budget_exhausted():
                            return None
                        if (
                            availability.resource_id != resource_id
                            or availability.status != "AVAILABLE"
                        ):
                            continue
                        range_start = max(start_at, availability.starts_at)
                        range_end = min(finish_at, availability.ends_at)
                        if range_end - range_start < duration:
                            continue
                        lower = minute_offset(range_start, round_up=True)
                        upper = minute_offset(range_end - duration, round_up=False)
                        if lower <= upper:
                            resource_ranges.append((lower, upper))
                    available_ranges = [
                        (max(left, other_left), min(right, other_right))
                        for left, right in available_ranges
                        for other_left, other_right in resource_ranges
                        if max(left, other_left) <= min(right, other_right)
                    ]
                    if not available_ranges:
                        break
                if not available_ranges:
                    continue

                candidate_offsets: set[int] = set()
                for lower, upper in available_ranges:
                    candidate_offsets.update((lower, upper))
                for occupancy in problem.occupancies:
                    if time_budget_exhausted():
                        return None
                    if occupancy.section_id == task.section_id:
                        buffer = timedelta(minutes=problem.safety_buffer_minutes)
                        add_boundary(
                            candidate_offsets,
                            occupancy.starts_at - buffer - duration,
                        )
                        add_boundary(
                            candidate_offsets,
                            occupancy.ends_at + buffer,
                        )
                for assignment in normalized:
                    if time_budget_exhausted():
                        return None
                    add_boundary(candidate_offsets, assignment.starts_at - duration)
                    add_boundary(candidate_offsets, assignment.ends_at)

                for offset in sorted(candidate_offsets):
                    if time_budget_exhausted():
                        return None
                    if not any(
                        lower <= offset <= upper for lower, upper in available_ranges
                    ):
                        continue
                    starts_at = problem.planning_start_at + offset * minute
                    candidate = Assignment(
                        task_id=task.task_id,
                        section_id=task.section_id,
                        window_id=window.window_id,
                        starts_at=starts_at,
                        ends_at=starts_at + duration,
                        resource_ids=resource_ids,
                    )
                    if validator.validate(problem, (*normalized, candidate)).is_valid:
                        return True
        return False

    @staticmethod
    def _parse_datetime(value: datetime | str) -> datetime:
        return value if isinstance(value, datetime) else datetime.fromisoformat(value)

    @staticmethod
    def _has_resources(
        task: TaskInput,
        problem: SchedulingProblem,
        windows,
    ) -> bool:
        required = [("CREW", skill) for skill in task.required_skills] + [
            ("EQUIPMENT", item) for item in task.required_equipment
        ]
        if not required:
            return True
        candidates = [
            ConflictExplainer._eligible_resource_ids_for_requirement(
                task, problem, requirement_type, skill, windows
            )
            for requirement_type, skill in required
        ]
        if any(not choices for choices in candidates):
            return False

        def match(index: int, used: set[str]) -> bool:
            if index == len(candidates):
                return True
            return any(
                resource_id not in used and match(index + 1, used | {resource_id})
                for resource_id in candidates[index]
            )

        return match(0, set())

    @staticmethod
    def _eligible_resource_ids(
        task: TaskInput,
        problem: SchedulingProblem,
        windows=None,
    ) -> set[str]:
        eligible_by_requirement: list[set[str]] = []
        required = [("CREW", skill) for skill in task.required_skills] + [
            ("EQUIPMENT", item) for item in task.required_equipment
        ]
        for requirement_type, skill in required:
            eligible = ConflictExplainer._eligible_resource_ids_for_requirement(
                task, problem, requirement_type, skill, windows
            )
            eligible_by_requirement.append(eligible)
        if not required:
            return set()
        if any(not choices for choices in eligible_by_requirement):
            return set()
        return set.union(*eligible_by_requirement)

    @staticmethod
    def _eligible_resource_ids_for_requirement(
        task: TaskInput,
        problem: SchedulingProblem,
        requirement_type: str,
        skill: str,
        windows,
    ) -> set[str]:
        eligible = set()
        for resource in problem.resources:
            type_matches = (
                resource.resource_type in {"EQUIPMENT", "VEHICLE"}
                if requirement_type == "EQUIPMENT"
                else resource.resource_type == requirement_type
            )
            if (
                resource.is_available
                and resource.department_id == task.department_id
                and type_matches
                and skill in resource.skills
                and any(
                    item.resource_id == resource.resource_id
                    and item.status == "AVAILABLE"
                    and (
                        windows is None
                        or any(
                            min(
                                item.ends_at,
                                window.ends_at,
                                task.latest_finish_at or window.ends_at,
                            )
                            - max(
                                item.starts_at,
                                window.starts_at,
                                task.earliest_start_at or window.starts_at,
                            )
                            >= timedelta(minutes=task.duration_minutes)
                            for window in windows
                        )
                    )
                    for item in problem.resource_availability
                )
            ):
                eligible.add(resource.resource_id)
        return eligible


def _intervals_overlap(start_a, end_a, start_b, end_b) -> bool:
    return start_a < end_b and start_b < end_a
