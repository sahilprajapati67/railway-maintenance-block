"""Deterministic, in-memory simulation engine for seeded demo train runs.

Tick snapshots are not written to train_position_snapshots. Pause and reset
sample only: they persist at most one snapshot per active train run. This
keeps WebSocket ticks cheap and avoids database growth per 1–2 second tick.
"""

from __future__ import annotations

import hashlib
import random
import threading
import uuid
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from typing import Iterable

from sqlalchemy.orm import Session

from app.models.entities import (
    Route,
    RouteStop,
    SimulationScenario,
    TrainPositionSnapshot,
    TrainRun,
)
from app.simulation.geometry import (
    cumulative_segment_lengths,
    position_at_distance,
    bearing_from_segment,
)


BASE_RATE_SIM_SECONDS_PER_REAL_SECOND = 60
MIN_SPEED_MULTIPLIER = 0.5
MAX_SPEED_MULTIPLIER = 5.0


@dataclass
class SimulationState:
    scenario_id: str
    status: str
    simulation_time: datetime
    speed_multiplier: float
    data_status: str = "SIMULATED"


@dataclass
class TrainSnapshot:
    train_run_id: str
    latitude: float
    longitude: float
    bearing_deg: float
    progress_m: float
    speed_kmph: float
    next_station_id: str | None
    simulated_delay_minutes: int
    current_edge_id: str | None
    simulation_time: datetime
    data_status: str = "SIMULATED"

    def as_dict(self) -> dict:
        return {
            "train_run_id": self.train_run_id,
            "latitude": self.latitude,
            "longitude": self.longitude,
            "bearing_deg": round(self.bearing_deg, 2),
            "progress_m": round(self.progress_m, 2),
            "speed_kmph": round(self.speed_kmph, 2),
            "next_station_id": self.next_station_id,
            "simulated_delay_minutes": self.simulated_delay_minutes,
            "current_edge_id": self.current_edge_id,
            "simulation_time": self.simulation_time.isoformat(),
            "data_status": self.data_status,
        }


