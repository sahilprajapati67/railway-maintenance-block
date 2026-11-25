"""AI prioritisation REST endpoints."""

import json
import os
import uuid

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.core.auth import get_current_user
from app.core.config import settings
from app.core.database import get_db
from app.models.entities import MaintenanceTask, PriorityResult, User
from app.schemas.schemas import PaginatedResponse, PriorityRunRequest
from app.services.priority_service import PriorityService

router = APIRouter()


def _explanation(result: PriorityResult) -> list[dict]:
    explanation = result.explanation
    if isinstance(explanation, dict):
        return explanation.get("factors", [])
    if isinstance(explanation, list):
        return explanation
    return []


def _response(result: PriorityResult) -> dict:
    feature_values = result.feature_values or {}
    task = result.task
    result_explanation = result.explanation if isinstance(result.explanation, dict) else {}
    is_ml = result.model_type == "ML"
    notices = result_explanation.get("notices")
    if notices is None:
        notices = (
            ["Synthetic-label experimental model; results are not more accurate than rules."]
            if is_ml
            else []
        )
    return {
        "id": result.id,
        "task_id": result.task_id,
        "task_code": task.task_code,
        "title": task.title,
        "department_id": task.department_id,
        "department_code": task.department.code,
        "department_name": task.department.name,
        "score": float(result.score),
        "priority_band": result.priority_band,
        "model_type": result.model_type,
        "model_version": result.model_version,
        "feature_values": feature_values,
        "explanation": [] if is_ml else _explanation(result),
        "rule_reference": (
            result_explanation.get("rule_reference") if is_ml else None
        ),
        "as_of": result_explanation.get("as_of"),
        "notices": notices,
        "data_status": "SIMULATED",
        "created_at": result.created_at,
    }


@router.post("/ai/prioritisation/run")
def run_priority(
    payload: PriorityRunRequest | None = None,
    db: Session = Depends(get_db),
    actor: User = Depends(get_current_user),
):
    if actor.role not in {"PLANNER", "ADMIN"}:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail={"error": {"code": "FORBIDDEN", "message": "Only planner and admin may run prioritisation", "details": []}},
        )
    payload = payload or PriorityRunRequest()
    requested_ids = payload.task_ids or payload.selected_task_ids
    if requested_ids:
        missing = [
            str(task_id)
            for task_id in requested_ids
            if db.get(MaintenanceTask, task_id) is None
        ]
        if missing:
            raise HTTPException(
                status_code=404,
                detail={"error": {"code": "NOT_FOUND", "message": "Maintenance task not found", "details": missing}},
            )
    try:
        return PriorityService(db).run(requested_ids, payload.as_of, actor)
    except LookupError as exc:
        raise HTTPException(
            status_code=409,
            detail={"error": {"code": "NO_ACTIVE_SCENARIO", "message": str(exc), "details": []}},
        )


@router.get("/ai/prioritisation/results")
def list_priority_results(
    department_id: uuid.UUID | None = None,
    priority_band: str | None = None,
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    db: Session = Depends(get_db),
    _user: User = Depends(get_current_user),
):
    if priority_band is not None and priority_band not in {"LOW", "MEDIUM", "HIGH", "CRITICAL"}:
        raise HTTPException(
            status_code=422,
            detail={"error": {"code": "VALIDATION_ERROR", "message": "Invalid priority band", "details": []}},
        )
    items, total = PriorityService(db).list_results(
        department_id, priority_band, page, page_size
    )
    return PaginatedResponse(
        items=[_response(item) for item in items],
        page=page,
        page_size=page_size,
        total=total,
    )


@router.get("/ai/prioritisation/tasks/{task_id}")
def latest_priority_result(
    task_id: uuid.UUID,
    db: Session = Depends(get_db),
    _user: User = Depends(get_current_user),
):
    if db.get(MaintenanceTask, task_id) is None:
        raise HTTPException(
            status_code=404,
            detail={"error": {"code": "NOT_FOUND", "message": "Maintenance task not found", "details": []}},
        )
    result = PriorityService(db).latest_for_task(task_id)
    if result is None:
        raise HTTPException(
            status_code=404,
            detail={"error": {"code": "NOT_FOUND", "message": "No priority result for maintenance task", "details": []}},
        )
    return _response(result)


@router.get("/ai/models")
def list_priority_models(
    db: Session = Depends(get_db),
    _user: User = Depends(get_current_user),
):
    model_dir = settings.priority_model_dir
    if not os.path.isabs(model_dir):
        model_dir = os.path.abspath(os.path.join(os.getcwd(), model_dir))
    metadata_path = os.path.join(model_dir, "priority_model_metadata.json")
    artifact_path = os.path.join(model_dir, "priority_model.joblib")
    if os.path.isfile(metadata_path) and os.path.isfile(artifact_path):
        with open(metadata_path, "r", encoding="utf-8") as handle:
            metadata = json.load(handle)
        return {
            "models": [metadata],
            "active_fallback": "priority-rules-v1",
            "data_status": "SIMULATED",
        }
    return {
        "models": [],
        "active_fallback": "priority-rules-v1",
        "data_status": "SIMULATED",
    }
