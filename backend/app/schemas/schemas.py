"""
Pydantic schemas for Auth, Reference Data, and Maintenance entities.
"""

import uuid
from datetime import date, datetime
from typing import Annotated, Any, Literal

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    StrictBool,
    StrictInt,
    field_validator,
    model_validator,
)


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


class AdminUserResponse(BaseModel):
    id: uuid.UUID
    email: str
    full_name: str | None
    role: str
    department_id: uuid.UUID | None
    department_name: str | None
    is_active: bool


class AdminUserCreateRequest(BaseModel):
    email: str = Field(min_length=3, max_length=255)
    full_name: str | None = Field(default=None, max_length=160)
    role: Literal["ADMIN", "PLANNER", "DEPARTMENT_COORDINATOR", "REVIEWER"]
    department_id: uuid.UUID | None = None
    password: str = Field(min_length=12)

    @field_validator("email")
    @classmethod
    def normalize_email(cls, value: str) -> str:
        normalized = value.strip().lower()
        if normalized.count("@") != 1 or any(character.isspace() for character in normalized):
            raise ValueError("email must be a valid email address")
        local_part, domain = normalized.split("@")
        if not local_part or "." not in domain or domain.startswith(".") or domain.endswith("."):
            raise ValueError("email must be a valid email address")
        return normalized

    @field_validator("full_name")
    @classmethod
    def normalize_full_name(cls, value: str | None) -> str | None:
        if value is None:
            return None
        normalized = value.strip()
        return normalized or None

    @field_validator("password")
    @classmethod
    def validate_password_policy(cls, value: str) -> str:
        if not any(character.isupper() for character in value):
            raise ValueError("password must contain an uppercase letter")
        if not any(character.islower() for character in value):
            raise ValueError("password must contain a lowercase letter")
        if not any(character.isdigit() for character in value):
            raise ValueError("password must contain a digit")
        if len(value.encode("utf-8")) > 72:
            raise ValueError("password must not exceed 72 UTF-8 bytes")
        return value


class AdminUserStatusRequest(BaseModel):
    is_active: StrictBool


class SchedulerDefaultsResponse(BaseModel):
    default_time_limit_seconds: int
    max_time_limit_seconds: int
    safety_buffer_minutes: int
    minimum_window_minutes: int
    window_edge_proximity_minutes: int
    default_objective_weights: dict[str, int]
    thresholds: dict[str, float | int]


class SystemSettingsResponse(BaseModel):
    app_version: str
    environment: str
    api_status: str
    database_status: str
    readiness_status: Literal["READY", "MIGRATIONS_PENDING"]
    migration_state: Literal["CURRENT", "PENDING"]
    current_migration_heads: list[str]
    expected_migration_heads: list[str]
    connector_backend: str
    scheduler_defaults: SchedulerDefaultsResponse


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
    earliest_start_at: datetime | None = None
    latest_finish_at: datetime | None = None
    external_reference: str | None = None


class MaintenanceTaskCreate(BaseModel):
    title: str
    description: str | None = None
    department_id: uuid.UUID
    asset_id: uuid.UUID
    section_id: uuid.UUID
    defect_category: str
    severity: str
    urgency: str
    estimated_duration_minutes: int
    due_at: datetime | None = None
    reported_at: datetime | None = None
    required_skills: list[str] | None = None
    required_equipment: list[str] | None = None
    compatible_group_key: str | None = None
    earliest_start_at: datetime | None = None
    latest_finish_at: datetime | None = None


class MaintenanceTaskUpdate(BaseModel):
    title: str | None = None
    description: str | None = None
    department_id: uuid.UUID | None = None
    asset_id: uuid.UUID | None = None
    section_id: uuid.UUID | None = None
    defect_category: str | None = None
    severity: str | None = None
    urgency: str | None = None
    estimated_duration_minutes: int | None = None
    due_at: datetime | None = None
    reported_at: datetime | None = None
    required_skills: list[str] | None = None
    required_equipment: list[str] | None = None
    compatible_group_key: str | None = None
    earliest_start_at: datetime | None = None
    latest_finish_at: datetime | None = None


class MaintenanceStatusUpdate(BaseModel):
    status: str


class AssetCreate(BaseModel):
    asset_code: str
    asset_type: str
    name: str
    section_id: uuid.UUID
    station_id: uuid.UUID | None = None
    criticality: str = "MEDIUM"
    condition_score: float | None = None
    last_inspected_at: datetime | None = None


class AuditLogResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    actor_user_id: uuid.UUID | None
    action: str
    entity_type: str
    entity_id: uuid.UUID | None
    before_data: dict[str, Any] | None
    after_data: dict[str, Any] | None
    created_at: datetime


class PriorityRunRequest(BaseModel):
    task_ids: list[uuid.UUID] | None = None
    selected_task_ids: list[uuid.UUID] | None = None
    as_of: datetime | None = None


