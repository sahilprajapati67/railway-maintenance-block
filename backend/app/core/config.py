"""
Application settings loaded from environment variables / .env file.

All fields have safe defaults so the app starts (and tests run) without a
.env file present. Production deployments MUST override SECRET_KEY and
DATABASE_URL.
"""

from pathlib import Path

from pydantic import Field, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

_REPOSITORY_ROOT = Path(__file__).resolve().parents[3]
_DEFAULT_SECRET_KEY = "insecure_dev_key_replace_in_production_min_32_chars"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=(
            str(_REPOSITORY_ROOT / ".env"),
            str(_REPOSITORY_ROOT / "backend" / ".env"),
        ),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    # ── Application ───────────────────────────────────────────────────────────
    app_env: str = "development"
    api_v1_prefix: str = "/api/v1"
    secret_key: str = _DEFAULT_SECRET_KEY
    log_level: str = "INFO"
    login_rate_limit_enabled: bool = True
    login_attempts_per_minute: int = Field(default=5, ge=1)

    # ── Database ──────────────────────────────────────────────────────────────
    database_url: str = (
        "postgresql+psycopg://railsync:railsync_dev@localhost:5432/railsync"
    )
    test_database_url: str = (
        "postgresql+psycopg://railsync:railsync_dev@localhost:5432/railsync_test"
    )

    @field_validator("database_url", mode="before")
    @classmethod
    def use_psycopg_driver(cls, value: str) -> str:
        if value.startswith("postgres://"):
            return "postgresql+psycopg://" + value[len("postgres://"):]
        if value.startswith("postgresql://"):
            return "postgresql+psycopg://" + value[len("postgresql://"):]
        return value

    # ── CORS ──────────────────────────────────────────────────────────────────
    frontend_origin: str = "http://localhost:5173"

    # ── Map tiles ─────────────────────────────────────────────────────────────
    map_tile_url: str = ""
    map_attribution: str = ""

    # ── Simulation (D-03) ─────────────────────────────────────────────────────
    simulation_default_speed: float = 1.0
    simulation_tick_seconds: int = 2
    # 1x = 60 simulated seconds per real second (1 real minute ≈ 1 sim hour)
    simulation_base_rate_sim_seconds_per_real_second: int = 60

    # ── Scheduler (D-05) ──────────────────────────────────────────────────────
    scheduler_time_limit_seconds: int = 8
    scheduler_max_time_limit_seconds: int = 30
    scheduler_test_max_deterministic_time: float | None = None
    scheduler_test_random_seed: int = 42
    max_candidate_pairs: int = 5000

    # ── Dashboard and alerts (D-07, D-17) ────────────────────────────────────
    alert_low_utilisation_threshold_pct: float = Field(default=40.0, ge=0, le=100)
    dashboard_on_time_delay_threshold_minutes: int = Field(default=5, ge=0)
    asset_health_threshold: float = Field(default=50.0, ge=0, le=100)

    # ── Connectors (D-06) ─────────────────────────────────────────────────────
    connector_backend: str = "simulated"

    # ── Corridor (D-02) ───────────────────────────────────────────────────────
    corridor_seed: int = 42

    # ── AI priority (D-09) ────────────────────────────────────────────────
    priority_rule_weights: dict[str, int] = {
        "severity": 30,
        "asset_criticality": 25,
        "urgency": 20,
        "overdue": 15,
        "impact": 10,
    }
    priority_overdue_cap_days: int = 30
    priority_model_dir: str = str(_REPOSITORY_ROOT / "data" / "models")

    @model_validator(mode="after")
    def require_production_secret(self):
        if self.app_env.lower() == "production" and (
            not self.secret_key.strip() or self.secret_key == _DEFAULT_SECRET_KEY
        ):
            raise ValueError(
                "SECRET_KEY must be set to a non-default value in production"
            )
        return self


# Module-level singleton — import this everywhere.
settings = Settings()
