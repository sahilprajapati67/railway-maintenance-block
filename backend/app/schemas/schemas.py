"""
Pydantic schemas for Auth, Reference Data, and Maintenance entities.
"""

import uuid
from datetime import date, datetime
from typing import Any

from pydantic import BaseModel, ConfigDict


# ── Generic Pagination Wrapper ────────────────────────────────────────────────
class PaginatedResponse[T](BaseModel):
    items: list[T]
    page: int
    page_size: int
    total: int


# ── Auth Schemas ──────────────────────────────────────────────────────────────
class LoginRequest(BaseModel):
    email: str
    password: str


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    role: str | None = None
    data_status: str = "SIMULATED"


class UserResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    email: str
    full_name: str | None
    role: str
    department_id: uuid.UUID | None
    is_active: bool


# ── Reference Schemas ─────────────────────────────────────────────────────────
class StationResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    code: str
    name: str
    latitude: float
    longitude: float
    zone_name: str | None
    division_name: str | None
    data_source_type: str


class CorridorResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    code: str
    name: str
    description: str | None
    region_label: str | None
    is_demo: bool
    data_source_type: str


class CorridorMapResponse(BaseModel):
    corridor_id: uuid.UUID
    name: str
    data_status: str = "SIMULATED"
    attribution: list[str] = ["RailSync Synthetic Demo Corridor - Public Domain"]
    geojson: dict[str, Any]
    stations: list[StationResponse]
    sections: list[dict[str, Any]]


class RailwaySectionResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    corridor_id: uuid.UUID
    from_station_id: uuid.UUID
    to_station_id: uuid.UUID
    section_code: str
    distance_km: float
    track_count: int
    geometry: dict[str, Any] | None
    geometry_source: str | None
    status: str
    data_source_type: str


class TrainResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    train_number: str
    train_name: str
    train_type: str
    is_simulated: bool
    data_source_type: str


class RouteStopResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    station_id: uuid.UUID
    sequence_no: int
    arrival_offset_minutes: int | None
    departure_offset_minutes: int | None
    distance_from_origin_km: float | None


class RouteEdgeResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    sequence_no: int
    section_id: uuid.UUID | None
    from_station_id: uuid.UUID | None
    to_station_id: uuid.UUID | None
    length_m: float
    cumulative_length_m: float | None = None
    direction: str
    geometry: dict[str, Any] | None


class RouteDetailResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    code: str
    name: str
    corridor_id: uuid.UUID
    geometry: dict[str, Any] | None = None
    total_distance_km: float
    data_source_type: str
    stops: list[RouteStopResponse]
    edges: list[RouteEdgeResponse]


class DepartmentResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    code: str
    name: str
    description: str | None


class ResourceResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    resource_code: str
    name: str
    resource_type: str
    department_id: uuid.UUID
    capacity: int
    skills: list[str] | None
    is_available: bool
    data_source_type: str


class AssetResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    asset_code: str
    asset_type: str
    name: str
    section_id: uuid.UUID
    station_id: uuid.UUID | None
    criticality: str
    condition_score: float | None
    last_inspected_at: datetime | None
    data_source_type: str


class MaintenanceTaskResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    task_code: str
    title: str
    description: str | None
    department_id: uuid.UUID
    asset_id: uuid.UUID
    section_id: uuid.UUID
    defect_category: str
    severity: str
    urgency: str
    status: str
    estimated_duration_minutes: int
    due_at: datetime | None
    reported_at: datetime
    required_skills: list[str] | None
    required_equipment: list[str] | None
    compatible_group_key: str | None
    data_source_type: str


class SimulationStateResponse(BaseModel):
    scenario_id: uuid.UUID
    status: str
    simulation_time: datetime
    speed_multiplier: float
    data_status: str = "SIMULATED"


class SimulationSpeedRequest(BaseModel):
    speed_multiplier: float


class SimulationSeekRequest(BaseModel):
    simulation_time: datetime


class TrainRunResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    train_id: uuid.UUID
    route_id: uuid.UUID
    service_date: date
    scheduled_start_at: datetime
    scheduled_end_at: datetime
    status: str
    simulated_delay_minutes: int
    data_source_type: str


class TrainPositionResponse(BaseModel):
    train_run_id: uuid.UUID
    latitude: float
    longitude: float
    bearing_deg: float
    progress_m: float
    speed_kmph: float
    next_station_id: uuid.UUID | None
    simulated_delay_minutes: int
    current_edge_id: uuid.UUID | None
    simulation_time: datetime
    data_status: str = "SIMULATED"
