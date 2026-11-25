"""
Health and readiness endpoints.

GET /health  — liveness probe; no DB required.
GET /ready   — readiness probe; verifies DB connectivity.

Both are unauthenticated.
"""

import logging
from pathlib import Path

from alembic.config import Config
from alembic.migration import MigrationContext
from alembic.script import ScriptDirectory
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel
from sqlalchemy import create_engine, text

from app.core.config import settings

logger = logging.getLogger(__name__)
router = APIRouter(tags=["health"])
APP_VERSION = "0.1.0"


# ── Response schemas ──────────────────────────────────────────────────────────


class HealthResponse(BaseModel):
    status: str
    version: str
    environment: str


class ReadyResponse(BaseModel):
    status: str
    database: str
    current_migration_heads: list[str]
    expected_migration_heads: list[str]


def migration_heads(connection) -> tuple[list[str], list[str]]:
    backend_dir = Path(__file__).resolve().parents[4]
    config = Config()
    config.set_main_option("script_location", str(backend_dir / "migrations"))
    expected = ScriptDirectory.from_config(config).get_heads()
    current = MigrationContext.configure(connection).get_current_heads()
    return sorted(current), sorted(expected)


# ── Endpoints ─────────────────────────────────────────────────────────────────


@router.get(
    "/health",
    response_model=HealthResponse,
    summary="Liveness probe",
    description="Returns 200 when the API process is running. Does not check the database.",
)
def health() -> HealthResponse:
    return HealthResponse(
        status="ok",
        version=APP_VERSION,
        environment=settings.app_env,
    )


@router.get(
    "/ready",
    response_model=ReadyResponse,
    summary="Readiness probe",
    description=(
        "Returns 200 when the API can reach the database. "
        "Returns 503 if the database is unavailable."
    ),
)
def ready() -> ReadyResponse:
    """Verify database connectivity and that all repository migrations exist."""
    try:
        engine = create_engine(settings.database_url, pool_pre_ping=True)
        with engine.connect() as conn:
            conn.execute(text("SELECT 1"))
            current_heads, expected_heads = migration_heads(conn)
        engine.dispose()
    except Exception as exc:
        logger.warning("Readiness check failed: %s", exc)
        raise HTTPException(
            status_code=503,
            detail={
                "error": {
                    "code": "DATABASE_UNAVAILABLE",
                    "message": "Database is not reachable.",
                    "details": [],
                }
            },
        ) from exc
    if current_heads != expected_heads:
        raise HTTPException(
            status_code=503,
            detail={
                "error": {
                    "code": "DATABASE_MIGRATIONS_PENDING",
                    "message": "Database migrations are pending.",
                    "details": [
                        {
                            "current_migration_heads": current_heads,
                            "expected_migration_heads": expected_heads,
                        }
                    ],
                }
            },
        )
    return ReadyResponse(
        status="ok",
        database="connected",
        current_migration_heads=current_heads,
        expected_migration_heads=expected_heads,
    )
