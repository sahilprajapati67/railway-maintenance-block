"""Pure evaluation metrics for stored SIMULATED/DERIVED schedule runs."""

from __future__ import annotations

from datetime import datetime
from typing import Any


def calculate_schedule_metrics(
    *,
    snapshot: dict[str, Any],
    assignments: list[dict[str, Any]],
    conflicts: list[dict[str, Any]],
    blocks: list[dict[str, Any]],
    planning_start_at: datetime,
    planning_end_at: datetime,
    solve_time_ms: int | None,
) -> dict[str, Any]:
    """Calculate evaluation metrics without database access.

    Asset availability is `100 * (1 - defect exposure hours / (asset count
    * horizon hours))`, clamped to 0..100. For each asset, defect exposure
    unions intervals from planning start to each assigned task's completion;
    any unassigned task contributes the full horizon. Possession hours are
    reported separately as the union of proposed block spans on each asset's
    section and are not subtracted again from availability.
    """
    problem = snapshot.get("problem", {})
    tasks = problem.get("tasks", [])
    task_by_id = {item["task_id"]: item for item in tasks}
    assigned_ids = {str(item["task_id"]) for item in assignments}
    eligible_priority = sum(float(item.get("priority_score", 0)) for item in tasks)
    scheduled_priority = sum(
        float(task_by_id[str(item["task_id"])].get("priority_score", 0))
        for item in assignments
        if str(item["task_id"]) in task_by_id
    )
    distinct_blocks = {
        str(item["block_id"]) for item in assignments if item.get("block_id")
    }
    hard_violations = sum(
        1
        for item in conflicts
        if item.get("severity") == "CRITICAL"
        and item.get("conflict_type") != "UNASSIGNED_TASK"
    )

    raw_occupancies = problem.get("occupancies", [])
    disruption_minutes = 0.0
    for assignment in assignments:
        starts_at = _datetime(assignment["starts_at"])
        ends_at = _datetime(assignment["ends_at"])
        edges = [
            edge
            for item in raw_occupancies
            if item.get("section_id") == str(assignment["section_id"])
            for edge in (_datetime(item["starts_at"]), _datetime(item["ends_at"]))
        ]
        if edges:
            nearest_minutes = min(
                abs((moment - edge).total_seconds()) / 60
                for moment in (starts_at, ends_at)
                for edge in edges
            )
            disruption_minutes += max(0.0, 15.0 - nearest_minutes)

    resources = problem.get("resources", [])
    availability = problem.get("resource_availability", [])
    resource_utilisation = {}
    horizon_minutes = (planning_end_at - planning_start_at).total_seconds() / 60
    for resource in resources:
        resource_id = str(resource["resource_id"])
        available_ranges = [
            (_datetime(item["starts_at"]), _datetime(item["ends_at"]))
            for item in availability
            if item.get("resource_id") == resource_id
            and item.get("status") == "AVAILABLE"
        ]
        if not resource.get("is_available", True):
            available_ranges = []
        available_minutes = _union_minutes(
            _clip_ranges(available_ranges, planning_start_at, planning_end_at)
        )
        busy_minutes = sum(
            (_datetime(item["ends_at"]) - _datetime(item["starts_at"])).total_seconds()
            / 60
            for item in assignments
            if resource_id in item.get("assigned_resource_ids", [])
        )
        denominator = available_minutes * int(resource.get("capacity", 1))
        resource_utilisation[resource_id] = {
            "busy_minutes": round(busy_minutes, 2),
            "available_minutes": round(available_minutes, 2),
            "capacity": int(resource.get("capacity", 1)),
            "utilisation_pct": (
                round(100 * busy_minutes / denominator, 2) if denominator else 0.0
            ),
        }

    blocks_by_section: dict[str, list[tuple[datetime, datetime]]] = {}
    for block in blocks:
        blocks_by_section.setdefault(str(block["section_id"]), []).append(
            (_datetime(block["starts_at"]), _datetime(block["ends_at"]))
        )
    assignments_by_section: dict[str, list[tuple[datetime, datetime]]] = {}
    for assignment in assignments:
        assignments_by_section.setdefault(str(assignment["section_id"]), []).append(
            (_datetime(assignment["starts_at"]), _datetime(assignment["ends_at"]))
        )
    block_utilisation = {}
    for section_id, spans in blocks_by_section.items():
        block_minutes = sum((end - start).total_seconds() / 60 for start, end in spans)
        occupied_minutes = _union_minutes(assignments_by_section.get(section_id, []))
        block_utilisation[section_id] = {
            "occupied_minutes": round(occupied_minutes, 2),
            "block_minutes": round(block_minutes, 2),
            "utilisation_pct": (
                round(100 * occupied_minutes / block_minutes, 2)
                if block_minutes
                else 0.0
            ),
        }

    assets = snapshot.get("assets", [])
    tasks_by_asset: dict[str, list[dict[str, Any]]] = {}
    for task in tasks:
        asset_id = task.get("asset_id")
        if asset_id:
            tasks_by_asset.setdefault(str(asset_id), []).append(task)
    assignments_by_task: dict[str, list[dict[str, Any]]] = {}
    for assignment in assignments:
        assignments_by_task.setdefault(str(assignment["task_id"]), []).append(
            assignment
        )
    defect_hours = 0.0
    possession_hours = 0.0
    null_substitutions = []
    healthy_assets = 0
    for asset in assets:
        asset_id = str(asset["asset_id"])
        asset_tasks = tasks_by_asset.get(asset_id, [])
        impairment_ranges = []
        for task in asset_tasks:
            task_assignments = assignments_by_task.get(str(task["task_id"]), [])
            if not task_assignments:
                impairment_ranges.append((planning_start_at, planning_end_at))
                continue
            impairment_ranges.extend(
                (planning_start_at, _datetime(item["ends_at"]))
                for item in task_assignments
            )
        defect_hours += (
            _union_minutes(
                _clip_ranges(impairment_ranges, planning_start_at, planning_end_at)
            )
            / 60
        )
        possession_hours += (
            _union_minutes(
                [
                    span
                    for span in blocks_by_section.get(str(asset["section_id"]), [])
                    if span[0] < planning_end_at and planning_start_at < span[1]
                ]
            )
            / 60
        )
        condition_score = asset.get("condition_score")
        if condition_score is None:
            condition_score = 50
            null_substitutions.append(asset_id)
        if (
            asset.get("status") not in {"MAINTENANCE", "RESTRICTED"}
            and float(condition_score) >= 50
        ):
            healthy_assets += 1

    asset_count = len(assets)
    availability_unclamped = (
        100 * (1 - defect_hours / (asset_count * horizon_minutes / 60))
        if asset_count and horizon_minutes
        else 0.0
    )
    availability_pct = min(100.0, max(0.0, availability_unclamped))
    return {
        "scheduled_count": len(assignments),
        "unassigned_count": len(tasks) - len(assigned_ids),
        "priority_weighted_coverage": (
            round(scheduled_priority / eligible_priority, 6)
            if eligible_priority
            else 0.0
        ),
        "distinct_blocks": len(distinct_blocks),
        "hard_violations": hard_violations,
        "conflict_count": len(conflicts),
        "solve_time_ms": solve_time_ms or 0,
        "train_disruption_proxy_minutes": round(disruption_minutes, 2),
        "resource_utilisation": resource_utilisation,
        "block_utilisation_by_section": block_utilisation,
        "asset_availability_pct": round(availability_pct, 2),
        "defect_exposure_hours": round(defect_hours, 2),
        "possession_hours": round(possession_hours, 2),
        "asset_health_pct": (
            round(100 * healthy_assets / asset_count, 2) if asset_count else 0.0
        ),
        "asset_health_null_substitutions": null_substitutions,
        "data_status": "SIMULATED",
    }


def _datetime(value: datetime | str) -> datetime:
    return value if isinstance(value, datetime) else datetime.fromisoformat(value)


def _clip_ranges(ranges, start: datetime, end: datetime):
    return [
        (max(range_start, start), min(range_end, end))
        for range_start, range_end in ranges
        if range_start < end and start < range_end
    ]


def _union_minutes(ranges: list[tuple[datetime, datetime]]) -> float:
    ordered = sorted((start, end) for start, end in ranges if start < end)
    if not ordered:
        return 0.0
    total_seconds = 0.0
    current_start, current_end = ordered[0]
    for start, end in ordered[1:]:
        if start > current_end:
            total_seconds += (current_end - current_start).total_seconds()
            current_start, current_end = start, end
        else:
            current_end = max(current_end, end)
    total_seconds += (current_end - current_start).total_seconds()
    return total_seconds / 60
