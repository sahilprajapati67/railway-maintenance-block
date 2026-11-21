from app.core.config import settings


def pytest_configure():
    settings.app_env = "test"
    settings.scheduler_test_max_deterministic_time = 10.0
