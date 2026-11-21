"""
SimulatedTdmsAdapter — Train Delay Management System (SIMULATED).

Returns SIMULATED delay events generated from train run records or scenario definitions.
Does NOT connect to any real TDMS.
Every response carries data_source_type="SIMULATED" and connector_version.
"""

from __future__ import annotations

from datetime import datetime

from sqlalchemy.orm import Session

from app.connectors.base import DelayEventDTO
from app.models.entities import TrainRun

CONNECTOR_VERSION = "tdms-sim-v1"


class SimulatedTdmsAdapter:
    """
    Simulated implementation of TdmsAdapter.
    """

    def __init__(self, db: Session | None = None) -> None:
        self.db = db

    def fetch_delay_events(
        self, corridor_id: str, from_time: datetime, to_time: datetime
    ) -> list[DelayEventDTO]:
        """
        Return simulated delay events in the given time window.
        All events are SIMULATED — not operational data.
        """
        if not self.db:
            return []

        runs = (
            self.db.query(TrainRun)
            .filter(
                TrainRun.scheduled_start_at >= from_time,
                TrainRun.scheduled_start_at <= to_time,
                TrainRun.simulated_delay_minutes > 0,
            )
            .all()
        )

        events = []
        for r in runs:
            events.append(
                DelayEventDTO(
                    event_id=f"tdms-evt-{r.id}",
                    train_run_id=str(r.id),
                    delay_minutes=r.simulated_delay_minutes or 0,
                    reason="SIMULATED: Preceding section congestion or speed restriction",
                    recorded_at=r.scheduled_start_at,
                    data_source_type="SIMULATED",
                    connector_version=CONNECTOR_VERSION,
                )
            )
        return events
