"""
Logging configuration for RailSync backend.

Call setup_logging() once at application startup (inside the lifespan handler).
"""

import logging
import sys

from app.core.config import settings


def setup_logging() -> None:
    """Configure root logger with a structured format and the configured level."""
    level = getattr(logging, settings.log_level.upper(), logging.INFO)

    fmt = (
        "%(asctime)s | %(levelname)-8s | %(name)s"
        " | request_id=%(request_id)s | %(message)s"
        if False  # structured extra not injected at root level; use filter below
        else "%(asctime)s | %(levelname)-8s | %(name)s | %(message)s"
    )

    logging.basicConfig(
        level=level,
        format=fmt,
        handlers=[logging.StreamHandler(sys.stdout)],
        force=True,
    )

    # Quieten noisy third-party loggers
    for noisy in ("uvicorn.access", "sqlalchemy.engine"):
        logging.getLogger(noisy).setLevel(logging.WARNING)
