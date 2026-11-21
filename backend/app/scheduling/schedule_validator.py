"""Validate SIMPLIFIED DEMO CONSTRAINTS, not Indian Railways rules."""

from __future__ import annotations

from datetime import timedelta
from itertools import combinations
from typing import Iterable

from app.scheduling.types import (
    Assignment,
    SchedulingProblem,
    ValidationResult,
    ValidationViolation,
)


def _overlaps(start_a, end_a, start_b, end_b) -> bool:
    return start_a < end_b and start_b < end_a


def _requirements_match(task, resource_ids, resources_by_id) -> bool:
    requirements = [("CREW", skill) for skill in task.required_skills] + [
        ("EQUIPMENT", item) for item in task.required_equipment
    ]
    if not requirements:
        return not resource_ids

    candidates: list[list[str]] = []
    for requirement_type, skill in requirements:
        eligible = []
        for resource_id in resource_ids:
            resource = resources_by_id.get(resource_id)
            if resource is None:
                continue
            type_matches = (
                resource.resource_type in {"EQUIPMENT", "VEHICLE"}
                if requirement_type == "EQUIPMENT"
                else resource.resource_type == requirement_type
            )
            if (
                resource.department_id == task.department_id
                and type_matches
                and skill in resource.skills
            ):
                eligible.append(resource_id)
        candidates.append(eligible)

    def match(index: int, used: set[str]) -> bool:
        if index == len(candidates):
            return True
        return any(
            resource_id not in used and match(index + 1, used | {resource_id})
            for resource_id in candidates[index]
        )

    return match(0, set())