class ScheduleObjectiveWeightsRequest(BaseModel):
    priority: StrictInt = Field(default=100, ge=0)
    disruption: StrictInt = Field(default=30, ge=0)
    block_fragmentation: StrictInt = Field(default=15, ge=0)
    overdue_bonus: StrictInt | None = Field(default=None, ge=0)
    critical_bonus: StrictInt | None = Field(default=None, ge=0)


class ScheduleRunRequest(BaseModel):
    corridor_id: uuid.UUID
    planning_start_at: datetime
    planning_end_at: datetime
    task_ids: list[uuid.UUID] = Field(default_factory=list)
    time_limit_seconds: int | None = Field(default=None, gt=0)
    objective_weights: ScheduleObjectiveWeightsRequest = Field(
        default_factory=ScheduleObjectiveWeightsRequest
    )
    scenario_id: uuid.UUID | None = None
    planning_horizon: Literal["DAY", "WEEK", "MONTH"] = "DAY"

    @model_validator(mode="after")
    def validate_schedule_range(self):
        start = self.planning_start_at
        end = self.planning_end_at
        if start.tzinfo is None or start.utcoffset() is None:
            raise ValueError("planning_start_at must include a timezone")
        if end.tzinfo is None or end.utcoffset() is None:
            raise ValueError("planning_end_at must include a timezone")
        if end <= start:
            raise ValueError("planning_end_at must be after planning_start_at")
        max_days = {"DAY": 1, "WEEK": 7, "MONTH": 31}[self.planning_horizon]
        if (end - start).total_seconds() > max_days * 24 * 60 * 60:
            raise ValueError(
                f"planning range cannot exceed the {self.planning_horizon} horizon"
            )
        if len(self.task_ids) != len(set(self.task_ids)):
            raise ValueError("task_ids must not contain duplicates")
        priority_weight = self.objective_weights.priority
        for field_name in ("overdue_bonus", "critical_bonus"):
            bonus = getattr(self.objective_weights, field_name)
            if bonus is not None and bonus > priority_weight:
                raise ValueError(f"{field_name} cannot exceed the priority weight")
        return self


class TrainDelayAdjustment(BaseModel):
    kind: Literal["TRAIN_DELAY_ADJUSTMENT"]
    train_run_id: str = Field(min_length=1, max_length=200)
    delta_minutes: StrictInt = Field(ge=-1440, le=1440)


class TaskDurationChange(BaseModel):
    kind: Literal["TASK_DURATION_CHANGE"]
    task_id: uuid.UUID
    duration_minutes: StrictInt = Field(ge=1, le=1440)


class ResourceUnavailableChange(BaseModel):
    kind: Literal["RESOURCE_UNAVAILABLE"]
    resource_id: uuid.UUID
    from_: datetime = Field(alias="from")
    to: datetime

    @model_validator(mode="after")
    def validate_interval(self):
        if (
            self.from_.tzinfo is None
            or self.from_.utcoffset() is None
            or self.to.tzinfo is None
            or self.to.utcoffset() is None
            or self.to <= self.from_
        ):
            raise ValueError(
                "resource unavailable range must be a valid timezone-aware interval"
            )
        return self


class WindowClosedChange(BaseModel):
    kind: Literal["WINDOW_CLOSED"]
    section_id: uuid.UUID
    from_: datetime = Field(alias="from")
    to: datetime

    @model_validator(mode="after")
    def validate_interval(self):
        if (
            self.from_.tzinfo is None
            or self.from_.utcoffset() is None
            or self.to.tzinfo is None
            or self.to.utcoffset() is None
            or self.to <= self.from_
        ):
            raise ValueError(
                "window closed range must be a valid timezone-aware interval"
            )
        return self


class TaskPriorityChange(BaseModel):
    kind: Literal["TASK_PRIORITY_CHANGE"]
    task_id: uuid.UUID
    priority_score: float = Field(ge=0, le=100, allow_inf_nan=False)


WhatIfChange = Annotated[
    TrainDelayAdjustment
    | TaskDurationChange
    | ResourceUnavailableChange
    | WindowClosedChange
    | TaskPriorityChange,
    Field(discriminator="kind"),
]


class WhatIfRequest(BaseModel):
    changes: list[WhatIfChange] = Field(min_length=1)
    change_penalty: StrictInt | None = Field(default=None, ge=0, le=1_000_000)


class ConflictStatusUpdate(BaseModel):
    status: Literal["OPEN", "RESOLVED", "DISMISSED"]
    comment: str | None = Field(default=None, max_length=1000)

    @model_validator(mode="after")
    def validate_status_comment(self):
        if self.comment is not None:
            normalized = self.comment.strip()
            object.__setattr__(self, "comment", normalized or None)
        if self.status == "DISMISSED" and not self.comment:
            raise ValueError("comment is required when status is DISMISSED")
        return self


class ScheduleTimelineSection(BaseModel):
    id: uuid.UUID
    code: str
    name: str
    display_order: int


class ScheduleTimelineWindow(BaseModel):
    window_id: str
    section_id: uuid.UUID
    starts_at: datetime
    ends_at: datetime
    disruption_cost: int
    nearby_high_impact_train_ids: list[str]


