"""
Health and readiness endpoints.

GET /health  — liveness probe; no DB required.
GET /ready   — readiness probe; verifies DB connectivity.

Both are unauthenticated.
"""

import logging

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel
from sqlalchemy import create_engine, text

from app.core.config import settings

logger = logging.getLogger(__name__)
router = APIRouter(tags=["health"])


# ── Response schemas ──────────────────────────────────────────────────────────

class HealthResponse(BaseModel):
    status: str
    version: str
    environment: str


class ReadyResponse(BaseModel):
    status: str
    database: str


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
        version="0.1.0",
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
    """
    Attempt a simple SELECT 1 to verify database connectivity.
    Uses a short-lived engine — the full connection pool is established
    in Milestone 1 when SQLAlchemy models are added.
    """
    try:
        engine = create_engine(settings.database_url, pool_pre_ping=True)
        with engine.connect() as conn:
            conn.execute(text("SELECT 1"))
        engine.dispose()
        return ReadyResponse(status="ok", database="connected")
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
