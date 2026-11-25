import pytest
from fastapi.testclient import TestClient

from app.core.config import Settings, settings
from app.core.login_rate_limit import login_rate_limiter
from app.main import app
from app.repositories.entities import UserRepository
from app.schemas.schemas import AdminUserCreateRequest


def test_admin_user_schema_normalizes_email_and_enforces_password_policy():
    request = AdminUserCreateRequest.model_validate(
        {
            "email": " New.User@Example.Test ",
            "role": "PLANNER",
            "password": "SecurePassword123",
        }
    )
    assert request.email == "new.user@example.test"

    with pytest.raises(ValueError, match="uppercase letter"):
        AdminUserCreateRequest.model_validate(
            {
                "email": "weak@example.test",
                "role": "PLANNER",
                "password": "weakpassword123",
            }
        )
    with pytest.raises(ValueError, match="72 UTF-8 bytes"):
        AdminUserCreateRequest.model_validate(
            {
                "email": "long@example.test",
                "role": "PLANNER",
                "password": f"SecurePassword123{'x' * 72}",
            }
        )


def test_production_settings_reject_default_or_empty_secret():
    with pytest.raises(ValueError, match="SECRET_KEY must be set"):
        Settings(app_env="production")
    with pytest.raises(ValueError, match="SECRET_KEY must be set"):
        Settings(app_env="production", secret_key="")
    Settings(app_env="production", secret_key="configured-production-secret")


def test_cors_allows_only_configured_frontend_origin():
    with TestClient(app) as client:
        allowed = client.options(
            "/api/v1/health",
            headers={
                "Origin": settings.frontend_origin,
                "Access-Control-Request-Method": "GET",
            },
        )
        denied = client.options(
            "/api/v1/health",
            headers={
                "Origin": "https://not-the-frontend.example",
                "Access-Control-Request-Method": "GET",
            },
        )

    assert allowed.status_code == 200
    assert allowed.headers["access-control-allow-origin"] == settings.frontend_origin
    assert "access-control-allow-origin" not in denied.headers


def test_json_api_response_declares_utf8_charset():
    with TestClient(app) as client:
        response = client.get("/api/v1/health")

    assert response.status_code == 200
    assert response.headers["content-type"] == "application/json; charset=utf-8"


def test_login_rate_limit_is_per_ip_and_email_and_returns_standard_error(
    monkeypatch,
):
    monkeypatch.setattr(settings, "login_rate_limit_enabled", True)
    monkeypatch.setattr(settings, "login_attempts_per_minute", 2)
    monkeypatch.setattr(UserRepository, "get_by_email", lambda _self, _email: None)
    login_rate_limiter.clear()

    try:
        with TestClient(app) as client:
            for _ in range(2):
                response = client.post(
                    "/api/v1/auth/login",
                    data={"username": "planner@example.test", "password": "invalid"},
                )
                assert response.status_code == 401

            limited = client.post(
                "/api/v1/auth/login",
                data={"username": "planner@example.test", "password": "invalid"},
            )
            other_email = client.post(
                "/api/v1/auth/login",
                data={"username": "reviewer@example.test", "password": "invalid"},
            )

        assert limited.status_code == 429
        assert limited.json() == {
            "error": {
                "code": "LOGIN_RATE_LIMITED",
                "message": "Too many login attempts. Try again later.",
                "details": [],
            }
        }
        assert int(limited.headers["Retry-After"]) > 0
        assert other_email.status_code == 401
        assert login_rate_limiter.check(
            "different-client-ip", "planner@example.test", 2
        ) is None
    finally:
        login_rate_limiter.clear()


def test_unhandled_500_response_does_not_expose_exception_or_traceback():
    route_path = "/_test/forced-internal-error"

    def raise_for_test():
        raise RuntimeError("private forced exception")

    app.add_api_route(route_path, raise_for_test, methods=["GET"])
    try:
        with TestClient(app, raise_server_exceptions=False) as client:
            response = client.get(route_path)
    finally:
        app.router.routes = [
            route
            for route in app.router.routes
            if getattr(route, "path", None) != route_path
        ]

    assert response.status_code == 500
    assert response.json() == {
        "error": {
            "code": "INTERNAL_SERVER_ERROR",
            "message": "An unexpected error occurred.",
            "details": [],
        }
    }
    assert "private forced exception" not in response.text
    assert "Traceback" not in response.text
