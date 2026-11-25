"""
SQLAlchemy 2.x ORM models for all RailSync entities.
Source of Truth:
- 05_DATABASE_SCHEMA.md
- 11_DECISIONS.md (D-05 parent_run_id, D-07 alerts table, D-04/D-08 KPIs, D-10 constraints)
"""

import uuid
from datetime import date, datetime
from typing import Any

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Date,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    SmallInteger,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base
from app.models.base import (
    ProvenanceMixin,
    TimestampMixin,
    UUIDPrimaryKeyMixin,
    utc_now,
)

# ═══════════════════════════════════════════════════════════════════════════════
# 3.1 users & 3.2 departments
# ═══════════════════════════════════════════════════════════════════════════════


class Department(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    __tablename__ = "departments"
    __table_args__ = (
        CheckConstraint(
            "code IN ('ENG', 'TRD', 'SNT')",
            name="chk_department_code_valid",
        ),
    )

    code: Mapped[str] = mapped_column(
        String(10), unique=True, nullable=False
    )  # ENG, TRD, SNT
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)

    users: Mapped[list["User"]] = relationship("User", back_populates="department")
    tasks: Mapped[list["MaintenanceTask"]] = relationship(
        "MaintenanceTask", back_populates="department"
    )
    resources: Mapped[list["Resource"]] = relationship(
        "Resource", back_populates="department"
    )


class User(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    __tablename__ = "users"
    __table_args__ = (
        CheckConstraint(
            "role IN ('ADMIN', 'PLANNER', 'DEPARTMENT_COORDINATOR', 'REVIEWER')",
            name="chk_user_role_valid",
        ),
    )

    email: Mapped[str] = mapped_column(
        String(255), unique=True, nullable=False, index=True
    )
    password_hash: Mapped[str] = mapped_column(Text, nullable=False)
    full_name: Mapped[str | None] = mapped_column(String(160), nullable=True)
    role: Mapped[str] = mapped_column(
        String(30), nullable=False
    )  # ADMIN, PLANNER, DEPARTMENT_COORDINATOR, REVIEWER
    department_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("departments.id", ondelete="SET NULL"),
        nullable=True,
    )
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)

    department: Mapped[Department | None] = relationship(
        "Department", back_populates="users"
    )
    approvals: Mapped[list["Approval"]] = relationship(
        "Approval", back_populates="reviewer"
    )
    created_schedules: Mapped[list["ScheduleRun"]] = relationship(
        "ScheduleRun",
        back_populates="creator",
        foreign_keys="[ScheduleRun.created_by]",
    )


# ═══════════════════════════════════════════════════════════════════════════════
# 3.3 stations, 3.4 corridors, 3.5 railway_sections, 3.6 assets
# ═══════════════════════════════════════════════════════════════════════════════


class Station(Base, UUIDPrimaryKeyMixin, TimestampMixin, ProvenanceMixin):
    __tablename__ = "stations"
    __table_args__ = (
        CheckConstraint(
            "data_source_type IN ('PUBLIC_REFERENCE', 'SIMULATED', 'MANUAL_DEMO', 'DERIVED')",
            name="chk_stations_data_source_type",
        ),
    )

    code: Mapped[str] = mapped_column(
        String(20), unique=True, nullable=False, index=True
    )
    name: Mapped[str] = mapped_column(String(160), nullable=False)
    latitude: Mapped[float] = mapped_column(Float, nullable=False)
    longitude: Mapped[float] = mapped_column(Float, nullable=False)
    zone_name: Mapped[str | None] = mapped_column(String(100), nullable=True)
    division_name: Mapped[str | None] = mapped_column(String(100), nullable=True)

    from_sections: Mapped[list["RailwaySection"]] = relationship(
        "RailwaySection",
        foreign_keys="[RailwaySection.from_station_id]",
        back_populates="from_station",
    )
    to_sections: Mapped[list["RailwaySection"]] = relationship(
        "RailwaySection",
        foreign_keys="[RailwaySection.to_station_id]",
        back_populates="to_station",
    )


class Corridor(Base, UUIDPrimaryKeyMixin, TimestampMixin, ProvenanceMixin):
    __tablename__ = "corridors"
    __table_args__ = (
        CheckConstraint(
            "data_source_type IN ('PUBLIC_REFERENCE', 'SIMULATED', 'MANUAL_DEMO', 'DERIVED')",
            name="chk_corridors_data_source_type",
        ),
    )

    code: Mapped[str] = mapped_column(String(40), unique=True, nullable=False)
    name: Mapped[str] = mapped_column(String(160), nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    region_label: Mapped[str | None] = mapped_column(String(160), nullable=True)
    is_demo: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)

    sections: Mapped[list["RailwaySection"]] = relationship(
        "RailwaySection", back_populates="corridor"
    )
    routes: Mapped[list["Route"]] = relationship("Route", back_populates="corridor")
    schedule_runs: Mapped[list["ScheduleRun"]] = relationship(
        "ScheduleRun", back_populates="corridor"
    )
    alerts: Mapped[list["Alert"]] = relationship("Alert", back_populates="corridor")


