import pytest
from sqlalchemy import create_engine

from app.core.config import settings


def pytest_configure():
    settings.app_env = "test"
    settings.login_rate_limit_enabled = False
    settings.scheduler_test_max_deterministic_time = 10.0
    settings.scheduler_test_random_seed = 42


def pytest_sessionstart(session):
    engine = create_engine(
        settings.test_database_url,
        connect_args={"connect_timeout": 2},
    )
    try:
        with engine.connect():
            pass
    except Exception:
        pytest.exit(
            "PostgreSQL unreachable - run docker compose up -d db",
            returncode=4,
        )
    finally:
        engine.dispose()
