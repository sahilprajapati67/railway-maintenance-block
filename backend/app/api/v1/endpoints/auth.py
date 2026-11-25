"""
Authentication endpoints:
- POST /api/v1/auth/login
- GET /api/v1/auth/me
"""

from fastapi import APIRouter, Depends, HTTPException, Request, status
from fastapi.security import OAuth2PasswordRequestForm
from sqlalchemy.orm import Session

from app.core.auth import create_access_token, get_current_user, verify_password
from app.core.config import settings
from app.core.database import get_db
from app.core.login_rate_limit import login_rate_limiter
from app.models.entities import User
from app.repositories.entities import UserRepository
from app.schemas.schemas import TokenResponse, UserResponse

router = APIRouter(tags=["auth"])


@router.post("/login", response_model=TokenResponse)
def login(
    request: Request,
    form_data: OAuth2PasswordRequestForm = Depends(),
    db: Session = Depends(get_db),
) -> TokenResponse:
    if settings.login_rate_limit_enabled:
        client_ip = request.client.host if request.client else "unknown"
        retry_after = login_rate_limiter.check(
            client_ip,
            form_data.username,
            settings.login_attempts_per_minute,
        )
        if retry_after is not None:
            raise HTTPException(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                detail={
                    "error": {
                        "code": "LOGIN_RATE_LIMITED",
                        "message": "Too many login attempts. Try again later.",
                        "details": [],
                    }
                },
                headers={"Retry-After": str(retry_after)},
            )

    user_repo = UserRepository(db)
    user = user_repo.get_by_email(form_data.username)
    if not user or not verify_password(form_data.password, user.password_hash):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail={"error": {"code": "INVALID_CREDENTIALS", "message": "Incorrect email or password", "details": []}},
            headers={"WWW-Authenticate": "Bearer"},
        )
    if not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={"error": {"code": "INACTIVE_USER", "message": "User account is disabled", "details": []}},
        )

    access_token = create_access_token(data={"sub": str(user.id), "role": user.role})
    return TokenResponse(access_token=access_token, token_type="bearer", role=user.role, data_status="SIMULATED")


@router.get("/me", response_model=UserResponse)
def get_me(current_user: User = Depends(get_current_user)) -> UserResponse:
    return UserResponse.model_validate(current_user)