class RailwaySection(Base, UUIDPrimaryKeyMixin, TimestampMixin, ProvenanceMixin):
    __tablename__ = "railway_sections"
    __table_args__ = (
        UniqueConstraint(
            "corridor_id", "section_code", name="uq_corridor_section_code"
        ),
        CheckConstraint(
            "status IN ('NORMAL', 'OCCUPIED', 'MAINTENANCE', 'RESTRICTED')",
            name="chk_section_status_valid",
        ),
        CheckConstraint(
            "data_source_type IN ('PUBLIC_REFERENCE', 'SIMULATED', 'MANUAL_DEMO', 'DERIVED')",
            name="chk_sections_data_source_type",
        ),
        Index("idx_railway_sections_corridor_section", "corridor_id", "section_code"),
    )

    corridor_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("corridors.id", ondelete="CASCADE"),
        nullable=False,
    )
    from_station_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("stations.id", ondelete="RESTRICT"),
        nullable=False,
    )
    to_station_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("stations.id", ondelete="RESTRICT"),
        nullable=False,
    )
    section_code: Mapped[str] = mapped_column(String(50), nullable=False)
    distance_km: Mapped[float] = mapped_column(Numeric(8, 3), nullable=False)
    track_count: Mapped[int] = mapped_column(SmallInteger, default=1, nullable=False)
    geometry: Mapped[dict[str, Any] | None] = mapped_column(JSONB, nullable=True)
    geometry_source: Mapped[str | None] = mapped_column(String(100), nullable=True)
    status: Mapped[str] = mapped_column(
        String(30), default="NORMAL", nullable=False
    )  # NORMAL, OCCUPIED, MAINTENANCE, RESTRICTED

    corridor: Mapped[Corridor] = relationship("Corridor", back_populates="sections")
    from_station: Mapped[Station] = relationship(
        "Station", foreign_keys=[from_station_id], back_populates="from_sections"
    )
    to_station: Mapped[Station] = relationship(
        "Station", foreign_keys=[to_station_id], back_populates="to_sections"
    )
    assets: Mapped[list["Asset"]] = relationship("Asset", back_populates="section")
    blocks: Mapped[list["MaintenanceBlock"]] = relationship(
        "MaintenanceBlock", back_populates="section"
    )


class Asset(Base, UUIDPrimaryKeyMixin, TimestampMixin, ProvenanceMixin):
    __tablename__ = "assets"
    __table_args__ = (
        CheckConstraint(
            "asset_type IN ('TRACK', 'BRIDGE', 'OHE', 'SIGNAL', 'TRACK_CIRCUIT', 'COMMUNICATION')",
            name="chk_asset_type_valid",
        ),
        CheckConstraint(
            "criticality IN ('LOW', 'MEDIUM', 'HIGH', 'CRITICAL')",
            name="chk_asset_criticality_valid",
        ),
        CheckConstraint(
            "condition_score IS NULL OR (condition_score >= 0 AND condition_score <= 100)",
            name="chk_asset_condition_score_bounds",
        ),
        CheckConstraint(
            "data_source_type IN ('PUBLIC_REFERENCE', 'SIMULATED', 'MANUAL_DEMO', 'DERIVED')",
            name="chk_assets_data_source_type",
        ),
    )

    asset_code: Mapped[str] = mapped_column(String(50), unique=True, nullable=False)
    asset_type: Mapped[str] = mapped_column(String(40), nullable=False)
    name: Mapped[str] = mapped_column(String(160), nullable=False)
    section_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("railway_sections.id", ondelete="CASCADE"),
        nullable=False,
    )
    station_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("stations.id", ondelete="SET NULL"),
        nullable=True,
    )
    criticality: Mapped[str] = mapped_column(
        String(20), default="MEDIUM", nullable=False
    )  # LOW, MEDIUM, HIGH, CRITICAL
    condition_score: Mapped[float | None] = mapped_column(
        Numeric(5, 2), nullable=True
    )  # 0-100 (higher = healthier per D-04)
    last_inspected_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )

    section: Mapped[RailwaySection] = relationship(
        "RailwaySection", back_populates="assets"
    )
    tasks: Mapped[list["MaintenanceTask"]] = relationship(
        "MaintenanceTask", back_populates="asset"
    )


# ═══════════════════════════════════════════════════════════════════════════════
# 3.7 trains, 3.8 routes, 3.9 route_edges, 3.10 route_stops, 3.11 train_runs, 3.12 train_position_snapshots
# ═══════════════════════════════════════════════════════════════════════════════


