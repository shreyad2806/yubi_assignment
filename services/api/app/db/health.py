"""Asynchronous database connectivity verification."""

from __future__ import annotations

import asyncio
from dataclasses import dataclass

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine

from app.core.logging import get_logger, sanitize_string

logger = get_logger(__name__)


@dataclass(frozen=True, slots=True)
class DatabaseHealthStatus:
    """Result of an asynchronous PostgreSQL readiness probe."""

    connected: bool
    detail: str | None = None


async def check_database_health(
    engine: AsyncEngine | None,
    *,
    timeout_seconds: float = 5.0,
) -> DatabaseHealthStatus:
    """Execute a lightweight SELECT 1 query to verify PostgreSQL connectivity."""
    if engine is None:
        logger.warning("database_health_check_unconfigured")
        return DatabaseHealthStatus(
            connected=False,
            detail="Database is not configured.",
        )

    async def _probe() -> None:
        async with engine.connect() as connection:
            await connection.execute(text("SELECT 1"))

    try:
        await asyncio.wait_for(_probe(), timeout=timeout_seconds)
    except Exception as exc:
        logger.error(
            "database_health_check_failed",
            error_type=type(exc).__name__,
            error=sanitize_string(str(exc)),
        )
        return DatabaseHealthStatus(
            connected=False,
            detail="Database connectivity check failed.",
        )

    return DatabaseHealthStatus(connected=True)
