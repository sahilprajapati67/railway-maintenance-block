"""SIMPLIFIED DEMO CONSTRAINTS for windows, not Indian Railways rules."""

from __future__ import annotations

from datetime import datetime, time, timedelta
from typing import Iterable

from app.scheduling.types import (
    DEFAULT_MIN_WINDOW_MINUTES,
    DEFAULT_SAFETY_BUFFER_MINUTES,
    CandidateWindow,
    OccupancyInterval,
)

MaintenanceHours = tuple[time, time]


def _merge_intervals(
    intervals: Iterable[tuple[datetime, datetime]],
) -> list[tuple[datetime, datetime]]:
    ordered = sorted((start, end) for start, end in intervals if start < end)
    merged: list[tuple[datetime, datetime]] = []
    for start, end in ordered:
        if not merged or start > merged[-1][1]:
            merged.append((start, end))
        else:
            previous_start, previous_end = merged[-1]
            merged[-1] = (previous_start, max(previous_end, end))
    return merged


def _maintenance_intervals(
    planning_start: datetime,
    planning_end: datetime,
    maintenance_hours: MaintenanceHours | None,
) -> list[tuple[datetime, datetime]]:
    if maintenance_hours is None:
        return [(planning_start, planning_end)]

    start_time, end_time = maintenance_hours
    if start_time == end_time:
        raise ValueError("Maintenance hours must have a non-zero duration")

    start_day = planning_start.date() - timedelta(days=1)
    end_day = planning_end.date()
    intervals: list[tuple[datetime, datetime]] = []
    current_day = start_day
    while current_day <= end_day:
        start_at = datetime.combine(current_day, start_time, planning_start.tzinfo)
        end_day_for_window = (
            current_day + timedelta(days=1) if end_time < start_time else current_day
        )
        end_at = datetime.combine(end_day_for_window, end_time, planning_start.tzinfo)
        clipped_start = max(start_at, planning_start)
        clipped_end = min(end_at, planning_end)
        if clipped_start < clipped_end:
            intervals.append((clipped_start, clipped_end))
        current_day += timedelta(days=1)
    return intervals


def _subtract_occupancy(
    available: tuple[datetime, datetime],
    occupied: list[tuple[datetime, datetime]],
) -> list[tuple[datetime, datetime]]:
    cursor, available_end = available
    gaps: list[tuple[datetime, datetime]] = []
    for occupied_start, occupied_end in occupied:
        if occupied_end <= cursor:
            continue
        if occupied_start >= available_end:
            break
        if occupied_start > cursor:
            gaps.append((cursor, min(occupied_start, available_end)))
        cursor = max(cursor, occupied_end)
        if cursor >= available_end:
            break
    if cursor < available_end:
        gaps.append((cursor, available_end))
    return gaps


def generate_candidate_windows(
    section_ids: Iterable[str],
    planning_start: datetime,
    planning_end: datetime,
    occupancies: Iterable[OccupancyInterval],
    safety_buffer_minutes: int = DEFAULT_SAFETY_BUFFER_MINUTES,
    min_window_minutes: int = DEFAULT_MIN_WINDOW_MINUTES,
    maintenance_hours: MaintenanceHours | None = None,
    disruption_proximity_minutes: int = 15,
) -> list[CandidateWindow]:
    """Generate section-specific gaps after merging occupancy plus buffer."""
    if planning_end <= planning_start:
        raise ValueError("Planning end must be after planning start")
    if safety_buffer_minutes < 0:
        raise ValueError("Safety buffer cannot be negative")
    if min_window_minutes < 0:
        raise ValueError("Minimum window duration cannot be negative")
    if disruption_proximity_minutes < 0:
        raise ValueError("Disruption proximity cannot be negative")

    maintenance = _maintenance_intervals(
        planning_start, planning_end, maintenance_hours
    )
    buffer = timedelta(minutes=safety_buffer_minutes)
    by_section: dict[str, list[tuple[datetime, datetime]]] = {}
    source_by_section: dict[str, list[OccupancyInterval]] = {}
    section_set = set(section_ids)
    for occupancy in occupancies:
        section_set.add(occupancy.section_id)
        buffered_start = max(planning_start, occupancy.starts_at - buffer)
        buffered_end = min(planning_end, occupancy.ends_at + buffer)
        if buffered_start < buffered_end:
            by_section.setdefault(occupancy.section_id, []).append(
                (buffered_start, buffered_end)
            )
            source_by_section.setdefault(occupancy.section_id, []).append(occupancy)

    minimum_duration = timedelta(minutes=min_window_minutes)
    proximity = timedelta(minutes=disruption_proximity_minutes)
    windows: list[CandidateWindow] = []
    for section_id in sorted(section_set):
        merged_occupancy = _merge_intervals(by_section.get(section_id, ()))
        section_gaps: list[tuple[datetime, datetime]] = []
        for maintenance_interval in maintenance:
            section_gaps.extend(
                _subtract_occupancy(maintenance_interval, merged_occupancy)
            )

        for start_at, end_at in _merge_intervals(section_gaps):
            if end_at - start_at < minimum_duration:
                continue
            nearby_train_ids = sorted(
                {
                    item.train_run_id
                    for item in source_by_section.get(section_id, ())
                    if item.high_impact
                    and (
                        timedelta(0)
                        <= start_at - min(item.ends_at + buffer, planning_end)
                        <= proximity
                        or timedelta(0)
                        <= max(item.starts_at - buffer, planning_start) - end_at
                        <= proximity
                    )
                }
            )
            index = len(windows) + 1
            window_id = (
                f"{section_id}:{index}:{start_at.isoformat()}:{end_at.isoformat()}"
            )
            windows.append(
                CandidateWindow(
                    window_id=window_id,
                    section_id=section_id,
                    starts_at=start_at,
                    ends_at=end_at,
                    disruption_cost=len(nearby_train_ids),
                    nearby_high_impact_train_ids=tuple(nearby_train_ids),
                )
            )
    return windows


class CandidateWindowService:
    """Pure-data facade for section availability window generation."""

    def generate(
        self,
        section_ids: Iterable[str],
        planning_start: datetime,
        planning_end: datetime,
        occupancies: Iterable[OccupancyInterval],
        safety_buffer_minutes: int = DEFAULT_SAFETY_BUFFER_MINUTES,
        min_window_minutes: int = DEFAULT_MIN_WINDOW_MINUTES,
        maintenance_hours: MaintenanceHours | None = None,
    ) -> list[CandidateWindow]:
        return generate_candidate_windows(
            section_ids,
            planning_start,
            planning_end,
            occupancies,
            safety_buffer_minutes,
            min_window_minutes,
            maintenance_hours,
        )
