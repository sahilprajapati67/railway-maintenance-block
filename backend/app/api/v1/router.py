"""
API v1 root router.

Each feature module registers its own sub-router here.
Milestone 0: health endpoints only.
"""

from fastapi import APIRouter

from app.api.v1.endpoints import (
    admin_users,
    ai_priority,
    approvals,
    auth,
    dashboard,
    data_simulation,
    health,
    maintenance,
    reference,
    reports,
    scheduling,
    settings,
    simulation,
)

api_router = APIRouter()

# Health / readiness — no auth required
api_router.include_router(health.router)

# Authentication & current user
api_router.include_router(auth.router, prefix="/auth", tags=["auth"])
api_router.include_router(settings.router)
api_router.include_router(admin_users.router)

# Reference data (corridors, stations, sections, trains, routes, departments, resources, tasks, assets)
api_router.include_router(reference.router, tags=["reference"])

# Train operations and deterministic simulation
api_router.include_router(simulation.router, tags=["simulation"])
api_router.include_router(data_simulation.router, tags=["data-sources"])

# Maintenance tasks, assets, imports, and audit history
api_router.include_router(maintenance.router, tags=["maintenance"])

# AI priority rules and synthetic-label model
api_router.include_router(ai_priority.router, tags=["ai-prioritisation"])

# Schedule runs, validation, and draft state
api_router.include_router(scheduling.router, tags=["scheduling"])

# Schedule submission and demo approval workflow
api_router.include_router(approvals.router, tags=["approvals"])

# Dashboard alerts, operational KPIs, and report exports
api_router.include_router(dashboard.router, tags=["dashboard"])
api_router.include_router(reports.router, tags=["reports"])
