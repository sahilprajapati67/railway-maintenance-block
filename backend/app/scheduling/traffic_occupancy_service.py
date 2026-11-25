"""SIMPLIFIED DEMO CONSTRAINTS for occupancy, not Indian Railways rules."""

from __future__ import annotations

from datetime import datetime, timedelta
from typing import Iterable

from app.scheduling.types import (
    DEFAULT_SAFETY_BUFFER_MINUTES,
    OccupancyInterval,
    TrainRunInput,
)


def build_occupancy_intervals(
    train_runs: Iterable[TrainRunInput],
    planning_start: datetime,
    planning_end: datetime,
    safety_buffer_minutes: int = DEFAULT_SAFETY_BUFFER_MINUTES,
) -> list[OccupancyInterval]:
    """Derive unbuffered edge occupancy, retaining the horizon buffer margin.

    The buffer is carried separately so the window generator and independent
    validator can apply it without relying on this service's output.
    """
    if planning_end <= planning_start:
        raise ValueError("Planning end must be after planning start")
    if safety_buffer_minutes < 0:
        raise ValueError("Safety buffer cannot be negative")

    result: list[OccupancyInterval] = []
    buffer = timedelta(minutes=safety_buffer_minutes)
    for run in train_runs:
        if run.scheduled_end_at <= run.scheduled_start_at:
            raise ValueError(
                f"Train run {run.train_run_id} has invalid scheduled times"
            )
        if not run.route_edges:
            continue
        if any(edge.length_m <= 0 for edge in run.route_edges):
            raise ValueError(
                f"Train run {run.train_run_id} has a non-positive edge length"
            )

        total_distance_m = sum(edge.length_m for edge in run.route_edges)
        scheduled_seconds = (
            run.scheduled_end_at - run.scheduled_start_at
        ).total_seconds()
        speed_kmph = run.speed_kmph
        if speed_kmph is None:
            speed_kmph = total_distance_m * 3.6 / scheduled_seconds
        if speed_kmph <= 0:
            raise ValueError(f"Train run {run.train_run_id} has invalid speed")

        current_at = run.scheduled_start_at + timedelta(
            minutes=run.simulated_delay_minutes
        )
        for edge in run.route_edges:
            edge_seconds = edge.length_m * 3.6 / speed_kmph
            edge_end = current_at + timedelta(seconds=edge_seconds)
            clipped_start = max(current_at, planning_start - buffer)
            clipped_end = min(edge_end, planning_end + buffer)
            if clipped_start < clipped_end:
                result.append(
                    OccupancyInterval(
                        section_id=edge.section_id,
                        starts_at=clipped_start,
                        ends_at=clipped_end,
                        train_run_id=run.train_run_id,
                        high_impact=run.high_impact,
                    )
                )
            current_at = edge_end

    return sorted(
        result,
        key=lambda item: (
            item.section_id,
            item.starts_at,
            item.ends_at,
            item.train_run_id,
        ),
    )


class TrafficOccupancyService:
    """Pure-data facade for route-derived simulated train occupancy."""

    def build_intervals(
        self,
        train_runs: Iterable[TrainRunInput],
        planning_start: datetime,
        planning_end: datetime,
        safety_buffer_minutes: int = DEFAULT_SAFETY_BUFFER_MINUTES,
    ) -> list[OccupancyInterval]:
        return build_occupancy_intervals(
            train_runs,
            planning_start,
            planning_end,
            safety_buffer_minutes,
        )
