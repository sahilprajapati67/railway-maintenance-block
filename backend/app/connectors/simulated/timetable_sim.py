"""
SimulatedTimetableAdapter — Public timetable reference (SIMULATED/PUBLIC_REFERENCE).

Returns scheduled train runs from the demo dataset.
Does NOT connect to NTES, PRS, or any restricted railway system.
Every response carries data_source_type="SIMULATED" and connector_version.
"""

from __future__ import annotations

from datetime import date

from sqlalchemy.orm import Session

from app.connectors.base import TrainRunDTO
from app.models.entities import TrainRun

CONNECTOR_VERSION = "timetable-sim-v1"


class SimulatedTimetableAdapter:
    """
    Simulated implementation of TimetableAdapter.
    """

    def __init__(self, db: Session | None = None) -> None:
        self.db = db

    def fetch_timetable(self, corridor_id: str, service_date: date) -> list[TrainRunDTO]:
        """
        Return scheduled train run data for a corridor and service date.
        Data is SIMULATED.
        """
        if not self.db:
            return []

        runs = (
            self.db.query(TrainRun)
            .filter(
                TrainRun.service_date == service_date,
            )
            .all()
        )

        results = []
        for r in runs:
            results.append(
                TrainRunDTO(
                    train_run_id=str(r.id),
                    train_number=r.train.train_number if r.train else "UNKNOWN",
                    route_id=str(r.route_id),
                    service_date=r.service_date,
                    scheduled_start_at=r.scheduled_start_at,
                    scheduled_end_at=r.scheduled_end_at,
                    data_source_type="SIMULATED",
                    connector_version=CONNECTOR_VERSION,
                )
            )
        return results
