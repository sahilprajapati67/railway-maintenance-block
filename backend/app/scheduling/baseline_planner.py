"""Deterministic naive baseline for SIMPLIFIED DEMO constraints only."""

from __future__ import annotations

from datetime import timedelta
from itertools import product
from time import perf_counter

from app.scheduling.schedule_validator import ScheduleValidator
from app.scheduling.types import (
    Assignment,
    SchedulerResult,
    SchedulingProblem,
    TaskInput,
)


class GreedyBaselinePlanner:
    """Place tasks in deterministic due-date order using earliest first-fit."""

    def solve(self, problem: SchedulingProblem, **_kwargs) -> SchedulerResult:
        started = perf_counter()
        assignments: list[Assignment] = []
        tasks = sorted(
            problem.tasks,
            key=lambda task: (
                task.due_at.timestamp() if task.due_at else float("inf"),
                task.reported_at.timestamp() if task.reported_at else float("inf"),
                task.task_code,
                task.task_id,
            ),
        )
        windows = sorted(
            problem.candidate_windows,
            key=lambda window: (window.starts_at, window.section_id, window.window_id),
        )
        resources = {resource.resource_id: resource for resource in problem.resources}

        for task in tasks:
            placement = self._first_fit(task, problem, windows, assignments, resources)
            if placement is not None:
                assignments.append(placement)

        assignments.sort(
            key=lambda item: (item.starts_at, item.section_id, item.task_id)
        )
        algorithm_time_ms = round((perf_counter() - started) * 1000)
        validation_started = perf_counter()
        validation = ScheduleValidator().validate(problem, assignments)
        validation_time_ms = round((perf_counter() - validation_started) * 1000)
        assigned_ids = {item.task_id for item in assignments}
        return SchedulerResult(
            solver_status="FEASIBLE",
            assignments=tuple(assignments),
            unassigned_task_ids=tuple(
                task.task_id
                for task in problem.tasks
                if task.task_id not in assigned_ids
            ),
            solve_time_ms=0,
            objective_value=None,
            validation=validation,
            validation_time_ms=validation_time_ms,
            algorithm_time_ms=algorithm_time_ms,
        )

    def _first_fit(
        self,
        task: TaskInput,
        problem: SchedulingProblem,
        windows,
        assignments: list[Assignment],
        resources,
    ) -> Assignment | None:
        for window in windows:
            if window.section_id != task.section_id:
                continue
            start = max(
                window.starts_at,
                task.earliest_start_at or problem.planning_start_at,
            )
            latest_start = min(
                window.ends_at,
                task.latest_finish_at or problem.planning_end_at,
            )
            while start + _duration(task) <= latest_start:
                end = start + _duration(task)
                if self._section_available(task, start, end, problem, assignments):
                    for bundle in self._resource_bundles(
                        task, start, end, problem, assignments, resources
                    ):
                        return Assignment(
                            task_id=task.task_id,
                            section_id=task.section_id,
                            window_id=window.window_id,
                            starts_at=start,
                            ends_at=end,
                            resource_ids=bundle,
                        )
                start = start.replace(second=0, microsecond=0) + _minute()
        return None

    @staticmethod
    def _section_available(task, start, end, problem, assignments) -> bool:
        buffer = timedelta(minutes=problem.safety_buffer_minutes)
        if any(
            occupancy.section_id == task.section_id
            and _overlap(
                start,
                end,
                occupancy.starts_at - buffer,
                occupancy.ends_at + buffer,
            )
            for occupancy in problem.occupancies
        ):
            return False
        return not any(
            assignment.section_id == task.section_id
            and _overlap(start, end, assignment.starts_at, assignment.ends_at)
            for assignment in assignments
        )

    @staticmethod
    def _resource_bundles(
        task,
        start,
        end,
        problem,
        assignments,
        resources,
    ) -> list[tuple[str, ...]]:
        requirements = [("CREW", skill) for skill in task.required_skills] + [
            ("EQUIPMENT", equipment) for equipment in task.required_equipment
        ]
        if not requirements:
            return [()]
        candidates = []
        for required_type, skill in requirements:
            eligible = []
            for resource in problem.resources:
                type_matches = (
                    resource.resource_type in {"EQUIPMENT", "VEHICLE"}
                    if required_type == "EQUIPMENT"
                    else resource.resource_type == required_type
                )
                if (
                    not resource.is_available
                    or resource.department_id != task.department_id
                    or not type_matches
                    or skill not in resource.skills
                ):
                    continue
                if any(
                    interval.resource_id == resource.resource_id
                    and interval.status == "AVAILABLE"
                    and interval.starts_at <= start
                    and interval.ends_at >= end
                    for interval in problem.resource_availability
                ):
                    eligible.append(resource.resource_id)
            if not eligible:
                return []
            candidates.append(sorted(eligible))

        bundles = []
        for selected in product(*candidates):
            if len(set(selected)) != len(selected):
                continue
            if all(
                GreedyBaselinePlanner._resource_has_capacity(
                    resource_id,
                    start,
                    end,
                    problem,
                    assignments,
                    resources[resource_id].capacity,
                )
                for resource_id in selected
            ):
                bundles.append(tuple(selected))
        return sorted(set(bundles))

    @staticmethod
    def _resource_has_capacity(
        resource_id, start, end, problem, assignments, capacity
    ) -> bool:
        events = [(start, 1), (end, -1)]
        for assignment in assignments:
            if resource_id in assignment.resource_ids and _overlap(
                start, end, assignment.starts_at, assignment.ends_at
            ):
                events.append((max(start, assignment.starts_at), 1))
                events.append((min(end, assignment.ends_at), -1))
        active = 0
        for _, change in sorted(events, key=lambda event: (event[0], event[1])):
            active += change
            if active > capacity:
                return False
        return True


def _duration(task: TaskInput):
    return timedelta(minutes=task.duration_minutes)


def _minute():
    return timedelta(minutes=1)


def _overlap(first_start, first_end, second_start, second_end) -> bool:
    return first_start < second_end and second_start < first_end
