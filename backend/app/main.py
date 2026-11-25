"""
RailSync FastAPI application entry point.

Milestone 0: scaffold only.
- CORS middleware
- Request-ID middleware (adds X-Request-ID to every request/response)
- Consistent error response body
- /api/v1/health and /api/v1/ready endpoints
"""

import logging
import uuid
from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException, Request, WebSocket
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.api.v1.router import api_router
from app.core.config import settings
from app.core.logging_config import setup_logging
from app.websocket.operations import operations_websocket

logger = logging.getLogger(__name__)


# ── Lifespan ──────────────────────────────────────────────────────────────────

@asynccontextmanager
async def lifespan(app: FastAPI):
    """Application startup / shutdown lifecycle."""
    setup_logging()
    logger.info(
        "RailSync API starting up | env=%s | connector_backend=%s",
        settings.app_env,
        settings.connector_backend,
    )
    yield
    logger.info("RailSync API shutting down")


# ── App factory ───────────────────────────────────────────────────────────────

app = FastAPI(
    title="RailSync API",
    description=(
        "AI-powered railway maintenance planning and block-scheduling prototype. "
        "SIMULATED data only — not connected to any live railway system."
    ),
    version="0.1.0",
    docs_url=f"{settings.api_v1_prefix}/docs",
    redoc_url=f"{settings.api_v1_prefix}/redoc",
    openapi_url=f"{settings.api_v1_prefix}/openapi.json",
    lifespan=lifespan,
)

# ── CORS ──────────────────────────────────────────────────────────────────────

app.add_middleware(
    CORSMiddleware,
    allow_origins=[settings.frontend_origin],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.websocket("/api/v1/ws/operations")
async def operations_websocket_route(websocket: WebSocket):
    await operations_websocket(websocket)

# ── Request-ID middleware ─────────────────────────────────────────────────────

@app.middleware("http")
async def add_request_id_middleware(request: Request, call_next):
    """
    Attach a request ID to every request.
    Uses the client-supplied X-Request-ID if present; otherwise generates one.
    Echoes the ID in the response header.
    """
    request_id = request.headers.get("X-Request-ID") or str(uuid.uuid4())
    request.state.request_id = request_id
    response = await call_next(request)
    content_type = response.headers.get("content-type", "")
    media_type = content_type.split(";", 1)[0].strip().lower()
    if (
        (media_type == "application/json" or media_type.endswith("+json"))
        and "charset=" not in content_type.lower()
    ):
        response.headers["content-type"] = f"{content_type}; charset=utf-8"
    response.headers["X-Request-ID"] = request_id
    return response


# ── Exception handlers ────────────────────────────────────────────────────────

def _error_body(code: str, message: str, details: list | None = None) -> dict:
    """Return a consistent error response body per 06_API_SPECIFICATION §1."""
    return {"error": {"code": code, "message": message, "details": details or []}}


@app.exception_handler(RequestValidationError)
async def validation_exception_handler(
    request: Request, exc: RequestValidationError
) -> JSONResponse:
    return JSONResponse(
        status_code=422,
        content=_error_body(
            "VALIDATION_ERROR",
            "The request could not be processed.",
            [str(e) for e in exc.errors()],
        ),
    )


@app.exception_handler(HTTPException)
async def http_exception_handler(request: Request, exc: HTTPException) -> JSONResponse:
    if isinstance(exc.detail, dict) and "error" in exc.detail:
        body = exc.detail
    else:
        body = _error_body(
            "HTTP_ERROR",
            str(exc.detail),
            [],
        )
    return JSONResponse(
        status_code=exc.status_code,
        content=body,
        headers=exc.headers,
    )


@app.exception_handler(Exception)
async def generic_exception_handler(request: Request, exc: Exception) -> JSONResponse:
    request_id = getattr(request.state, "request_id", "unknown")
    logger.error(
        "Unhandled exception | request_id=%s | %s: %s",
        request_id,
        type(exc).__name__,
        exc,
        exc_info=True,
    )
    return JSONResponse(
        status_code=500,
        content=_error_body(
            "INTERNAL_SERVER_ERROR",
            "An unexpected error occurred.",
        ),
    )


# ── Routers ───────────────────────────────────────────────────────────────────

app.include_router(api_router, prefix=settings.api_v1_prefix)