class SimulationEngine:
    """Seeded, seekable simulation state for the active scenario."""

    def __init__(self) -> None:
        self._lock = threading.RLock()
        self._scenario_id: str | None = None
        self._scenario_start: datetime | None = None
        self._state: SimulationState | None = None
        self._last_real_tick = datetime.now(timezone.utc)

    def reload(self, db: Session) -> SimulationScenario | None:
        scenario = (
            db.query(SimulationScenario)
            .filter(SimulationScenario.is_active.is_(True))
            .order_by(SimulationScenario.created_at.desc())
            .first()
        )
        if scenario is None:
            with self._lock:
                self._scenario_id = None
                self._scenario_start = None
                self._state = None
            return None

        with self._lock:
            scenario_id = str(scenario.id)
            scenario_changed = self._scenario_id is None or self._scenario_id != scenario_id
            self._scenario_id = scenario_id
            start = scenario.simulation_start_at
            if start.tzinfo is None:
                start = start.replace(tzinfo=timezone.utc)
            self._scenario_start = start
            if scenario_changed or self._state is None:
                speed = float(scenario.speed_multiplier)
                self._state = SimulationState(
                    scenario_id=str(scenario.id),
                    status="PAUSED",
                    simulation_time=start,
                    speed_multiplier=speed,
                )
                self._last_real_tick = datetime.now(timezone.utc)
        return scenario

    def require_scenario(self, db: Session) -> SimulationScenario:
        scenario = self.reload(db)
        if scenario is None:
            raise LookupError("No active simulation scenario")
        return scenario

    def get_state(self) -> SimulationState:
        with self._lock:
            if self._state is None:
                raise LookupError("No active simulation scenario")
            self._advance_wall_clock()
            return SimulationState(
                scenario_id=self._state.scenario_id,
                status=self._state.status,
                simulation_time=self._state.simulation_time,
                speed_multiplier=self._state.speed_multiplier,
                data_status=self._state.data_status,
            )

    def start(self) -> SimulationState:
        with self._lock:
            if self._state is None:
                raise LookupError("No active simulation scenario")
            self._advance_wall_clock()
            self._state.status = "RUNNING"
            self._last_real_tick = datetime.now(timezone.utc)
            return self.get_state()

    def pause(self, db: Session) -> SimulationState:
        with self._lock:
            if self._state is None:
                raise LookupError("No active simulation scenario")
            self._advance_wall_clock()
            self._state.status = "PAUSED"
            self._persist_sampled_snapshots(db)
            return self.get_state()

    def reset(self, db: Session) -> SimulationState:
        with self._lock:
            if self._scenario_start is None or self._state is None:
                raise LookupError("No active simulation scenario")
            self._state.simulation_time = self._scenario_start
            self._state.status = "PAUSED"
            self._last_real_tick = datetime.now(timezone.utc)
            self._persist_sampled_snapshots(db)
            return self.get_state()

    def seek(self, simulation_time: datetime) -> SimulationState:
        with self._lock:
            if self._state is None:
                raise LookupError("No active simulation scenario")
            if simulation_time.tzinfo is None:
                simulation_time = simulation_time.replace(tzinfo=timezone.utc)
            self._state.simulation_time = simulation_time
            self._last_real_tick = datetime.now(timezone.utc)
            return self.get_state()

    def set_speed(self, multiplier: float) -> SimulationState:
        if not MIN_SPEED_MULTIPLIER <= multiplier <= MAX_SPEED_MULTIPLIER:
            raise ValueError("speed_multiplier must be between 0.5 and 5")
        with self._lock:
            if self._state is None:
                raise LookupError("No active simulation scenario")
            self._advance_wall_clock()
            self._state.speed_multiplier = multiplier
            self._last_real_tick = datetime.now(timezone.utc)
            return self.get_state()

    def _advance_wall_clock(self) -> None:
        if self._state is None:
            return
        now = datetime.now(timezone.utc)
        elapsed_real = (now - self._last_real_tick).total_seconds()
        if self._state.status == "RUNNING":
            simulated_seconds = (
                elapsed_real
                * BASE_RATE_SIM_SECONDS_PER_REAL_SECOND
                * self._state.speed_multiplier
            )
            self._state.simulation_time += timedelta(seconds=simulated_seconds)
        self._last_real_tick = now

    def train_runs(self, db: Session, corridor_id: str | None = None, service_date: str | None = None) -> list[TrainRun]:
        query = db.query(TrainRun)
        if corridor_id:
            query = query.join(Route).filter(Route.corridor_id == corridor_id)
        if service_date:
            from datetime import date
            query = query.filter(TrainRun.service_date == date.fromisoformat(service_date))
        return query.all()

    def snapshot(self, db: Session, train_run: TrainRun) -> TrainSnapshot:
        state = self.get_state()
        return self.snapshot_at(db, train_run, state.simulation_time)

    def snapshot_at(self, db: Session, train_run: TrainRun, simulation_time: datetime) -> TrainSnapshot:
        route = train_run.route
        if route is None:
            route = db.query(Route).filter(Route.id == train_run.route_id).first()
        if route is None:
            return self._fallback_snapshot(train_run, simulation_time)

        coordinates = self._route_coordinates(route)
        if not coordinates:
            return self._fallback_snapshot(train_run, simulation_time)

        total_m = cumulative_segment_lengths(coordinates)[-1]
        effective_start = train_run.scheduled_start_at
        if effective_start.tzinfo is None:
            effective_start = effective_start.replace(tzinfo=timezone.utc)
        effective_start += timedelta(minutes=train_run.simulated_delay_minutes or 0)

        elapsed_seconds = (simulation_time - effective_start).total_seconds()
        if elapsed_seconds <= 0:
            progress_m = 0.0
        else:
            speed_kmph = self._speed_profile(db, train_run)
            dwell_seconds = self._dwell_seconds(db, train_run, route, elapsed_seconds)
            moving_seconds = max(0.0, elapsed_seconds - dwell_seconds)
            progress_m = (speed_kmph * moving_seconds / 3600.0) * 1000.0

        progress_m = min(max(progress_m, 0.0), total_m)
        lon, lat, fraction, segment_index = position_at_distance(coordinates, progress_m)
        segment_start = coordinates[segment_index]
        segment_end = coordinates[min(segment_index + 1, len(coordinates) - 1)]
        bearing = bearing_from_segment(segment_start, segment_end)

        edge = self._edge_for_distance(db, route, progress_m)
        next_station_id = self._next_station(db, train_run, route, progress_m)

        return TrainSnapshot(
            train_run_id=str(train_run.id),
            latitude=lat,
            longitude=lon,
            bearing_deg=bearing,
            progress_m=progress_m,
            speed_kmph=self._speed_profile(db, train_run),
            next_station_id=next_station_id,
            simulated_delay_minutes=train_run.simulated_delay_minutes or 0,
            current_edge_id=str(edge.id) if edge is not None else None,
            simulation_time=simulation_time,
        )

    def snapshots(self, db: Session, train_runs: Iterable[TrainRun]) -> list[dict]:
        state = self.get_state()
        return [self.snapshot_at(db, run, state.simulation_time).as_dict() for run in train_runs]

    def _fallback_snapshot(self, train_run: TrainRun, simulation_time: datetime) -> TrainSnapshot:
        return TrainSnapshot(
            train_run_id=str(train_run.id),
            latitude=0.0,
            longitude=0.0,
            bearing_deg=0.0,
            progress_m=0.0,
            speed_kmph=0.0,
            next_station_id=None,
            simulated_delay_minutes=train_run.simulated_delay_minutes or 0,
            current_edge_id=None,
            simulation_time=simulation_time,
        )

    def _route_coordinates(self, route: Route) -> list[list[float]]:
        if route.geometry and route.geometry.get("type") == "LineString":
            coordinates = route.geometry.get("coordinates")
            if isinstance(coordinates, list) and len(coordinates) >= 2:
                return coordinates

        coordinates: list[list[float]] = []
        for edge in sorted(route.edges, key=lambda item: item.sequence_no):
            if not edge.geometry or edge.geometry.get("type") != "LineString":
                continue
            edge_coordinates = edge.geometry.get("coordinates", [])
            if not coordinates:
                coordinates.extend(edge_coordinates)
            else:
                coordinates.extend(edge_coordinates[1:])
        return coordinates

    def _speed_profile(self, db: Session, train_run: TrainRun) -> float:
        seed_text = f"{self._state.scenario_id if self._state else 'default'}:{train_run.id}"
        digest = hashlib.sha256(seed_text.encode("utf-8")).digest()
        rng = random.Random(int.from_bytes(digest[:8], "big"))
        base = 60.0
        return base * (0.85 + rng.random() * 0.30)

    def _dwell_seconds(
        self,
        db: Session,
        train_run: TrainRun,
        route: Route,
        elapsed_seconds: float,
    ) -> float:
        if elapsed_seconds <= 0:
            return 0.0
        stops = sorted(route.stops, key=lambda stop: stop.sequence_no)
        if not stops:
            return 0.0

        effective_start = train_run.scheduled_start_at
        if effective_start.tzinfo is None:
            effective_start = effective_start.replace(tzinfo=timezone.utc)
        effective_start += timedelta(minutes=train_run.simulated_delay_minutes or 0)
        state_time = effective_start + timedelta(seconds=elapsed_seconds)
        dwell = 0.0

        for stop in stops:
            arrival = effective_start + timedelta(minutes=stop.arrival_offset_minutes or 0)
            departure_minutes = stop.departure_offset_minutes
            departure = effective_start + timedelta(
                minutes=departure_minutes if departure_minutes is not None else (stop.arrival_offset_minutes or 0)
            )
            if state_time >= departure:
                dwell += max(0.0, (departure - arrival).total_seconds())
            elif state_time >= arrival:
                dwell += max(0.0, (state_time - arrival).total_seconds())
        return dwell

    def _edge_for_distance(self, db: Session, route: Route, progress_m: float) -> object | None:
        edges = sorted(route.edges, key=lambda item: item.sequence_no)
        cumulative = 0.0
        for edge in edges:
            cumulative += float(edge.length_m)
            if progress_m <= cumulative:
                return edge
        return edges[-1] if edges else None

    def _next_station(
        self,
        db: Session,
        train_run: TrainRun,
        route: Route,
        progress_m: float,
    ) -> str | None:
        stops = sorted(route.stops, key=lambda stop: stop.sequence_no)
        if not stops:
            return None
        total_m = sum(float(edge.length_m) for edge in route.edges)
        if total_m <= 0:
            total_m = 1.0
        for stop in stops:
            distance_from_origin = (
                float(stop.distance_from_origin_km) * 1000.0
                if stop.distance_from_origin_km is not None
                else (stop.sequence_no - 1) / max(len(stops) - 1, 1) * total_m
            )
            if distance_from_origin >= progress_m:
                return str(stop.station_id)
        return None

    def _persist_sampled_snapshots(self, db: Session) -> None:
        if self._scenario_id is None or self._state is None:
            return
        train_runs = db.query(TrainRun).all()
        for run in train_runs:
            snapshot = self.snapshot_at(db, run, self._state.simulation_time)
            db.add(TrainPositionSnapshot(
                train_run_id=run.id,
                simulation_time=snapshot.simulation_time,
                progress_m=snapshot.progress_m,
                current_edge_id=uuid.UUID(snapshot.current_edge_id) if snapshot.current_edge_id else None,
                latitude=snapshot.latitude,
                longitude=snapshot.longitude,
                bearing_deg=snapshot.bearing_deg,
                speed_kmph=snapshot.speed_kmph,
                next_station_id=uuid.UUID(snapshot.next_station_id) if snapshot.next_station_id else None,
                simulated_delay_minutes=snapshot.simulated_delay_minutes,
                data_source_type="SIMULATED",
            ))
        db.commit()


_engine = SimulationEngine()


def get_simulation_engine() -> SimulationEngine:
    return _engine