class Train(Base, UUIDPrimaryKeyMixin, TimestampMixin, ProvenanceMixin):
    __tablename__ = "trains"
    __table_args__ = (
        CheckConstraint(
            "train_type IN ('EXPRESS', 'PASSENGER', 'SUBURBAN', 'GOODS', 'DEMO')",
            name="chk_train_type_valid",
        ),
        CheckConstraint(
            "data_source_type IN ('PUBLIC_REFERENCE', 'SIMULATED', 'MANUAL_DEMO', 'DERIVED')",
            name="chk_trains_data_source_type",
        ),
    )

    train_number: Mapped[str] = mapped_column(String(20), unique=True, nullable=False)
    train_name: Mapped[str] = mapped_column(String(160), nullable=False)
    train_type: Mapped[str] = mapped_column(
        String(40), nullable=False
    )  # EXPRESS, PASSENGER, SUBURBAN, GOODS, DEMO
    is_simulated: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)

    train_runs: Mapped[list["TrainRun"]] = relationship(
        "TrainRun", back_populates="train"
    )


class Route(Base, UUIDPrimaryKeyMixin, TimestampMixin, ProvenanceMixin):
    __tablename__ = "routes"
    __table_args__ = (
        CheckConstraint(
            "data_source_type IN ('PUBLIC_REFERENCE', 'SIMULATED', 'MANUAL_DEMO', 'DERIVED')",
            name="chk_routes_data_source_type",
        ),
    )

    code: Mapped[str] = mapped_column(String(50), unique=True, nullable=False)
    name: Mapped[str] = mapped_column(String(160), nullable=False)
    corridor_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("corridors.id", ondelete="CASCADE"),
        nullable=False,
    )
    geometry: Mapped[dict[str, Any] | None] = mapped_column(JSONB, nullable=True)
    total_distance_km: Mapped[float] = mapped_column(Numeric(10, 3), nullable=False)

    corridor: Mapped[Corridor] = relationship("Corridor", back_populates="routes")
    edges: Mapped[list["RouteEdge"]] = relationship(
        "RouteEdge", back_populates="route", order_by="RouteEdge.sequence_no"
    )
    stops: Mapped[list["RouteStop"]] = relationship(
        "RouteStop", back_populates="route", order_by="RouteStop.sequence_no"
    )
    train_runs: Mapped[list["TrainRun"]] = relationship(
        "TrainRun", back_populates="route"
    )


class RouteEdge(Base, UUIDPrimaryKeyMixin):
    __tablename__ = "route_edges"
    __table_args__ = (
        UniqueConstraint("route_id", "sequence_no", name="uq_route_edge_sequence"),
        CheckConstraint("length_m > 0", name="chk_route_edge_length_positive"),
        CheckConstraint(
            "direction IN ('UP', 'DOWN', 'BOTH', 'NA')",
            name="chk_route_edge_direction_valid",
        ),
    )

    route_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("routes.id", ondelete="CASCADE"), nullable=False
    )
    sequence_no: Mapped[int] = mapped_column(Integer, nullable=False)
    section_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("railway_sections.id", ondelete="SET NULL"),
        nullable=True,
    )
    from_station_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("stations.id", ondelete="SET NULL"),
        nullable=True,
    )
    to_station_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("stations.id", ondelete="SET NULL"),
        nullable=True,
    )
    geometry: Mapped[dict[str, Any] | None] = mapped_column(JSONB, nullable=True)
    length_m: Mapped[float] = mapped_column(Numeric(12, 2), nullable=False)
    direction: Mapped[str] = mapped_column(
        String(10), default="UP", nullable=False
    )  # UP, DOWN, BOTH, NA

    route: Mapped[Route] = relationship("Route", back_populates="edges")


class RouteStop(Base, UUIDPrimaryKeyMixin):
    __tablename__ = "route_stops"
    __table_args__ = (
        UniqueConstraint("route_id", "sequence_no", name="uq_route_stop_sequence"),
    )

    route_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("routes.id", ondelete="CASCADE"), nullable=False
    )
    station_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("stations.id", ondelete="RESTRICT"),
        nullable=False,
    )
    sequence_no: Mapped[int] = mapped_column(Integer, nullable=False)
    arrival_offset_minutes: Mapped[int | None] = mapped_column(Integer, nullable=True)
    departure_offset_minutes: Mapped[int | None] = mapped_column(Integer, nullable=True)
    distance_from_origin_km: Mapped[float | None] = mapped_column(
        Numeric(10, 3), nullable=True
    )

    route: Mapped[Route] = relationship("Route", back_populates="stops")
    station: Mapped[Station] = relationship("Station")


