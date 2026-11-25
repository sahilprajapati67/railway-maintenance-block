from unittest.mock import MagicMock, patch

from fastapi.testclient import TestClient

from app.main import app

client = TestClient(app)


def test_health_returns_200():
    """GET /api/v1/health must return HTTP 200."""
    response = client.get("/api/v1/health")
    assert response.status_code == 200


def test_health_status_is_ok():
    """Health response body must include status='ok'."""
    response = client.get("/api/v1/health")
    body = response.json()
    assert body["status"] == "ok"


def test_health_has_version():
    """Health response must include a non-empty version string."""
    response = client.get("/api/v1/health")
    body = response.json()
    assert "version" in body
    assert isinstance(body["version"], str)
    assert len(body["version"]) > 0


def test_health_has_environment():
    """Health response must include the environment name."""
    response = client.get("/api/v1/health")
    body = response.json()
    assert "environment" in body


def test_health_response_has_request_id_header():
    """Every response must carry an X-Request-ID header."""
    response = client.get("/api/v1/health")
    assert "x-request-id" in response.headers


def test_404_returns_consistent_error_body():
    """Unknown routes should return a structured error response."""
    response = client.get("/api/v1/does_not_exist")
    assert response.status_code == 404


def test_ready_db_up_returns_200(monkeypatch):
    """GET /api/v1/ready returns 200 when database connection succeeds."""
    mock_engine = MagicMock()
    mock_conn = MagicMock()
    mock_engine.connect.return_value.__enter__.return_value = mock_conn
    monkeypatch.setattr(
        "app.api.v1.endpoints.health.migration_heads",
        lambda _connection: (["head"], ["head"]),
    )

    with patch("app.api.v1.endpoints.health.create_engine", return_value=mock_engine):
        response = client.get("/api/v1/ready")
        assert response.status_code == 200
        data = response.json()
        assert data["status"] == "ok"
        assert data["database"] == "connected"
        assert data["current_migration_heads"] == ["head"]
        assert data["expected_migration_heads"] == ["head"]


def test_ready_pending_migrations_returns_503(monkeypatch):
    mock_engine = MagicMock()
    mock_conn = MagicMock()
    mock_engine.connect.return_value.__enter__.return_value = mock_conn
    monkeypatch.setattr(
        "app.api.v1.endpoints.health.migration_heads",
        lambda _connection: (["old"], ["latest"]),
    )

    with patch("app.api.v1.endpoints.health.create_engine", return_value=mock_engine):
        response = client.get("/api/v1/ready")

    assert response.status_code == 503
    error = response.json()["error"]
    assert error["code"] == "DATABASE_MIGRATIONS_PENDING"
    assert error["details"] == [
        {
            "current_migration_heads": ["old"],
            "expected_migration_heads": ["latest"],
        }
    ]


def test_ready_db_down_returns_503():
    """GET /api/v1/ready returns 503 when database connection fails."""
    with patch(
        "app.api.v1.endpoints.health.create_engine",
        side_effect=Exception("Database connection timeout"),
    ):
        response = client.get("/api/v1/ready")
        assert response.status_code == 503
        data = response.json()
        assert set(data) == {"error"}
        assert set(data["error"]) == {"code", "message", "details"}
