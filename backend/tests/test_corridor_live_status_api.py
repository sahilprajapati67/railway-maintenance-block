"""API contract tests for derived corridor status."""

import uuid
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient

from app.core.auth import get_current_user
from app.core.database import get_db
from app.main import app
from app.models.entities import Corridor, ScheduleRun
from app.schemas.schemas import CorridorLiveStatusResponse, SectionLiveStatus

CORRIDOR_ID = uuid.uuid4()
OTHER_CORRIDOR_ID = uuid.uuid4()
SECTION_ID = uuid.uuid4()
AT = "2026-11-22T10:00:00Z"


@pytest.fixture
def api_client():
    db = SimpleNamespace()
    app.dependency_overrides[get_db] = lambda: db
    app.dependency_overrides[get_current_user] = lambda: SimpleNamespace(
        id=uuid.uuid4(), role="PLANNER"
    )
    with TestClient(app) as client:
        yield client, db
    app.dependency_overrides.clear()


def test_corridor_status_requires_authentication(monkeypatch):
    app.dependency_overrides[get_db] = lambda: SimpleNamespace()
    try:
        with TestClient(app) as client:
            response = client.get(
                f"/api/v1/corridors/{CORRIDOR_ID}/status", params={"at": AT}
            )
        assert response.status_code == 401
    finally:
        app.dependency_overrides.clear()


def test_corridor_status_returns_404_for_missing_corridor(api_client):
    client, db = api_client
    db.get = lambda _model, _entity_id: None
    response = client.get(
        f"/api/v1/corridors/{CORRIDOR_ID}/status", params={"at": AT}
    )
    assert response.status_code == 404


def test_corridor_status_rejects_invalid_at_with_422(api_client):
    client, _db = api_client
    response = client.get(
        f"/api/v1/corridors/{CORRIDOR_ID}/status", params={"at": "not-a-time"}
    )
    assert response.status_code == 422


def test_corridor_status_rejects_run_from_another_corridor(api_client):
    client, db = api_client
    foreign_run_id = uuid.uuid4()
    db.execute = lambda *_args, **_kwargs: SimpleNamespace(
        scalars=lambda: SimpleNamespace(all=lambda: [])
    )
    db.get = lambda model, _entity_id: (
        SimpleNamespace(id=CORRIDOR_ID)
        if model is Corridor
        else SimpleNamespace(id=foreign_run_id, corridor_id=OTHER_CORRIDOR_ID)
        if model is ScheduleRun
        else None
    )
    response = client.get(
        f"/api/v1/corridors/{CORRIDOR_ID}/status",
        params={"at": AT, "run_id": str(foreign_run_id)},
    )
    assert response.status_code == 404
    assert response.json()["error"]["message"] == "Schedule run not found for corridor"


@pytest.mark.parametrize(
    "section_status",
    [
        "NORMAL",
        "OCCUPIED",
        "PLANNED_MAINTENANCE",
        "ACTIVE_MAINTENANCE",
        "RESTRICTED",
    ],
)
def test_corridor_status_api_returns_each_derived_status(
    api_client, monkeypatch, section_status
):
    from app.api.v1.endpoints import reference

    client, _db = api_client
    monkeypatch.setattr(
        reference,
        "derive_corridor_status",
        lambda _db, corridor_id, at, run_id: CorridorLiveStatusResponse(
            corridor_id=corridor_id,
            at=at,
            sections=[
                SectionLiveStatus(
                    section_id=SECTION_ID,
                    section_code="SEC-01",
                    status=section_status,
                )
            ],
            maintenance_worksites=[],
        ),
    )
    response = client.get(
        f"/api/v1/corridors/{CORRIDOR_ID}/status", params={"at": AT}
    )
    assert response.status_code == 200
    assert response.json()["sections"][0]["status"] == section_status
    assert response.json()["data_status"] == "DERIVED"