class TrainRun(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    __tablename__ = "train_runs"
    __table_args__ = (
        CheckConstraint(
            "scheduled_end_at > scheduled_start_at", name="chk_train_run_time_order"
        ),
        CheckConstraint(
            "status IN ('SCHEDULED', 'RUNNING', 'COMPLETED', 'CANCELLED')",
            name="chk_train_run_status_valid",
        ),
        CheckConstraint(
            "data_source_type IN ('PUBLIC_REFERENCE', 'SIMULATED', 'MANUAL_DEMO', 'DERIVED')",
            name="chk_train_runs_data_source_type",
        ),
        Index("idx_train_runs_date_status", "service_date", "status"),
    )

    train_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("trains.id", ondelete="CASCADE"), nullable=False
    )
    route_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("routes.id", ondelete="RESTRICT"), nullable=False
    )
    service_date: Mapped[date] = mapped_column(Date, nullable=False)
    scheduled_start_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False
    )
    scheduled_end_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False
    )
    simulated_delay_minutes: Mapped[int] = mapped_column(
        Integer, default=0, nullable=False
    )
    status: Mapped[str] = mapped_column(
        String(20), default="SCHEDULED", nullable=False
    )  # SCHEDULED, RUNNING, COMPLETED, CANCELLED
    data_source_type: Mapped[str] = mapped_column(
        String(30), default="SIMULATED", nullable=False
    )

    train: Mapped[Train] = relationship("Train", back_populates="train_runs")
    route: Mapped[Route] = relationship("Route", back_populates="train_runs")
    snapshots: Mapped[list["TrainPositionSnapshot"]] = relationship(
        "TrainPositionSnapshot", back_populates="train_run"
    )


class TrainPositionSnapshot(Base, UUIDPrimaryKeyMixin):
    __tablename__ = "train_position_snapshots"
    __table_args__ = (
        CheckConstraint(
            "data_source_type IN ('PUBLIC_REFERENCE', 'SIMULATED', 'MANUAL_DEMO', 'DERIVED')",
            name="chk_train_snapshots_data_source_type",
        ),
        Index("idx_train_snapshots_run_time", "train_run_id", "simulation_time"),
    )

    train_run_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("train_runs.id", ondelete="CASCADE"),
        nullable=False,
    )
    simulation_time: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False
    )
    progress_m: Mapped[float] = mapped_column(Numeric(12, 2), nullable=False)
    current_edge_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("route_edges.id", ondelete="SET NULL"),
        nullable=True,
    )
    latitude: Mapped[float] = mapped_column(Float, nullable=False)
    longitude: Mapped[float] = mapped_column(Float, nullable=False)
    bearing_deg: Mapped[float] = mapped_column(
        Numeric(6, 2), default=0.0, nullable=False
    )
    speed_kmph: Mapped[float] = mapped_column(
        Numeric(6, 2), default=0.0, nullable=False
    )
    next_station_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("stations.id", ondelete="SET NULL"),
        nullable=True,
    )
    simulated_delay_minutes: Mapped[int] = mapped_column(
        Integer, default=0, nullable=False
    )
    data_source_type: Mapped[str] = mapped_column(
        String(30), default="SIMULATED", nullable=False
    )

    train_run: Mapped[TrainRun] = relationship("TrainRun", back_populates="snapshots")


# ═══════════════════════════════════════════════════════════════════════════════
# 3.13 maintenance_tasks, 3.14 resources, 3.15 resource_availability, 3.16 maintenance_blocks
# ═══════════════════════════════════════════════════════════════════════════════


class MaintenanceTask(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    __tablename__ = "maintenance_tasks"
    __table_args__ = (
        CheckConstraint(
            "estimated_duration_minutes > 0", name="chk_task_duration_positive"
        ),
        CheckConstraint(
            "severity IN ('LOW', 'MEDIUM', 'HIGH', 'CRITICAL')",
            name="chk_task_severity_valid",
        ),
        CheckConstraint(
            "urgency IN ('ROUTINE', 'SOON', 'URGENT', 'IMMEDIATE')",
            name="chk_task_urgency_valid",
        ),
        CheckConstraint(
            "status IN ('OPEN', 'ASSESSED', 'SCHEDULED', 'IN_PROGRESS', 'COMPLETED', 'CANCELLED')",
            name="chk_task_status_valid",
        ),
        CheckConstraint(
            "data_source_type IN ('PUBLIC_REFERENCE', 'SIMULATED', 'MANUAL_DEMO', 'DERIVED')",
            name="chk_tasks_data_source_type",
        ),
        Index("idx_tasks_status_dept_severity", "status", "department_id", "severity"),
        Index("idx_tasks_section_due", "section_id", "due_at"),
    )

    task_code: Mapped[str] = mapped_column(String(40), unique=True, nullable=False)
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    department_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("departments.id", ondelete="RESTRICT"),
        nullable=False,
    )
    asset_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("assets.id", ondelete="CASCADE"), nullable=False
    )
    section_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("railway_sections.id", ondelete="CASCADE"),
        nullable=False,
    )
    defect_category: Mapped[str] = mapped_column(String(60), nullable=False)
    severity: Mapped[str] = mapped_column(
        String(20), nullable=False
    )  # LOW, MEDIUM, HIGH, CRITICAL
    urgency: Mapped[str] = mapped_column(
        String(20), nullable=False
    )  # ROUTINE, SOON, URGENT, IMMEDIATE
    status: Mapped[str] = mapped_column(
        String(30), default="OPEN", nullable=False
    )  # OPEN, ASSESSED, SCHEDULED, IN_PROGRESS, COMPLETED, CANCELLED
    estimated_duration_minutes: Mapped[int] = mapped_column(Integer, nullable=False)
    due_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    reported_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, nullable=False
    )
    required_skills: Mapped[list[str] | None] = mapped_column(JSONB, nullable=True)
    required_equipment: Mapped[list[str] | None] = mapped_column(JSONB, nullable=True)
    compatible_group_key: Mapped[str | None] = mapped_column(String(80), nullable=True)
    external_reference: Mapped[str | None] = mapped_column(
        String(100), unique=True, nullable=True
    )
    earliest_start_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    latest_finish_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    data_source_type: Mapped[str] = mapped_column(
        String(30), default="SIMULATED", nullable=False
    )

    department: Mapped[Department] = relationship("Department", back_populates="tasks")
    asset: Mapped[Asset] = relationship("Asset", back_populates="tasks")
    section: Mapped[RailwaySection] = relationship("RailwaySection")
    priority_results: Mapped[list["PriorityResult"]] = relationship(
        "PriorityResult", back_populates="task"
    )
    assignments: Mapped[list["ScheduleAssignment"]] = relationship(
        "ScheduleAssignment", back_populates="task"
    )


