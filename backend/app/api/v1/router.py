"""
API v1 root router.

Each feature module registers its own sub-router here.
Milestone 0: health endpoints only.
"""

from fastapi import APIRouter

from app.api.v1.endpoints import (
    ai_priority,
    auth,
    health,
    maintenance,
    reference,
    scheduling,
    simulation,
)

api_router = APIRouter()

# Health / readiness — no auth required
api_router.include_router(health.router)

# Authentication & current user
api_router.include_router(auth.router, prefix="/auth", tags=["auth"])

# Reference data (corridors, stations, sections, trains, routes, departments, resources, tasks, assets)
api_router.include_router(reference.router, tags=["reference"])

# Train operations and deterministic simulation
api_router.include_router(simulation.router, tags=["simulation"])

# Maintenance tasks, assets, imports, and audit history
api_router.include_router(maintenance.router, tags=["maintenance"])

# AI priority rules and synthetic-label model
api_router.include_router(ai_priority.router, tags=["ai-prioritisation"])

# Schedule runs, validation, and draft state
api_router.include_router(scheduling.router, tags=["scheduling"])
