"""
SimulatedForecastAdapter — Train delay forecast (SIMULATED).

Returns a RULE-BASED simulated delay forecast.  This is not a trained ML
prediction unless explicitly documented as such and evaluated with disclosed
metrics.  Does NOT connect to any real forecast system.
Every response carries data_source_type="SIMULATED" and connector_version.
"""

from __future__ import annotations

import uuid

from sqlalchemy.orm import Session

from app.connectors.base import DelayForecastDTO
from app.models.entities import TrainRun

CONNECTOR_VERSION = "forecast-sim-v1"


class SimulatedForecastAdapter:
    """
    Simulated implementation of ForecastAdapter.
    """

    def __init__(self, db: Session | None = None) -> None:
        self.db = db

    def fetch_delay_forecast(self, train_run_id: str, corridor_id: str) -> DelayForecastDTO:
        """
        Return a simulated delay forecast for a train run.
        Labelled SIMULATED — not a real prediction.
        """
        delay = 0
        conf = "LOW"
        if self.db:
            try:
                run_uuid = uuid.UUID(train_run_id)
                run = self.db.query(TrainRun).filter(TrainRun.id == run_uuid).first()
                if run and run.simulated_delay_minutes:
                    delay = run.simulated_delay_minutes
                    conf = "MEDIUM"
            except (ValueError, TypeError):
                # If non-UUID string passed, safely fallback without SQL syntax error
                pass

        return DelayForecastDTO(
            train_run_id=train_run_id,
            corridor_id=corridor_id,
            forecast_delay_minutes=delay,
            confidence=conf,
            data_source_type="SIMULATED",
            connector_version=CONNECTOR_VERSION,
        )