class Resource(Base, UUIDPrimaryKeyMixin, TimestampMixin, ProvenanceMixin):
    __tablename__ = "resources"
    __table_args__ = (
        CheckConstraint(
            "resource_type IN ('CREW', 'EQUIPMENT', 'VEHICLE')",
            name="chk_resource_type_valid",
        ),
        CheckConstraint(
            "capacity > 0",
            name="chk_resource_capacity_positive",
        ),
        CheckConstraint(
            "data_source_type IN ('PUBLIC_REFERENCE', 'SIMULATED', 'MANUAL_DEMO', 'DERIVED')",
            name="chk_resources_data_source_type",
        ),
    )

    resource_code: Mapped[str] = mapped_column(String(50), unique=True, nullable=False)
    name: Mapped[str] = mapped_column(String(160), nullable=False)
    resource_type: Mapped[str] = mapped_column(
        String(30), nullable=False
    )  # CREW, EQUIPMENT, VEHICLE
    department_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("departments.id", ondelete="RESTRICT"),
        nullable=False,
    )
    capacity: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    skills: Mapped[list[str] | None] = mapped_column(JSONB, nullable=True)
    is_available: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)

    department: Mapped[Department] = relationship(
        "Department", back_populates="resources"
    )
    availability_windows: Mapped[list["ResourceAvailability"]] = relationship(
        "ResourceAvailability", back_populates="resource"
    )


class ResourceAvailability(Base, UUIDPrimaryKeyMixin):
    __tablename__ = "resource_availability"
    __table_args__ = (
        CheckConstraint(
            "available_to > available_from", name="chk_resource_availability_time_order"
        ),
        CheckConstraint(
            "availability_status IN ('AVAILABLE', 'UNAVAILABLE', 'ASSIGNED')",
            name="chk_resource_availability_status_valid",
        ),
    )

    resource_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("resources.id", ondelete="CASCADE"),
        nullable=False,
    )
    available_from: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False
    )
    available_to: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False
    )
    availability_status: Mapped[str] = mapped_column(
        String(20), default="AVAILABLE", nullable=False
    )  # AVAILABLE, UNAVAILABLE, ASSIGNED
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)

    resource: Mapped[Resource] = relationship(
        "Resource", back_populates="availability_windows"
    )


class MaintenanceBlock(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    __tablename__ = "maintenance_blocks"
    __table_args__ = (
        CheckConstraint("ends_at > starts_at", name="chk_block_time_order"),
        CheckConstraint(
            "block_type IN ('CANDIDATE', 'PROPOSED', 'APPROVED_DEMO')",
            name="chk_block_type_valid",
        ),
        CheckConstraint(
            "status IN ('AVAILABLE', 'PROPOSED', 'APPROVED', 'CANCELLED')",
            name="chk_block_status_valid",
        ),
        CheckConstraint(
            "data_source_type IN ('PUBLIC_REFERENCE', 'SIMULATED', 'MANUAL_DEMO', 'DERIVED')",
            name="chk_blocks_data_source_type",
        ),
        Index("idx_blocks_section_times", "section_id", "starts_at", "ends_at"),
    )

    block_code: Mapped[str] = mapped_column(String(50), nullable=False)
    section_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("railway_sections.id", ondelete="CASCADE"),
        nullable=False,
    )
    starts_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    ends_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    block_type: Mapped[str] = mapped_column(
        String(30), default="CANDIDATE", nullable=False
    )  # CANDIDATE, PROPOSED, APPROVED_DEMO
    status: Mapped[str] = mapped_column(
        String(30), default="AVAILABLE", nullable=False
    )  # AVAILABLE, PROPOSED, APPROVED, CANCELLED
    source_schedule_run_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("schedule_runs.id", ondelete="SET NULL"),
        nullable=True,
    )
    data_source_type: Mapped[str] = mapped_column(
        String(30), default="SIMULATED", nullable=False
    )

    section: Mapped[RailwaySection] = relationship(
        "RailwaySection", back_populates="blocks"
    )
    assignments: Mapped[list["ScheduleAssignment"]] = relationship(
        "ScheduleAssignment", back_populates="block"
    )


