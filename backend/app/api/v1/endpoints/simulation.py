"""Train-run and deterministic simulation REST endpoints."""

import uuid
from datetime import date

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.core.auth import get_current_user, require_role
from app.core.database import get_db
from app.models.entities import Route, SimulationScenario, TrainRun, User
from app.schemas.schemas import (
    PaginatedResponse,
    SimulationSeekRequest,
    SimulationSpeedRequest,
    SimulationStateResponse,
    TrainPositionResponse,
    TrainRunResponse,
)
from app.simulation.engine import get_simulation_engine

router = APIRouter()


@router.get("/simulation/scenarios")
def list_simulation_scenarios(
    db: Session = Depends(get_db), _user: User = Depends(get_current_user)
):
    scenarios = (
        db.query(SimulationScenario)
        .order_by(SimulationScenario.name.asc(), SimulationScenario.id.asc())
        .all()
    )
    return {
        "items": [
            {
                "id": item.id,
                "name": item.name,
                "seed": item.seed,
                "description": item.description,
                "is_active": item.is_active,
                "data_status": "SIMULATED",
            }
            for item in scenarios
        ],
        "total": len(scenarios),
        "data_status": "SIMULATED",
    }


@router.post("/simulation/scenarios/{scenario_id}/activate", response_model=SimulationStateResponse)
def activate_simulation_scenario(
    scenario_id: uuid.UUID,
    db: Session = Depends(get_db),
    _user: User = Depends(require_role(["PLANNER", "ADMIN"])),
):
    scenario = db.get(SimulationScenario, scenario_id)
    if scenario is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"error": {"code": "NOT_FOUND", "message": "Simulation scenario not found", "details": []}},
        )
    db.query(SimulationScenario).update({SimulationScenario.is_active: False}, synchronize_session=False)
    scenario.is_active = True
    db.commit()
    engine = get_simulation_engine()
    engine.reload(db)
    return _state_response(engine.get_state())


def _active_engine(db: Session):
    engine = get_simulation_engine()
    try:
        engine.require_scenario(db)
    except LookupError:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail={
                "error": {
                    "code": "NO_ACTIVE_SCENARIO",
                    "message": "No active simulation scenario",
                    "details": [],
                }
            },
        )
    return engine


def _state_response(state):
    return SimulationStateResponse(
        scenario_id=uuid.UUID(state.scenario_id),
        status=state.status,
        simulation_time=state.simulation_time,
        speed_multiplier=state.speed_multiplier,
        data_status=state.data_status,
    )


@router.get("/simulation/state", response_model=SimulationStateResponse)
def simulation_state(
    db: Session = Depends(get_db),
    _user: User = Depends(get_current_user),
):
    engine = _active_engine(db)
    return _state_response(engine.get_state())


@router.post("/simulation/start", response_model=SimulationStateResponse)
def simulation_start(
    db: Session = Depends(get_db),
    _user: User = Depends(require_role(["PLANNER", "ADMIN"])),
):
    engine = _active_engine(db)
    return _state_response(engine.start())


@router.post("/simulation/pause", response_model=SimulationStateResponse)
def simulation_pause(
    db: Session = Depends(get_db),
    _user: User = Depends(require_role(["PLANNER", "ADMIN"])),
):
    engine = _active_engine(db)
    return _state_response(engine.pause(db))


@router.post("/simulation/reset", response_model=SimulationStateResponse)
def simulation_reset(
    db: Session = Depends(get_db),
    _user: User = Depends(require_role(["PLANNER", "ADMIN"])),
):
    engine = _active_engine(db)
    return _state_response(engine.reset(db))


@router.post("/simulation/seek", response_model=SimulationStateResponse)
def simulation_seek(
    body: SimulationSeekRequest,
    db: Session = Depends(get_db),
    _user: User = Depends(require_role(["PLANNER", "ADMIN"])),
):
    engine = _active_engine(db)
    return _state_response(engine.seek(body.simulation_time))


@router.patch("/simulation/speed", response_model=SimulationStateResponse)
def simulation_speed(
    body: SimulationSpeedRequest,
    db: Session = Depends(get_db),
    _user: User = Depends(require_role(["PLANNER", "ADMIN"])),
):
    engine = _active_engine(db)
    try:
        state = engine.set_speed(body.speed_multiplier)
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={"error": {"code": "VALIDATION_ERROR", "message": str(exc), "details": []}},
        )
    return _state_response(state)


@router.get("/train-runs", response_model=PaginatedResponse[TrainRunResponse])
def list_train_runs(
    corridor_id: uuid.UUID | None = None,
    date: date | None = None,
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    db: Session = Depends(get_db),
    _user: User = Depends(get_current_user),
):
    _active_engine(db)
    query = db.query(TrainRun)
    if corridor_id:
        query = query.join(Route, TrainRun.route_id == Route.id).filter(
            Route.corridor_id == corridor_id
        )
    if date:
        query = query.filter(TrainRun.service_date == date)
    total = query.count()
    items = query.offset((page - 1) * page_size).limit(page_size).all()
    return PaginatedResponse(
        items=[
            TrainRunResponse.model_validate(item)
            for item in items
        ],
        page=page,
        page_size=page_size,
        total=total,
    )


@router.get("/train-runs/{train_run_id}", response_model=TrainRunResponse)
def get_train_run(
    train_run_id: uuid.UUID,
    db: Session = Depends(get_db),
    _user: User = Depends(get_current_user),
):
    _active_engine(db)
    run = db.get(TrainRun, train_run_id)
    if run is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"error": {"code": "NOT_FOUND", "message": "Train run not found", "details": []}},
        )
    return TrainRunResponse.model_validate(run)


@router.get("/train-runs/{train_run_id}/position", response_model=TrainPositionResponse)
def get_train_position(
    train_run_id: uuid.UUID,
    db: Session = Depends(get_db),
    _user: User = Depends(get_current_user),
):
    engine = _active_engine(db)
    run = db.get(TrainRun, train_run_id)
    if run is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"error": {"code": "NOT_FOUND", "message": "Train run not found", "details": []}},
        )
    snapshot = engine.snapshot(db, run)
    return TrainPositionResponse(
        train_run_id=uuid.UUID(snapshot.train_run_id),
        latitude=snapshot.latitude,
        longitude=snapshot.longitude,
        bearing_deg=snapshot.bearing_deg,
        progress_m=snapshot.progress_m,
        speed_kmph=snapshot.speed_kmph,
        next_station_id=uuid.UUID(snapshot.next_station_id) if snapshot.next_station_id else None,
        simulated_delay_minutes=snapshot.simulated_delay_minutes,
        current_edge_id=uuid.UUID(snapshot.current_edge_id) if snapshot.current_edge_id else None,
        simulation_time=snapshot.simulation_time,
        data_status="SIMULATED",
    )
