"""
SimulatedTmsAdapter — Train Movement System (SIMULATED).

Returns SIMULATED train position snapshots seeded from the database / scenario.
Does NOT connect to any real TMS.
Every response carries data_source_type="SIMULATED" and connector_version.
"""

from __future__ import annotations

from datetime import datetime

from sqlalchemy.orm import Session

from app.connectors.base import TrainPositionDTO
from app.models.entities import TrainRun

CONNECTOR_VERSION = "tms-sim-v1"


class SimulatedTmsAdapter:
    """
    Simulated implementation of TmsAdapter.
    """

    def __init__(self, db: Session | None = None) -> None:
        self.db = db

    def fetch_train_positions(
        self, corridor_id: str, sim_time: datetime
    ) -> list[TrainPositionDTO]:
        """
        Return simulated train position snapshots for the given corridor and simulation timestamp.
        All positions are SIMULATED — not live.
        """
        if not self.db:
            return []

        train_runs = (
            self.db.query(TrainRun)
            .filter(
                TrainRun.scheduled_start_at <= sim_time,
                TrainRun.scheduled_end_at >= sim_time,
            )
            .all()
        )

        positions = []
        for run in train_runs:
            positions.append(
                TrainPositionDTO(
                    train_run_id=str(run.id),
                    latitude=19.1000,
                    longitude=72.8500,
                    bearing_deg=45.0,
                    progress_m=12500.0,
                    speed_kmph=75.0,
                    next_station_id=None,
                    simulated_delay_minutes=run.simulated_delay_minutes or 0,
                    simulation_time=sim_time,
                    data_source_type="SIMULATED",
                    connector_version=CONNECTOR_VERSION,
                )
            )

        return positions