# ═══════════════════════════════════════════════════════════════════════════════
# 3.17 priority_results, 3.18 schedule_runs, 3.19 schedule_assignments, 3.20 scheduling_conflicts
# ═══════════════════════════════════════════════════════════════════════════════


class PriorityResult(Base, UUIDPrimaryKeyMixin):
    __tablename__ = "priority_results"
    __table_args__ = (
        CheckConstraint(
            "score >= 0 AND score <= 100", name="chk_priority_score_bounds"
        ),
        CheckConstraint(
            "priority_band IN ('LOW', 'MEDIUM', 'HIGH', 'CRITICAL')",
            name="chk_priority_band_valid",
        ),
        CheckConstraint(
            "model_type IN ('RULE_BASED', 'ML')",
            name="chk_priority_model_type_valid",
        ),
    )

    task_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("maintenance_tasks.id", ondelete="CASCADE"),
        nullable=False,
    )
    score: Mapped[float] = mapped_column(Numeric(5, 2), nullable=False)  # 0-100
    priority_band: Mapped[str] = mapped_column(
        String(20), nullable=False
    )  # LOW, MEDIUM, HIGH, CRITICAL
    model_type: Mapped[str] = mapped_column(
        String(30), nullable=False
    )  # RULE_BASED, ML
    model_version: Mapped[str] = mapped_column(String(80), nullable=False)
    feature_values: Mapped[dict[str, Any] | None] = mapped_column(JSONB, nullable=True)
    explanation: Mapped[dict[str, Any] | None] = mapped_column(JSONB, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, nullable=False
    )

    task: Mapped[MaintenanceTask] = relationship(
        "MaintenanceTask", back_populates="priority_results"
    )


class ScheduleRun(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    __tablename__ = "schedule_runs"
    __table_args__ = (
        CheckConstraint(
            "planning_end_at > planning_start_at",
            name="chk_schedule_planning_time_order",
        ),
        CheckConstraint(
            "status IN ('QUEUED', 'RUNNING', 'OPTIMAL', 'FEASIBLE', 'INFEASIBLE', 'UNKNOWN', 'FAILED')",
            name="chk_schedule_run_status_valid",
        ),
        CheckConstraint(
            "validation_status IN ('NOT_RUN', 'VALID', 'INVALID')",
            name="chk_schedule_run_validation_status_valid",
        ),
        CheckConstraint(
            "review_status IN ('NONE', 'DRAFT', 'SUBMITTED', 'APPROVED', 'REJECTED', 'CHANGES_REQUESTED')",
            name="chk_schedule_run_review_status_valid",
        ),
        CheckConstraint(
            "data_source_type IN ('SIMULATED', 'MANUAL_DEMO', 'DERIVED', 'MIXED')",
            name="chk_schedule_run_data_source_valid",
        ),
        Index("idx_schedule_runs_corridor_created", "corridor_id", "created_at"),
    )

    name: Mapped[str] = mapped_column(String(160), nullable=False)
    corridor_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("corridors.id", ondelete="CASCADE"),
        nullable=False,
    )
    parent_run_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("schedule_runs.id", ondelete="SET NULL"),
        nullable=True,
    )
    planning_start_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False
    )
    planning_end_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False
    )
    status: Mapped[str] = mapped_column(
        String(30), default="QUEUED", nullable=False
    )  # QUEUED, RUNNING, OPTIMAL, FEASIBLE, INFEASIBLE, UNKNOWN, FAILED
    validation_status: Mapped[str] = mapped_column(
        String(20), default="NOT_RUN", server_default="NOT_RUN", nullable=False
    )
    review_status: Mapped[str] = mapped_column(
        String(30), default="NONE", server_default="NONE", nullable=False
    )
    solver_name: Mapped[str | None] = mapped_column(String(40), nullable=True)
    solver_version: Mapped[str | None] = mapped_column(String(80), nullable=True)
    objective_value: Mapped[float | None] = mapped_column(Numeric(14, 3), nullable=True)
    solve_time_ms: Mapped[int | None] = mapped_column(Integer, nullable=True)
    total_time_ms: Mapped[int | None] = mapped_column(Integer, nullable=True)
    data_source_type: Mapped[str] = mapped_column(
        String(30), default="MIXED", server_default="MIXED", nullable=False
    )
    input_snapshot: Mapped[dict[str, Any] | None] = mapped_column(JSONB, nullable=True)
    configuration: Mapped[dict[str, Any] | None] = mapped_column(JSONB, nullable=True)
    created_by: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    submitted_by: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    submitted_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )

    corridor: Mapped[Corridor] = relationship(
        "Corridor", back_populates="schedule_runs"
    )
    creator: Mapped[User | None] = relationship(
        "User",
        back_populates="created_schedules",
        foreign_keys=[created_by],
    )
    parent_run: Mapped["ScheduleRun | None"] = relationship(
        "ScheduleRun", remote_side="ScheduleRun.id", back_populates="what_if_copies"
    )
    what_if_copies: Mapped[list["ScheduleRun"]] = relationship(
        "ScheduleRun", back_populates="parent_run"
    )
    assignments: Mapped[list["ScheduleAssignment"]] = relationship(
        "ScheduleAssignment",
        back_populates="schedule_run",
        cascade="all, delete-orphan",
    )
    conflicts: Mapped[list["SchedulingConflict"]] = relationship(
        "SchedulingConflict",
        back_populates="schedule_run",
        cascade="all, delete-orphan",
    )
    approvals: Mapped[list["Approval"]] = relationship(
        "Approval", back_populates="schedule_run"
    )


