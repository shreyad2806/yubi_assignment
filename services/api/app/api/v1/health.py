"""Health and readiness API endpoints."""

from __future__ import annotations

from fastapi import APIRouter, Depends, status
from fastapi.responses import JSONResponse
from sqlalchemy.ext.asyncio import AsyncEngine

from app.core.config import Settings, get_settings
from app.db.health import check_database_health
from app.db.session import get_engine
from app.schemas.health import (
    DatabaseCheck,
    HealthResponse,
    ReadinessChecks,
    ReadinessResponse,
)

router = APIRouter(tags=["Health"])


def build_health_response(settings: Settings) -> HealthResponse:
    """Build liveness response from application settings."""
    return HealthResponse(
        status="healthy",
        service=settings.APP_NAME,
        version=settings.APP_VERSION,
    )


async def build_readiness_response(
    engine: AsyncEngine | None,
) -> tuple[int, ReadinessResponse]:
    """Check required dependencies and return HTTP status code and payload."""
    db_status = await check_database_health(engine)

    if db_status.connected:
        payload = ReadinessResponse(
            status="ready",
            checks=ReadinessChecks(
                database=DatabaseCheck(status="connected"),
            ),
        )
        return status.HTTP_200_OK, payload

    payload = ReadinessResponse(
        status="not_ready",
        checks=ReadinessChecks(
            database=DatabaseCheck(
                status="disconnected",
                detail=db_status.detail,
            ),
        ),
    )
    return status.HTTP_503_SERVICE_UNAVAILABLE, payload


@router.get(
    "/health",
    response_model=HealthResponse,
    status_code=status.HTTP_200_OK,
    summary="Liveness check",
    description="Returns HTTP 200 when the API process is running.",
)
async def health_check(
    settings: Settings = Depends(get_settings),
) -> HealthResponse:
    """Liveness probe endpoint (does not require database connectivity)."""
    return build_health_response(settings)


@router.get(
    "/ready",
    response_model=ReadinessResponse,
    responses={
        status.HTTP_200_OK: {"model": ReadinessResponse},
        status.HTTP_503_SERVICE_UNAVAILABLE: {"model": ReadinessResponse},
    },
    summary="Readiness check",
    description="Verifies PostgreSQL connectivity before accepting traffic.",
)
async def readiness_check(
    engine: AsyncEngine | None = Depends(get_engine),
) -> JSONResponse:
    """Readiness probe endpoint verifying PostgreSQL connectivity."""
    http_status, payload = await build_readiness_response(engine)
    return JSONResponse(
        status_code=http_status,
        content=payload.model_dump(exclude_none=True),
    )
