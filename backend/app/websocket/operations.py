"""Authenticated WebSocket stream for simulated train positions."""

import asyncio
import logging
import time
from concurrent.futures import Future
from typing import Any

from fastapi import WebSocket, WebSocketDisconnect
from jose import JWTError, jwt

from app.core.config import settings
from app.core.database import SessionLocal
from app.models.entities import TrainRun, User
from app.simulation.engine import get_simulation_engine

ALGORITHM = "HS256"
logger = logging.getLogger(__name__)


class OperationsConnectionManager:
    def __init__(self) -> None:
        self.active: set[WebSocket] = set()
        self.loop: asyncio.AbstractEventLoop | None = None

    async def connect(self, websocket: WebSocket) -> None:
        await websocket.accept()
        self.active.add(websocket)
        self.loop = asyncio.get_running_loop()

    def disconnect(self, websocket: WebSocket) -> None:
        self.active.discard(websocket)

    def publish_alert(self, alert: dict[str, Any]) -> None:
        loop = self.loop
        if loop is None or not loop.is_running():
            return
        future = asyncio.run_coroutine_threadsafe(self._broadcast_alert(alert), loop)
        future.add_done_callback(self._log_publish_failure)

    async def _broadcast_alert(self, alert: dict[str, Any]) -> None:
        payload = {
            "event": "alert",
            "data_status": alert.get("data_status", "SIMULATED"),
            "alert": alert,
        }
        for websocket in tuple(self.active):
            try:
                await websocket.send_json(payload)
            except (RuntimeError, WebSocketDisconnect):
                self.disconnect(websocket)

    @staticmethod
    def _log_publish_failure(future: Future) -> None:
        error = future.exception()
        if error is not None:
            logger.warning(
                "Failed to publish an operations alert event",
                exc_info=(type(error), error, error.__traceback__),
            )


manager = OperationsConnectionManager()


def _authenticate(token: str | None) -> bool:
    if not token:
        return False
    db = SessionLocal()
    try:
        payload = jwt.decode(token, settings.secret_key, algorithms=[ALGORITHM])
        user_id = payload.get("sub")
        if not user_id:
            return False
        import uuid

        user = db.get(User, uuid.UUID(user_id))
        return user is not None and user.is_active
    except (JWTError, ValueError):
        return False
    finally:
        db.close()


async def operations_websocket(websocket: WebSocket) -> None:
    token = websocket.query_params.get("token")
    if not _authenticate(token):
        await websocket.close(code=1008)
        return

    await manager.connect(websocket)
    db = SessionLocal()
    engine = get_simulation_engine()
    try:
        engine.require_scenario(db)
        while True:
            started = time.perf_counter()
            runs = db.query(TrainRun).all()
            payload = {
                "event": "train_positions",
                "simulation_time": engine.get_state().simulation_time.isoformat(),
                "data_status": "SIMULATED",
                "trains": engine.snapshots(db, runs),
            }
            await websocket.send_json(payload)
            elapsed = time.perf_counter() - started
            await asyncio.sleep(max(0.0, 1.0 - elapsed))
    except WebSocketDisconnect:
        pass
    except LookupError:
        await websocket.close(code=1013)
    finally:
        manager.disconnect(websocket)
        db.close()
