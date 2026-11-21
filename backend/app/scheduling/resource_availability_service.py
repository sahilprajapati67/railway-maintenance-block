"""SIMPLIFIED DEMO CONSTRAINTS for availability, not Indian Railways rules."""

from __future__ import annotations

from datetime import datetime
from typing import Iterable

from app.scheduling.types import (
    ResourceAvailabilityInput,
    ResourceInput,
)


def build_availability_map(
    resources: Iterable[ResourceInput],
    availability_records: Iterable[ResourceAvailabilityInput],
    planning_start: datetime,
    planning_end: datetime,
) -> dict[str, tuple[ResourceAvailabilityInput, ...]]:
    """Clip availability and subtract unavailable/assigned intervals.

    Resource IDs are checked against the supplied resource data, keeping this
    function database-independent while enforcing the D-10 integrity rule.
    """
    if planning_end <= planning_start:
        raise ValueError("Planning end must be after planning start")

    resource_rows = list(resources)
    resource_by_id = {resource.resource_id: resource for resource in resource_rows}
    if len(resource_by_id) != len(resource_rows):
        raise ValueError("Resource IDs must be unique")
    records_by_id: dict[str, list[ResourceAvailabilityInput]] = {}
    for record in availability_records:
        if record.resource_id not in resource_by_id:
            raise ValueError(
                f"Unknown resource ID in availability: {record.resource_id}"
            )
        if record.ends_at <= record.starts_at:
            raise ValueError(
                f"Resource {record.resource_id} has an invalid availability interval"
            )
        if record.status not in {"AVAILABLE", "UNAVAILABLE", "ASSIGNED"}:
            raise ValueError(
                f"Resource {record.resource_id} has unknown availability status"
            )
        records_by_id.setdefault(record.resource_id, []).append(record)

    result: dict[str, tuple[ResourceAvailabilityInput, ...]] = {}
    for resource_id, resource in resource_by_id.items():
        if not resource.is_available:
            result[resource_id] = ()
            continue
        records = records_by_id.get(resource_id, ())
        available = sorted(
            (
                max(record.starts_at, planning_start),
                min(record.ends_at, planning_end),
            )
            for record in records
            if record.status == "AVAILABLE"
            and max(record.starts_at, planning_start)
            < min(record.ends_at, planning_end)
        )
        merged_available: list[tuple[datetime, datetime]] = []
        for start_at, end_at in available:
            if not merged_available or start_at > merged_available[-1][1]:
                merged_available.append((start_at, end_at))
            else:
                previous_start, previous_end = merged_available[-1]
                merged_available[-1] = (previous_start, max(previous_end, end_at))

        blocked = sorted(
            (
                max(record.starts_at, planning_start),
                min(record.ends_at, planning_end),
            )
            for record in records
            if record.status != "AVAILABLE"
            and max(record.starts_at, planning_start)
            < min(record.ends_at, planning_end)
        )
        remaining: list[tuple[datetime, datetime]] = []
        for available_start, available_end in merged_available:
            cursor = available_start
            for blocked_start, blocked_end in blocked:
                if blocked_end <= cursor:
                    continue
                if blocked_start >= available_end:
                    break
                if blocked_start > cursor:
                    remaining.append((cursor, min(blocked_start, available_end)))
                cursor = max(cursor, blocked_end)
                if cursor >= available_end:
                    break
            if cursor < available_end:
                remaining.append((cursor, available_end))
        result[resource_id] = tuple(
            ResourceAvailabilityInput(resource_id, start_at, end_at)
            for start_at, end_at in remaining
        )
    return result


class ResourceAvailabilityService:
    """Pure-data facade for resource availability normalization."""

    def build_availability_map(
        self,
        resources: Iterable[ResourceInput],
        availability_records: Iterable[ResourceAvailabilityInput],
        planning_start: datetime,
        planning_end: datetime,
    ) -> dict[str, tuple[ResourceAvailabilityInput, ...]]:
        return build_availability_map(
            resources,
            availability_records,
            planning_start,
            planning_end,
        )