class ScheduleTimelineOccupancy(BaseModel):
    section_id: uuid.UUID
    train_run_id: str
    train_number: str | None
    raw_starts_at: datetime
    raw_ends_at: datetime
    buffered_starts_at: datetime
    buffered_ends_at: datetime
    high_impact: bool


class ScheduleTimelineResponse(BaseModel):
    schedule_run_id: uuid.UUID
    planning_start_at: datetime
    planning_end_at: datetime
    planning_horizon: Literal["DAY", "WEEK", "MONTH"]
    snapshot_created_at: datetime
    from_at: datetime
    to_at: datetime
    sections: list[ScheduleTimelineSection]
    candidate_windows: list[ScheduleTimelineWindow]
    occupancies: list[ScheduleTimelineOccupancy]
    priorities: dict[str, Any]
    high_impact_definition: str
    data_status: Literal["SIMULATED"] = "SIMULATED"
    provenance: dict[str, Any]


class ApprovalSubmitResponse(BaseModel):
    schedule_run_id: uuid.UUID
    review_status: Literal["SUBMITTED"]
    submitted_by: uuid.UUID
    submitted_at: datetime
    demo_disclaimer: str = (
        "Demo approval only — not a railway operational authorisation. "
        "Requires authorised operational review."
    )


class ApprovalDecisionRequest(BaseModel):
    schedule_run_id: uuid.UUID
    decision: Literal["APPROVED", "REJECTED", "CHANGES_REQUESTED"]
    comment: str | None = Field(default=None, max_length=1000)

    @model_validator(mode="after")
    def validate_decision_comment(self):
        if self.comment is not None:
            normalized = self.comment.strip()
            object.__setattr__(self, "comment", normalized or None)
        if self.decision in {"REJECTED", "CHANGES_REQUESTED"} and not self.comment:
            raise ValueError(f"comment is required when decision is {self.decision}")
        return self


class ApprovalResponse(BaseModel):
    id: uuid.UUID
    schedule_run_id: uuid.UUID
    reviewer_id: uuid.UUID
    decision: Literal["APPROVED", "REJECTED", "CHANGES_REQUESTED"]
    comment: str | None
    decided_at: datetime
    demo_disclaimer: str = (
        "Demo approval only — not a railway operational authorisation. "
        "Requires authorised operational review."
    )


class ApprovalQueueResponse(BaseModel):
    items: list[dict[str, Any]]
    page: int
    page_size: int
    total: int
    demo_disclaimer: str = (
        "Demo approval only — not a railway operational authorisation. "
        "Requires authorised operational review."
    )


class ApprovalHistoryResponse(BaseModel):
    items: list[ApprovalResponse]
    demo_disclaimer: str = (
        "Demo approval only — not a railway operational authorisation. "
        "Requires authorised operational review."
    )


class AlertStatusUpdate(BaseModel):
    status: Literal["ACKNOWLEDGED", "RESOLVED"]
    comment: str | None = Field(default=None, max_length=1000)


class PriorityExplanationFactor(BaseModel):
    factor: str
    value: str | int | float
    normalized_value: float
    contribution: float
    reason: str


class PriorityResultResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    task_id: uuid.UUID
    score: float
    priority_band: str
    model_type: str
    model_version: str
    feature_values: dict[str, Any] | None = None
    explanation: list[dict[str, Any]]
    rule_reference: dict[str, Any] | None = None
    notices: list[str] = Field(default_factory=list)
    data_status: str = "SIMULATED"
    created_at: datetime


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


class SectionLiveStatus(BaseModel):
    section_id: uuid.UUID
    section_code: str
    status: Literal[
        "NORMAL", "OCCUPIED", "PLANNED_MAINTENANCE", "ACTIVE_MAINTENANCE", "RESTRICTED"
    ]
    train_ids: list[str] = Field(default_factory=list)
    active_block_ids: list[uuid.UUID] = Field(default_factory=list)
    planned_block_ids: list[uuid.UUID] = Field(default_factory=list)


class WorksiteMarkerResponse(BaseModel):
    task_id: uuid.UUID
    task_code: str
    task_title: str
    section_id: uuid.UUID
    section_code: str
    asset_id: uuid.UUID | None = None
    asset_name: str | None = None
    department_code: str
    priority_band: str
    priority_score: float | int
    block_id: uuid.UUID
    window_starts_at: datetime
    window_ends_at: datetime
    is_active: bool
    coordinates: list[float]  # [lat, lon]


class CorridorLiveStatusResponse(BaseModel):
    corridor_id: uuid.UUID
    at: datetime
    source_schedule_run_id: uuid.UUID | None = None
    source_schedule_run_name: str | None = None
    data_status: str = "DERIVED"
    provenance_note: str = "DERIVED from simulation and the latest proposal"
    sections: list[SectionLiveStatus]
    maintenance_worksites: list[WorksiteMarkerResponse]