class ScheduleAssignment(Base, UUIDPrimaryKeyMixin):
    __tablename__ = "schedule_assignments"
    __table_args__ = (
        UniqueConstraint(
            "schedule_run_id", "task_id", name="uq_schedule_assignment_task"
        ),
        CheckConstraint("ends_at > starts_at", name="chk_assignment_time_order"),
        CheckConstraint(
            "validation_status IN ('VALID', 'INVALID', 'WARNING')",
            name="chk_assignment_validation_status_valid",
        ),
        Index("idx_assignments_run_id", "schedule_run_id"),
    )

    schedule_run_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("schedule_runs.id", ondelete="CASCADE"),
        nullable=False,
    )
    task_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("maintenance_tasks.id", ondelete="CASCADE"),
        nullable=False,
    )
    block_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("maintenance_blocks.id", ondelete="CASCADE"),
        nullable=False,
    )
    starts_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    ends_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    assigned_resource_ids: Mapped[list[str] | None] = mapped_column(
        JSONB, nullable=True
    )
    assignment_score: Mapped[float | None] = mapped_column(
        Numeric(10, 3), nullable=True
    )
    validation_status: Mapped[str] = mapped_column(
        String(20), default="VALID", nullable=False
    )

    schedule_run: Mapped[ScheduleRun] = relationship(
        "ScheduleRun", back_populates="assignments"
    )
    task: Mapped[MaintenanceTask] = relationship(
        "MaintenanceTask", back_populates="assignments"
    )
    block: Mapped[MaintenanceBlock] = relationship(
        "MaintenanceBlock", back_populates="assignments"
    )


class SchedulingConflict(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    __tablename__ = "scheduling_conflicts"
    __table_args__ = (
        CheckConstraint(
            "severity IN ('WARNING', 'CRITICAL')", name="chk_conflict_severity_valid"
        ),
        CheckConstraint(
            "status IN ('OPEN', 'RESOLVED', 'DISMISSED')",
            name="chk_conflict_status_valid",
        ),
        CheckConstraint(
            "status <> 'DISMISSED' OR "
            "(status_comment IS NOT NULL AND length(btrim(status_comment)) > 0)",
            name="chk_conflict_dismissed_comment",
        ),
        Index("idx_conflicts_run_status", "schedule_run_id", "status"),
    )

    schedule_run_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("schedule_runs.id", ondelete="CASCADE"),
        nullable=False,
    )
    conflict_type: Mapped[str] = mapped_column(String(50), nullable=False)
    severity: Mapped[str] = mapped_column(
        String(20), nullable=False
    )  # WARNING, CRITICAL
    task_ids: Mapped[list[str] | None] = mapped_column(JSONB, nullable=True)
    reason_code: Mapped[str | None] = mapped_column(String(50), nullable=True)
    category: Mapped[str | None] = mapped_column(String(80), nullable=True)
    train_run_ids: Mapped[list[str] | None] = mapped_column(JSONB, nullable=True)
    section_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("railway_sections.id", ondelete="SET NULL"),
        nullable=True,
    )
    starts_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    ends_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    description: Mapped[str] = mapped_column(Text, nullable=False)
    suggested_resolution: Mapped[str | None] = mapped_column(Text, nullable=True)
    status: Mapped[str] = mapped_column(
        String(20), default="OPEN", nullable=False
    )  # OPEN, RESOLVED, DISMISSED
    status_comment: Mapped[str | None] = mapped_column(Text, nullable=True)
    status_updated_by: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )
    status_updated_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )

    schedule_run: Mapped[ScheduleRun] = relationship(
        "ScheduleRun", back_populates="conflicts"
    )
    section: Mapped[RailwaySection | None] = relationship("RailwaySection")


