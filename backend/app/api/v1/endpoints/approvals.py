"""Demo-only schedule submission and review endpoints."""

import uuid

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.core.auth import get_current_user, require_role
from app.core.database import get_db
from app.models.entities import User
from app.schemas.schemas import (
    ApprovalDecisionRequest,
    ApprovalHistoryResponse,
    ApprovalQueueResponse,
    ApprovalResponse,
    ApprovalSubmitResponse,
)
from app.services.approval_service import (
    ApprovalService,
    ApprovalServiceError,
)

router = APIRouter()


def _raise(error: ApprovalServiceError) -> None:
    raise HTTPException(
        status_code=error.status_code,
        detail={
            "error": {
                "code": error.code,
                "message": error.message,
                "details": [],
            }
        },
    )


@router.post(
    "/scheduling/runs/{run_id}/submit",
    response_model=ApprovalSubmitResponse,
)
def submit_schedule(
    run_id: uuid.UUID,
    db: Session = Depends(get_db),
    actor: User = Depends(require_role(["PLANNER", "ADMIN"])),
):
    try:
        return ApprovalService(db).submit(run_id, actor.id)
    except ApprovalServiceError as error:
        _raise(error)


@router.post(
    "/approvals",
    response_model=ApprovalResponse,
    status_code=status.HTTP_201_CREATED,
)
def decide_approval(
    payload: ApprovalDecisionRequest,
    db: Session = Depends(get_db),
    actor: User = Depends(require_role(["REVIEWER", "ADMIN"])),
):
    try:
        return ApprovalService(db).decide(
            payload.schedule_run_id,
            actor.id,
            payload.decision,
            payload.comment,
        )
    except ApprovalServiceError as error:
        _raise(error)


@router.get("/approvals", response_model=ApprovalQueueResponse)
def list_approval_queue(
    status_filter: str = Query(default="SUBMITTED", alias="status"),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    db: Session = Depends(get_db),
    _actor: User = Depends(get_current_user),
):
    allowed = {"SUBMITTED", "APPROVED", "REJECTED", "CHANGES_REQUESTED"}
    if status_filter not in allowed:
        raise HTTPException(
            status_code=422,
            detail={
                "error": {
                    "code": "VALIDATION_ERROR",
                    "message": "Unsupported approval queue status",
                    "details": [],
                }
            },
        )
    items, total = ApprovalService(db).list_queue(status_filter, page, page_size)
    return {
        "items": items,
        "page": page,
        "page_size": page_size,
        "total": total,
        "demo_disclaimer": (
            "Demo approval only — not a railway operational authorisation. "
            "Requires authorised operational review."
        ),
    }


@router.get("/approvals/{approval_id}", response_model=ApprovalResponse)
def get_approval(
    approval_id: uuid.UUID,
    db: Session = Depends(get_db),
    _actor: User = Depends(get_current_user),
):
    try:
        return ApprovalService(db).get(approval_id)
    except ApprovalServiceError as error:
        _raise(error)


@router.get(
    "/scheduling/runs/{run_id}/approvals",
    response_model=ApprovalHistoryResponse,
)
def get_run_approval_history(
    run_id: uuid.UUID,
    db: Session = Depends(get_db),
    _actor: User = Depends(get_current_user),
):
    try:
        items = ApprovalService(db).history(run_id)
    except ApprovalServiceError as error:
        _raise(error)
    return {
        "items": items,
        "demo_disclaimer": (
            "Demo approval only — not a railway operational authorisation. "
            "Requires authorised operational review."
        ),
    }
