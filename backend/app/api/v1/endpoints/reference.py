"""
Reference Data Endpoints:
- GET /corridors
- GET /corridors/{id}
- GET /corridors/{id}/map
- GET /stations
- GET /sections
- GET /trains
- GET /routes/{id}
- GET /departments
- GET /resources
- GET /maintenance/tasks
- GET /maintenance/assets
All endpoints paginated with max page_size=100 and protected by auth.
"""

import uuid
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.auth import get_current_user
from app.core.database import get_db
from app.models.entities import (
    Asset,
    Corridor,
    Department,
    MaintenanceTask,
    RailwaySection,
    Resource,
    Station,
    Train,
    User,
)
from app.repositories.entities import RouteRepository
from app.repositories.reference import CorridorRepository
from app.schemas.schemas import (
    AssetResponse,
    CorridorMapResponse,
    CorridorResponse,
    DepartmentResponse,
    MaintenanceTaskResponse,
    PaginatedResponse,
    RailwaySectionResponse,
    ResourceResponse,
    RouteDetailResponse,
    StationResponse,
    TrainResponse,
)

router = APIRouter(tags=["reference_and_maintenance"])


def apply_pagination(
    query, db: Session, page: int, page_size: int
) -> tuple[list[Any], int]:
    page_size = min(max(1, page_size), 100)
    page = max(1, page)
    total = db.scalar(select(func.count()).select_from(query.subquery())) or 0
    items = db.execute(query.offset((page - 1) * page_size).limit(page_size)).scalars().all()
    return list(items), total


# ── Corridors ─────────────────────────────────────────────────────────────────
@router.get("/corridors", response_model=PaginatedResponse[CorridorResponse])
def list_corridors(
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    db: Session = Depends(get_db),
    _user: User = Depends(get_current_user),
):
    query = select(Corridor)
    items, total = apply_pagination(query, db, page, page_size)
    return PaginatedResponse(
        items=[CorridorResponse.model_validate(c) for c in items],
        page=page,
        page_size=page_size,
        total=total,
    )


@router.get("/corridors/{corridor_id}", response_model=CorridorResponse)
def get_corridor(
    corridor_id: uuid.UUID,
    db: Session = Depends(get_db),
    _user: User = Depends(get_current_user),
):
    corr = CorridorRepository(db).get_by_id(corridor_id)
    if not corr:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"error": {"code": "NOT_FOUND", "message": "Corridor not found", "details": []}},
        )
    return CorridorResponse.model_validate(corr)


@router.get("/corridors/{corridor_id}/map", response_model=CorridorMapResponse)
def get_corridor_map(
    corridor_id: uuid.UUID,
    db: Session = Depends(get_db),
    _user: User = Depends(get_current_user),
):
    corr = CorridorRepository(db).get_by_id(corridor_id)
    if not corr:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"error": {"code": "NOT_FOUND", "message": "Corridor not found", "details": []}},
        )

    sections = db.execute(select(RailwaySection).where(RailwaySection.corridor_id == corridor_id)).scalars().all()
    # Stations linked to this corridor's sections
    station_ids = set()
    for sec in sections:
        station_ids.add(sec.from_station_id)
        station_ids.add(sec.to_station_id)
    stations = db.execute(select(Station).where(Station.id.in_(station_ids))).scalars().all() if station_ids else []

    # GeoJSON FeatureCollection
    features = []
    for s in stations:
        features.append({
            "type": "Feature",
            "geometry": {"type": "Point", "coordinates": [s.longitude, s.latitude]},
            "properties": {"feature_type": "station", "station_code": s.code, "station_name": s.name},
        })
    for sec in sections:
        if sec.geometry:
            features.append(sec.geometry)

    geojson = {"type": "FeatureCollection", "features": features}

    return CorridorMapResponse(
        corridor_id=corr.id,
        name=corr.name,
        data_status="SIMULATED",
        attribution=["RailSync Synthetic Demo Corridor - Public Domain"],
        geojson=geojson,
        stations=[StationResponse.model_validate(s) for s in stations],
        sections=[{"section_code": sec.section_code, "distance_km": float(sec.distance_km), "status": sec.status} for sec in sections],
    )


# ── Stations ──────────────────────────────────────────────────────────────────
@router.get("/stations", response_model=PaginatedResponse[StationResponse])
def list_stations(
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    db: Session = Depends(get_db),
    _user: User = Depends(get_current_user),
):
    query = select(Station)
    items, total = apply_pagination(query, db, page, page_size)
    return PaginatedResponse(
        items=[StationResponse.model_validate(s) for s in items],
        page=page,
        page_size=page_size,
        total=total,
    )


# ── Railway Sections ──────────────────────────────────────────────────────────
@router.get("/sections", response_model=PaginatedResponse[RailwaySectionResponse])
def list_sections(
    corridor_id: uuid.UUID | None = None,
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    db: Session = Depends(get_db),
    _user: User = Depends(get_current_user),
):
    query = select(RailwaySection)
    if corridor_id:
        query = query.where(RailwaySection.corridor_id == corridor_id)
    items, total = apply_pagination(query, db, page, page_size)
    return PaginatedResponse(
        items=[RailwaySectionResponse.model_validate(s) for s in items],
        page=page,
        page_size=page_size,
        total=total,
    )


