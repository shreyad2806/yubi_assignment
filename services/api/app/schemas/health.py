"""Health and readiness check response schemas."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field

HealthStatus = Literal["healthy"]
ReadinessStatus = Literal["ready", "not_ready"]
DependencyStatus = Literal["connected", "disconnected"]


class DatabaseCheck(BaseModel):
    """PostgreSQL dependency status."""

    status: DependencyStatus
    detail: str | None = Field(
        default=None,
        description="Sanitized status detail when the database is unavailable.",
    )


class ReadinessChecks(BaseModel):
    """Collection of dependency readiness checks."""

    database: DatabaseCheck


class HealthResponse(BaseModel):
    """Liveness endpoint response."""

    status: HealthStatus = "healthy"
    service: str
    version: str


class ReadinessResponse(BaseModel):
    """Readiness endpoint response."""

    status: ReadinessStatus
    checks: ReadinessChecks
