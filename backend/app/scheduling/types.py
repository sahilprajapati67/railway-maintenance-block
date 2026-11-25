"""Data types for SIMPLIFIED DEMO CONSTRAINTS, not Indian Railways rules."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime

DEFAULT_SAFETY_BUFFER_MINUTES = 5
DEFAULT_MIN_WINDOW_MINUTES = 30


@dataclass(frozen=True)
class RouteEdgeInput:
    section_id: str
    length_m: float


@dataclass(frozen=True)
class TrainRunInput:
    train_run_id: str
    scheduled_start_at: datetime
    scheduled_end_at: datetime
    route_edges: tuple[RouteEdgeInput, ...]
    simulated_delay_minutes: int = 0
    speed_kmph: float | None = None
    high_impact: bool = False
    train_number: str | None = None


@dataclass(frozen=True)
class OccupancyInterval:
    section_id: str
    starts_at: datetime
    ends_at: datetime
    train_run_id: str
    high_impact: bool = False


@dataclass(frozen=True)
class CandidateWindow:
    window_id: str
    section_id: str
    starts_at: datetime
    ends_at: datetime
    disruption_cost: int = 0
    nearby_high_impact_train_ids: tuple[str, ...] = ()


@dataclass(frozen=True)
class TaskInput:
    task_id: str
    section_id: str
    department_id: str
    duration_minutes: int
    priority_score: float
    priority_band: str = "MEDIUM"
    is_overdue: bool = False
    required_skills: tuple[str, ...] = ()
    required_equipment: tuple[str, ...] = ()
    compatible_group_key: str | None = None
    earliest_start_at: datetime | None = None
    latest_finish_at: datetime | None = None
    asset_section_id: str | None = None
    due_at: datetime | None = None
    reported_at: datetime | None = None
    task_code: str = ""
    asset_id: str | None = None


@dataclass(frozen=True)
class ResourceInput:
    resource_id: str
    department_id: str
    resource_type: str
    capacity: int
    skills: tuple[str, ...] = ()
    is_available: bool = True


@dataclass(frozen=True)
class ResourceAvailabilityInput:
    resource_id: str
    starts_at: datetime
    ends_at: datetime
    status: str = "AVAILABLE"


@dataclass(frozen=True)
class ObjectiveWeights:
    priority: int = 100
    disruption: int = 30
    block_fragmentation: int = 15
    overdue_bonus: int = 10
    critical_bonus: int = 10
    score_scale: int = 100
    fragmentation_unit_minutes: int = 15
    window_edge_proximity_minutes: int = 15


@dataclass(frozen=True)
class SchedulingProblem:
    planning_start_at: datetime
    planning_end_at: datetime
    tasks: tuple[TaskInput, ...]
    candidate_windows: tuple[CandidateWindow, ...]
    occupancies: tuple[OccupancyInterval, ...]
    resources: tuple[ResourceInput, ...]
    resource_availability: tuple[ResourceAvailabilityInput, ...]
    compatible_department_pairs: frozenset[tuple[str, str]] = frozenset()
    required_task_ids: frozenset[str] = frozenset()
    missing_traffic_section_ids: frozenset[str] = frozenset()
    safety_buffer_minutes: int = DEFAULT_SAFETY_BUFFER_MINUTES
    objective_weights: ObjectiveWeights = field(default_factory=ObjectiveWeights)
    section_ids: frozenset[str] = frozenset()
    min_window_minutes: int = DEFAULT_MIN_WINDOW_MINUTES
    raw_train_runs: tuple[TrainRunInput, ...] = ()


@dataclass(frozen=True)
class Assignment:
    task_id: str
    section_id: str
    window_id: str
    starts_at: datetime
    ends_at: datetime
    resource_ids: tuple[str, ...] = ()


@dataclass(frozen=True)
class ValidationViolation:
    code: str
    message: str
    task_ids: tuple[str, ...] = ()
    section_id: str | None = None
    resource_id: str | None = None
    train_run_id: str | None = None
    starts_at: datetime | None = None
    ends_at: datetime | None = None
    hard: bool = True

    def as_dict(self) -> dict:
        return {
            "code": self.code,
            "message": self.message,
            "task_ids": list(self.task_ids),
            "section_id": self.section_id,
            "resource_id": self.resource_id,
            "train_run_id": self.train_run_id,
            "starts_at": self.starts_at.isoformat() if self.starts_at else None,
            "ends_at": self.ends_at.isoformat() if self.ends_at else None,
            "hard": self.hard,
        }


@dataclass(frozen=True)
class ValidationResult:
    is_valid: bool
    violations: tuple[ValidationViolation, ...] = ()

    def as_dict(self) -> dict:
        hard_violations = [v for v in self.violations if v.hard]
        return {
            "is_valid": self.is_valid and not hard_violations,
            "hard_constraint_violations": len(hard_violations),
            "violations": [violation.as_dict() for violation in self.violations],
        }


@dataclass(frozen=True)
class SchedulerResult:
    solver_status: str
    assignments: tuple[Assignment, ...]
    unassigned_task_ids: tuple[str, ...]
    solve_time_ms: int
    objective_value: int | None
    validation: ValidationResult
    model_build_time_ms: int = 0
    validation_time_ms: int = 0
    algorithm_time_ms: int = 0

    @property
    def is_valid(self) -> bool:
        return (
            self.solver_status in {"OPTIMAL", "FEASIBLE"} and self.validation.is_valid
        )

    def as_dict(self) -> dict:
        return {
            "solver_status": self.solver_status,
            "assignments": [
                {
                    "task_id": item.task_id,
                    "section_id": item.section_id,
                    "window_id": item.window_id,
                    "starts_at": item.starts_at.isoformat(),
                    "ends_at": item.ends_at.isoformat(),
                    "resource_ids": list(item.resource_ids),
                }
                for item in self.assignments
            ],
            "unassigned_task_ids": list(self.unassigned_task_ids),
            "solve_time_ms": self.solve_time_ms,
            "objective_value": self.objective_value,
            "model_build_time_ms": self.model_build_time_ms,
            "validation_time_ms": self.validation_time_ms,
            "algorithm_time_ms": self.algorithm_time_ms,
            "validation": self.validation.as_dict(),
            "is_valid": self.is_valid,
            "data_status": "SIMULATED",
        }