# ── Trains ────────────────────────────────────────────────────────────────────
@router.get("/trains", response_model=PaginatedResponse[TrainResponse])
def list_trains(
    train_type: str | None = None,
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    db: Session = Depends(get_db),
    _user: User = Depends(get_current_user),
):
    query = select(Train)
    if train_type:
        query = query.where(Train.train_type == train_type)
    items, total = apply_pagination(query, db, page, page_size)
    return PaginatedResponse(
        items=[TrainResponse.model_validate(t) for t in items],
        page=page,
        page_size=page_size,
        total=total,
    )


# ── Routes ────────────────────────────────────────────────────────────────────
@router.get("/routes/{route_id}", response_model=RouteDetailResponse)
def get_route_detail(
    route_id: uuid.UUID,
    db: Session = Depends(get_db),
    _user: User = Depends(get_current_user),
):
    route_repo = RouteRepository(db)
    route = route_repo.get_with_stops_and_edges(route_id)
    if not route:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"error": {"code": "NOT_FOUND", "message": "Route not found", "details": []}},
        )

    # Sort stops and edges by sequence_no and compute cumulative length
    sorted_stops = sorted(route.stops, key=lambda s: s.sequence_no)
    sorted_edges = sorted(route.edges, key=lambda e: e.sequence_no)

    running_len = 0.0
    edge_responses = []
    for edge in sorted_edges:
        length_val = float(edge.length_m)
        running_len += length_val
        edge_dict = {
            "id": edge.id,
            "sequence_no": edge.sequence_no,
            "section_id": edge.section_id,
            "from_station_id": edge.from_station_id,
            "to_station_id": edge.to_station_id,
            "length_m": length_val,
            "cumulative_length_m": round(running_len, 2),
            "direction": edge.direction,
            "geometry": edge.geometry,
        }
        edge_responses.append(edge_dict)

    return RouteDetailResponse(
        id=route.id,
        code=route.code,
        name=route.name,
        corridor_id=route.corridor_id,
        geometry=route.geometry,
        total_distance_km=float(route.total_distance_km),
        data_source_type=route.data_source_type,
        stops=sorted_stops,
        edges=edge_responses,
    )


# ── Departments & Resources ───────────────────────────────────────────────────
@router.get("/departments", response_model=PaginatedResponse[DepartmentResponse])
def list_departments(
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    db: Session = Depends(get_db),
    _user: User = Depends(get_current_user),
):
    query = select(Department)
    items, total = apply_pagination(query, db, page, page_size)
    return PaginatedResponse(
        items=[DepartmentResponse.model_validate(d) for d in items],
        page=page,
        page_size=page_size,
        total=total,
    )


@router.get("/resources", response_model=PaginatedResponse[ResourceResponse])
def list_resources(
    department_id: uuid.UUID | None = None,
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    db: Session = Depends(get_db),
    _user: User = Depends(get_current_user),
):
    query = select(Resource)
    if department_id:
        query = query.where(Resource.department_id == department_id)
    items, total = apply_pagination(query, db, page, page_size)
    return PaginatedResponse(
        items=[ResourceResponse.model_validate(r) for r in items],
        page=page,
        page_size=page_size,
        total=total,
    )


# ── Maintenance Tasks & Assets ────────────────────────────────────────────────
@router.get("/maintenance/tasks", response_model=PaginatedResponse[MaintenanceTaskResponse])
def list_maintenance_tasks(
    department_id: uuid.UUID | None = None,
    section_id: uuid.UUID | None = None,
    status: str | None = None,
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    db: Session = Depends(get_db),
    _user: User = Depends(get_current_user),
):
    query = select(MaintenanceTask)
    if department_id:
        query = query.where(MaintenanceTask.department_id == department_id)
    if section_id:
        query = query.where(MaintenanceTask.section_id == section_id)
    if status:
        query = query.where(MaintenanceTask.status == status)
    items, total = apply_pagination(query, db, page, page_size)
    return PaginatedResponse(
        items=[MaintenanceTaskResponse.model_validate(t) for t in items],
        page=page,
        page_size=page_size,
        total=total,
    )


@router.get("/maintenance/assets", response_model=PaginatedResponse[AssetResponse])
def list_maintenance_assets(
    section_id: uuid.UUID | None = None,
    asset_type: str | None = None,
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    db: Session = Depends(get_db),
    _user: User = Depends(get_current_user),
):
    query = select(Asset)
    if section_id:
        query = query.where(Asset.section_id == section_id)
    if asset_type:
        query = query.where(Asset.asset_type == asset_type)
    items, total = apply_pagination(query, db, page, page_size)
    return PaginatedResponse(
        items=[AssetResponse.model_validate(a) for a in items],
        page=page,
        page_size=page_size,
        total=total,
    )