class ScheduleValidator:
    """Re-check solution constraints without importing solver helpers."""

    def validate(
        self,
        problem: SchedulingProblem,
        assignments: Iterable[Assignment],
    ) -> ValidationResult:
        assignments = tuple(assignments)
        tasks_by_id = {task.task_id: task for task in problem.tasks}
        windows_by_id = {
            window.window_id: window for window in problem.candidate_windows
        }
        resources_by_id = {
            resource.resource_id: resource for resource in problem.resources
        }
        violations: list[ValidationViolation] = []

        def add_violation(
            code: str,
            detail: str,
            task_ids: tuple[str, ...] = (),
            section_id: str | None = None,
            resource_id: str | None = None,
            train_run_id: str | None = None,
            starts_at=None,
            ends_at=None,
        ) -> None:
            violations.append(
                ValidationViolation(
                    code=code,
                    message=(
                        "SIMPLIFIED DEMO CONSTRAINTS (not Indian Railways rules): "
                        f"{detail}"
                    ),
                    task_ids=task_ids,
                    section_id=section_id,
                    resource_id=resource_id,
                    train_run_id=train_run_id,
                    starts_at=starts_at,
                    ends_at=ends_at,
                )
            )

        seen_task_ids: set[str] = set()
        for assignment in assignments:
            task = tasks_by_id.get(assignment.task_id)
            if task is None:
                add_violation(
                    "UNKNOWN_TASK",
                    f"Assignment references unknown task {assignment.task_id}.",
                    (assignment.task_id,),
                    assignment.section_id,
                    starts_at=assignment.starts_at,
                    ends_at=assignment.ends_at,
                )
                continue
            if assignment.task_id in seen_task_ids:
                add_violation(
                    "DUPLICATE_TASK_ASSIGNMENT",
                    f"Task {assignment.task_id} is assigned more than once.",
                    (assignment.task_id,),
                    assignment.section_id,
                    starts_at=assignment.starts_at,
                    ends_at=assignment.ends_at,
                )
            seen_task_ids.add(assignment.task_id)

            if assignment.ends_at <= assignment.starts_at:
                add_violation(
                    "INTERVAL_BOUNDARY",
                    f"Task {task.task_id} has a non-positive assignment interval.",
                    (task.task_id,),
                    assignment.section_id,
                    starts_at=assignment.starts_at,
                    ends_at=assignment.ends_at,
                )
                continue
            actual_minutes = (
                assignment.ends_at - assignment.starts_at
            ).total_seconds() / 60
            if actual_minutes != task.duration_minutes:
                add_violation(
                    "DURATION_MISMATCH",
                    f"Task {task.task_id} does not use its estimated duration.",
                    (task.task_id,),
                    assignment.section_id,
                    starts_at=assignment.starts_at,
                    ends_at=assignment.ends_at,
                )
            if (
                assignment.starts_at < problem.planning_start_at
                or assignment.ends_at > problem.planning_end_at
            ):
                add_violation(
                    "INTERVAL_BOUNDARY",
                    f"Task {task.task_id} is outside the planning range.",
                    (task.task_id,),
                    assignment.section_id,
                    starts_at=assignment.starts_at,
                    ends_at=assignment.ends_at,
                )

            if assignment.section_id != task.section_id or (
                task.asset_section_id != task.section_id
            ):
                add_violation(
                    "TASK_SECTION_MISMATCH",
                    f"Task {task.task_id} and its asset must belong to the assigned section.",
                    (task.task_id,),
                    assignment.section_id,
                    starts_at=assignment.starts_at,
                    ends_at=assignment.ends_at,
                )

            window = windows_by_id.get(assignment.window_id)
            if (
                window is None
                or window.section_id != assignment.section_id
                or assignment.starts_at < window.starts_at
                or assignment.ends_at > window.ends_at
            ):
                add_violation(
                    "WINDOW_FIT",
                    f"Task {task.task_id} does not fit wholly inside its candidate window.",
                    (task.task_id,),
                    assignment.section_id,
                    starts_at=assignment.starts_at,
                    ends_at=assignment.ends_at,
                )
            if (
                task.earliest_start_at is not None
                and assignment.starts_at < task.earliest_start_at
            ):
                add_violation(
                    "EARLIEST_START",
                    f"Task {task.task_id} starts before its earliest allowed time.",
                    (task.task_id,),
                    assignment.section_id,
                    starts_at=assignment.starts_at,
                    ends_at=assignment.ends_at,
                )
            if (
                task.latest_finish_at is not None
                and assignment.ends_at > task.latest_finish_at
            ):
                add_violation(
                    "LATEST_FINISH",
                    f"Task {task.task_id} finishes after its latest allowed time.",
                    (task.task_id,),
                    assignment.section_id,
                    starts_at=assignment.starts_at,
                    ends_at=assignment.ends_at,
                )

            if len(assignment.resource_ids) != len(set(assignment.resource_ids)):
                add_violation(
                    "RESOURCE_ELIGIBILITY",
                    f"Task {task.task_id} lists a resource more than once.",
                    (task.task_id,),
                    assignment.section_id,
                    starts_at=assignment.starts_at,
                    ends_at=assignment.ends_at,
                )
            unknown_resources = [
                resource_id
                for resource_id in assignment.resource_ids
                if resource_id not in resources_by_id
            ]
            for resource_id in unknown_resources:
                add_violation(
                    "RESOURCE_ELIGIBILITY",
                    f"Task {task.task_id} references unknown resource {resource_id}.",
                    (task.task_id,),
                    assignment.section_id,
                    resource_id,
                    starts_at=assignment.starts_at,
                    ends_at=assignment.ends_at,
                )
            if not _requirements_match(task, assignment.resource_ids, resources_by_id):
                add_violation(
                    "RESOURCE_ELIGIBILITY",
                    f"Task {task.task_id} lacks one eligible resource per required skill/equipment type from its department.",
                    (task.task_id,),
                    assignment.section_id,
                    starts_at=assignment.starts_at,
                    ends_at=assignment.ends_at,
                )

            for resource_id in assignment.resource_ids:
                resource = resources_by_id.get(resource_id)
                if resource is None:
                    continue
                available = any(
                    interval.resource_id == resource_id
                    and interval.status == "AVAILABLE"
                    and interval.starts_at <= assignment.starts_at
                    and interval.ends_at >= assignment.ends_at
                    for interval in problem.resource_availability
                )
                if not resource.is_available or not available:
                    add_violation(
                        "RESOURCE_UNAVAILABLE",
                        f"Resource {resource_id} is not available for the entire task interval.",
                        (task.task_id,),
                        assignment.section_id,
                        resource_id,
                        starts_at=assignment.starts_at,
                        ends_at=assignment.ends_at,
                    )

            for occupancy in problem.occupancies:
                if occupancy.section_id != assignment.section_id:
                    continue
                buffered_start = occupancy.starts_at - timedelta(
                    minutes=problem.safety_buffer_minutes
                )
                buffered_end = occupancy.ends_at + timedelta(
                    minutes=problem.safety_buffer_minutes
                )
                if _overlaps(
                    assignment.starts_at,
                    assignment.ends_at,
                    buffered_start,
                    buffered_end,
                ):
                    add_violation(
                        "TRAIN_OCCUPANCY",
                        f"Task {task.task_id} overlaps simulated train occupancy plus its configured buffer.",
                        (task.task_id,),
                        assignment.section_id,
                        train_run_id=occupancy.train_run_id,
                        starts_at=max(assignment.starts_at, buffered_start),
                        ends_at=min(assignment.ends_at, buffered_end),
                    )

        for first, second in combinations(assignments, 2):
            if first.section_id != second.section_id or not _overlaps(
                first.starts_at,
                first.ends_at,
                second.starts_at,
                second.ends_at,
            ):
                continue
            first_task = tasks_by_id.get(first.task_id)
            second_task = tasks_by_id.get(second.task_id)
            if first_task is None or second_task is None:
                continue
            department_pair = tuple(
                sorted((first_task.department_id, second_task.department_id))
            )
            compatible = (
                first_task.compatible_group_key is not None
                and first_task.compatible_group_key == second_task.compatible_group_key
                and department_pair in problem.compatible_department_pairs
            )
            shared_exclusive_resource = any(
                resources_by_id[resource_id].capacity == 1
                for resource_id in set(first.resource_ids) & set(second.resource_ids)
                if resource_id in resources_by_id
            )
            if not compatible or shared_exclusive_resource:
                code = (
                    "INCOMPATIBLE_TASKS"
                    if first_task.compatible_group_key
                    and first_task.compatible_group_key
                    == second_task.compatible_group_key
                    else "SECTION_CONFLICT"
                )
                add_violation(
                    code,
                    f"Tasks {first.task_id} and {second.task_id} overlap incompatibly on one section.",
                    (first.task_id, second.task_id),
                    first.section_id,
                    starts_at=max(first.starts_at, second.starts_at),
                    ends_at=min(first.ends_at, second.ends_at),
                )

        for task_id in problem.required_task_ids - seen_task_ids:
            task = tasks_by_id[task_id]
            add_violation(
                "REQUIRED_TASK_UNASSIGNED",
                f"Required task {task_id} has no assignment.",
                (task_id,),
                task.section_id,
            )

        usage_by_resource: dict[str, list[tuple[object, int, str]]] = {}
        for assignment in assignments:
            for resource_id in set(assignment.resource_ids):
                if resource_id in resources_by_id:
                    usage_by_resource.setdefault(resource_id, []).append(
                        (assignment.starts_at, 1, assignment.task_id)
                    )
                    usage_by_resource[resource_id].append(
                        (assignment.ends_at, -1, assignment.task_id)
                    )
        for resource_id, events in usage_by_resource.items():
            capacity = resources_by_id[resource_id].capacity
            active = 0
            for _, delta, task_id in sorted(
                events, key=lambda item: (item[0], item[1])
            ):
                active += delta
                if active > capacity:
                    add_violation(
                        "RESOURCE_CAPACITY",
                        f"Resource {resource_id} exceeds its configured capacity.",
                        (task_id,),
                        resource_id=resource_id,
                    )
                    break

        hard_violations = [violation for violation in violations if violation.hard]
        return ValidationResult(
            is_valid=not hard_violations,
            violations=tuple(violations),
        )
