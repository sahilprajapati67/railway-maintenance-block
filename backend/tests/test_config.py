import pytest

from app.core.config import Settings


@pytest.mark.parametrize(
    ("database_url", "expected"),
    [
        (
            "postgres://user:pass@db.example/railsync",
            "postgresql+psycopg://user:pass@db.example/railsync",
        ),
        (
            "postgresql://user:pass@db.example/railsync",
            "postgresql+psycopg://user:pass@db.example/railsync",
        ),
        (
            "postgresql+psycopg://user:pass@db.example/railsync",
            "postgresql+psycopg://user:pass@db.example/railsync",
        ),
    ],
)
def test_database_url_uses_psycopg_driver(database_url: str, expected: str) -> None:
    assert Settings(database_url=database_url).database_url == expected
