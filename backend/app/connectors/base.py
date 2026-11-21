"""
Connector adapter base interfaces.

Each class below defines the contract for one external railway system.
Simulated implementations live in app/connectors/simulated/.

D-06 safety note: CoaAdapter returns crew/equipment AVAILABILITY only.
It must never return, imply, or simulate block approvals or operational
permissions.  Any output is labelled SIMULATED and carries no operational
authority.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime
from typing import Protocol, runtime_checkable

# ── Shared data transfer types ────────────────────────────────────────────────

@dataclass
class TrainPositionDTO:
    """Simulated train position snapshot."""
    train_run_id: str
    latitude: float
    longitude: float
    bearing_deg: float
    progress_m: float
    speed_kmph: float
    next_station_id: str | None
    simulated_delay_minutes: int
    simulation_time: datetime
    data_source_type: str  # always "SIMULATED"
    connector_version: str


@dataclass
class DefectDTO:
    """Simulated maintenance defect record from SMMS."""
    defect_id: str
    section_id: str
    asset_id: str
    severity: str
    description: str
    reported_at: datetime
    data_source_type: str  # always "SIMULATED"
    connector_version: str


@dataclass
class DelayEventDTO:
    """Simulated train delay event from TDMS."""
    event_id: str
    train_run_id: str
    delay_minutes: int
    reason: str
    recorded_at: datetime
    data_source_type: str  # always "SIMULATED"
    connector_version: str


@dataclass
class CrewSlotDTO:
    """Crew availability window from COA (availability only, NOT block approval)."""
    resource_id: str
    department_id: str
    available_from: datetime
    available_to: datetime
    data_source_type: str  # always "SIMULATED"
    connector_version: str


@dataclass
class EquipmentSlotDTO:
    """Equipment availability window from COA (availability only, NOT block approval)."""
    equipment_id: str
    department_id: str
    available_from: datetime
    available_to: datetime
    data_source_type: str  # always "SIMULATED"
    connector_version: str


@dataclass
class TrainRunDTO:
    """Scheduled train run record from timetable."""
    train_run_id: str
    train_number: str
    route_id: str
    service_date: date
    scheduled_start_at: datetime
    scheduled_end_at: datetime
    data_source_type: str  # always "SIMULATED"
    connector_version: str


@dataclass
class DelayForecastDTO:
    """Rule-based delay forecast from ForecastAdapter."""
    train_run_id: str
    corridor_id: str
    forecast_delay_minutes: int
    confidence: str  # "LOW" | "MEDIUM" | "HIGH" — not a statistical guarantee
    data_source_type: str  # always "SIMULATED"
    connector_version: str


# ── Adapter interface definitions ─────────────────────────────────────────────

@runtime_checkable
class TmsAdapter(Protocol):
    """
    Train Movement System adapter.

    Provides simulated train position snapshots for a corridor at a given
    simulation timestamp.  Does NOT connect to real TMS.
    """

    def fetch_train_positions(
        self, corridor_id: str, sim_time: datetime
    ) -> list[TrainPositionDTO]: ...


@runtime_checkable
class SmmsAdapter(Protocol):
    """
    Signal & Maintenance Management System adapter.

    Returns a simulated list of open maintenance defects for a corridor.
    Does NOT connect to real SMMS.
    """

    def fetch_maintenance_defects(self, corridor_id: str) -> list[DefectDTO]: ...


@runtime_checkable
class TdmsAdapter(Protocol):
    """
    Train Delay Management System adapter.

    Returns simulated delay events within a time window for a corridor.
    Does NOT connect to real TDMS.
    """

    def fetch_delay_events(
        self, corridor_id: str, from_time: datetime, to_time: datetime
    ) -> list[DelayEventDTO]: ...


@runtime_checkable
class CoaAdapter(Protocol):
    """
    Controller of Availability adapter.

    SAFETY (D-06): Returns crew and equipment AVAILABILITY WINDOWS only.
    This adapter does NOT grant block permission, does NOT issue operational
    instructions, and does NOT connect to any real COA system.
    Every response carries data_source_type="SIMULATED".
    """

    def fetch_crew_availability(
        self, department_id: str, from_time: datetime, to_time: datetime
    ) -> list[CrewSlotDTO]: ...

    def fetch_equipment_availability(
        self, equipment_id: str, from_time: datetime, to_time: datetime
    ) -> list[EquipmentSlotDTO]: ...


@runtime_checkable
class TimetableAdapter(Protocol):
    """
    Timetable adapter.

    Provides scheduled train run data for a corridor and service date.
    May use a static public timetable snapshot or simulated data.
    Does NOT connect to real NTES or PRS.
    """

    def fetch_timetable(
        self, corridor_id: str, service_date: date
    ) -> list[TrainRunDTO]: ...


@runtime_checkable
class ForecastAdapter(Protocol):
    """
    Train delay forecast adapter.

    Returns a rule-based simulated delay forecast.  Explicitly labelled
    SIMULATED — this is not a trained ML prediction unless documented as such.
    Does NOT connect to real forecast systems.
    """

    def fetch_delay_forecast(
        self, train_run_id: str, corridor_id: str
    ) -> DelayForecastDTO: ...
