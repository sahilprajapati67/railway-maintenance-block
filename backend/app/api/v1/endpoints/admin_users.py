"""Admin-only user listing and account management."""

import uuid

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, joinedload

from app.core.auth import get_password_hash, require_role
from app.core.database import get_db
from app.models.entities import AuditLog, Department, User
from app.schemas.schemas import (
    AdminUserCreateRequest,
    AdminUserResponse,
    AdminUserStatusRequest,
    PaginatedResponse,
)

router = APIRouter(tags=["admin"])


def _http_error(status_code: int, code: str, message: str) -> HTTPException:
    return HTTPException(
        status_code=status_code,
        detail={"error": {"code": code, "message": message, "details": []}},
    )


def _user_response(user: User) -> AdminUserResponse:
    return AdminUserResponse(
        id=user.id,
        email=user.email,
        full_name=user.full_name,
        role=user.role,
        department_id=user.department_id,
        department_name=user.department.name if user.department else None,
        is_active=user.is_active,
    )


@router.get("/admin/users", response_model=PaginatedResponse[AdminUserResponse])
def list_users(
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    db: Session = Depends(get_db),
    _actor: User = Depends(require_role(["ADMIN"])),
) -> PaginatedResponse[AdminUserResponse]:
    total = db.scalar(select(func.count()).select_from(User)) or 0
    users = (
        db.execute(
            select(User)
            .options(joinedload(User.department))
            .order_by(User.email)
            .offset((page - 1) * page_size)
            .limit(page_size)
        )
        .scalars()
        .unique()
        .all()
    )
    return PaginatedResponse(
        items=[_user_response(user) for user in users],
        page=page,
        page_size=page_size,
        total=total,
    )


@router.post(
    "/admin/users",
    response_model=AdminUserResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_user(
    payload: AdminUserCreateRequest,
    db: Session = Depends(get_db),
    actor: User = Depends(require_role(["ADMIN"])),
) -> AdminUserResponse:
    if db.scalar(select(User.id).where(User.email == payload.email)) is not None:
        raise _http_error(409, "USER_EMAIL_EXISTS", "A user with this email already exists")
    if (
        payload.department_id is not None
        and db.get(Department, payload.department_id) is None
    ):
        raise _http_error(422, "INVALID_DEPARTMENT", "Department does not exist")

    user = User(
        email=payload.email,
        full_name=payload.full_name,
        role=payload.role,
        department_id=payload.department_id,
        password_hash=get_password_hash(payload.password),
        is_active=True,
    )
    db.add(user)
    try:
        db.flush()
    except IntegrityError as error:
        db.rollback()
        if db.scalar(select(User.id).where(User.email == payload.email)) is not None:
            raise _http_error(
                409, "USER_EMAIL_EXISTS", "A user with this email already exists"
            ) from error
        raise

    db.add(
        AuditLog(
            actor_user_id=actor.id,
            action="USER_CREATED",
            entity_type="User",
            entity_id=user.id,
            before_data=None,
            after_data={
                "email": user.email,
                "full_name": user.full_name,
                "role": user.role,
                "department_id": str(user.department_id) if user.department_id else None,
                "is_active": user.is_active,
            },
        )
    )
    db.commit()
    db.refresh(user)
    return _user_response(user)


@router.patch(
    "/admin/users/{user_id}/status",
    response_model=AdminUserResponse,
)
def update_user_status(
    user_id: uuid.UUID,
    payload: AdminUserStatusRequest,
    db: Session = Depends(get_db),
    actor: User = Depends(require_role(["ADMIN"])),
) -> AdminUserResponse:
    active_admins = (
        db.execute(
            select(User)
            .where(User.role == "ADMIN", User.is_active.is_(True))
            .order_by(User.id)
            .with_for_update()
        )
        .scalars()
        .all()
    )
    user = db.execute(
        select(User).where(User.id == user_id).with_for_update()
    ).scalar_one_or_none()
    if user is None:
        raise _http_error(404, "USER_NOT_FOUND", "User not found")
    if user.is_active == payload.is_active:
        return _user_response(user)
    if not payload.is_active and user.id == actor.id:
        raise _http_error(409, "SELF_DEACTIVATION", "You cannot deactivate your own account")
    if (
        not payload.is_active
        and user.role == "ADMIN"
        and user.is_active
        and len(active_admins) <= 1
    ):
        raise _http_error(
            409,
            "LAST_ACTIVE_ADMIN",
            "The last active admin account cannot be deactivated",
        )

    old_status = user.is_active
    user.is_active = payload.is_active
    db.add(
        AuditLog(
            actor_user_id=actor.id,
            action="USER_ACTIVATED" if user.is_active else "USER_DEACTIVATED",
            entity_type="User",
            entity_id=user.id,
            before_data={"is_active": old_status},
            after_data={"is_active": user.is_active},
        )
    )
    db.commit()
    db.refresh(user)
    return _user_response(user)
