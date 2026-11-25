"""Read-only application and scheduler settings."""

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.api.v1.endpoints.health import APP_VERSION, migration_heads
from app.core.auth import get_current_user
from app.core.config import settings
from app.core.database import get_db
from app.models.entities import User
from app.scheduling.types import (
    DEFAULT_MIN_WINDOW_MINUTES,
    DEFAULT_SAFETY_BUFFER_MINUTES,
    ObjectiveWeights,
)
from app.schemas.schemas import SchedulerDefaultsResponse, SystemSettingsResponse

router = APIRouter(tags=["settings"])


@router.get("/settings/system", response_model=SystemSettingsResponse)
def get_system_settings(
    db: Session = Depends(get_db),
    _actor: User = Depends(get_current_user),
) -> SystemSettingsResponse:
    current_heads, expected_heads = migration_heads(db.connection())
    migration_state = "CURRENT" if current_heads == expected_heads else "PENDING"
    defaults = ObjectiveWeights()
    return SystemSettingsResponse(
        app_version=APP_VERSION,
        environment=settings.app_env,
        api_status="ok",
        database_status="connected",
        readiness_status="READY" if migration_state == "CURRENT" else "MIGRATIONS_PENDING",
        migration_state=migration_state,
        current_migration_heads=current_heads,
        expected_migration_heads=expected_heads,
        connector_backend=settings.connector_backend,
        scheduler_defaults=SchedulerDefaultsResponse(
            default_time_limit_seconds=settings.scheduler_time_limit_seconds,
            max_time_limit_seconds=settings.scheduler_max_time_limit_seconds,
            safety_buffer_minutes=DEFAULT_SAFETY_BUFFER_MINUTES,
            minimum_window_minutes=DEFAULT_MIN_WINDOW_MINUTES,
            window_edge_proximity_minutes=defaults.window_edge_proximity_minutes,
            default_objective_weights={
                "priority": defaults.priority,
                "disruption": defaults.disruption,
                "block_fragmentation": defaults.block_fragmentation,
                "overdue_bonus": defaults.overdue_bonus,
                "critical_bonus": defaults.critical_bonus,
            },
            thresholds={
                "low_utilisation_pct": settings.alert_low_utilisation_threshold_pct,
                "asset_health_pct": settings.asset_health_threshold,
                "on_time_delay_minutes": settings.dashboard_on_time_delay_threshold_minutes,
            },
        ),
    )