# ═══════════════════════════════════════════════════════════════════════════════
# 3.21 approvals, 3.22 audit_logs, 3.23 simulation_scenarios
# ═══════════════════════════════════════════════════════════════════════════════


class Approval(Base, UUIDPrimaryKeyMixin):
    __tablename__ = "approvals"
    __table_args__ = (
        CheckConstraint(
            "decision IN ('APPROVED', 'REJECTED', 'CHANGES_REQUESTED')",
            name="chk_approval_decision_valid",
        ),
    )

    schedule_run_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("schedule_runs.id", ondelete="CASCADE"),
        nullable=False,
    )
    reviewer_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="RESTRICT"), nullable=False
    )
    decision: Mapped[str] = mapped_column(
        String(20), nullable=False
    )  # APPROVED, REJECTED, CHANGES_REQUESTED
    comment: Mapped[str | None] = mapped_column(Text, nullable=True)
    decided_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, nullable=False
    )

    schedule_run: Mapped[ScheduleRun] = relationship(
        "ScheduleRun", back_populates="approvals"
    )
    reviewer: Mapped[User] = relationship("User", back_populates="approvals")


class AuditLog(Base, UUIDPrimaryKeyMixin):
    __tablename__ = "audit_logs"

    actor_user_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    action: Mapped[str] = mapped_column(String(100), nullable=False)
    entity_type: Mapped[str] = mapped_column(String(80), nullable=False)
    entity_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), nullable=True
    )
    before_data: Mapped[dict[str, Any] | None] = mapped_column(JSONB, nullable=True)
    after_data: Mapped[dict[str, Any] | None] = mapped_column(JSONB, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, nullable=False
    )


class SimulationScenario(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    __tablename__ = "simulation_scenarios"

    name: Mapped[str] = mapped_column(String(160), nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    seed: Mapped[int] = mapped_column(Integer, default=42, nullable=False)
    simulation_start_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, nullable=False
    )
    speed_multiplier: Mapped[float] = mapped_column(
        Numeric(5, 2), default=1.0, nullable=False
    )
    scenario_config: Mapped[dict[str, Any] | None] = mapped_column(JSONB, nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)


# ═══════════════════════════════════════════════════════════════════════════════
# Decision D-07: alerts table
# ═══════════════════════════════════════════════════════════════════════════════


class Alert(Base, UUIDPrimaryKeyMixin):
    __tablename__ = "alerts"
    __table_args__ = (
        CheckConstraint(
            "category IN ('TRAIN_DELAY_BLOCK_IMPACT', 'RESOURCE_SHORTAGE', 'OVERDUE_CRITICAL_TASK', 'BLOCK_CONFLICT', 'LOW_UTILISATION', 'SOLVER_INFEASIBLE')",
            name="chk_alert_category_valid",
        ),
        CheckConstraint(
            "severity IN ('WARNING', 'CRITICAL')", name="chk_alert_severity_valid"
        ),
        CheckConstraint(
            "status IN ('OPEN', 'ACKNOWLEDGED', 'RESOLVED')",
            name="chk_alert_status_valid",
        ),
        CheckConstraint(
            "data_source_type IN ('PUBLIC_REFERENCE', 'SIMULATED', 'MANUAL_DEMO', 'DERIVED')",
            name="chk_alerts_data_source_type",
        ),
        UniqueConstraint("deduplication_key", name="uq_alerts_deduplication_key"),
        Index(
            "idx_alerts_corridor_status_created", "corridor_id", "status", "created_at"
        ),
    )

    corridor_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("corridors.id", ondelete="CASCADE"),
        nullable=False,
    )
    schedule_run_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("schedule_runs.id", ondelete="SET NULL"),
        nullable=True,
    )
    category: Mapped[str] = mapped_column(
        String(60), nullable=False
    )  # TRAIN_DELAY_BLOCK_IMPACT, RESOURCE_SHORTAGE, OVERDUE_CRITICAL_TASK, BLOCK_CONFLICT, LOW_UTILISATION, SOLVER_INFEASIBLE
    severity: Mapped[str] = mapped_column(
        String(20), nullable=False
    )  # WARNING, CRITICAL
    message: Mapped[str] = mapped_column(Text, nullable=False)
    status: Mapped[str] = mapped_column(
        String(20), default="OPEN", nullable=False
    )  # OPEN, ACKNOWLEDGED, RESOLVED
    deduplication_key: Mapped[str] = mapped_column(String(64), nullable=False)
    payload: Mapped[dict[str, Any] | None] = mapped_column(JSONB, nullable=True)
    data_source_type: Mapped[str] = mapped_column(
        String(30), default="SIMULATED", nullable=False
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, nullable=False
    )

    corridor: Mapped[Corridor] = relationship("Corridor", back_populates="alerts")
    schedule_run: Mapped[ScheduleRun | None] = relationship("ScheduleRun")
