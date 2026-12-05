"""Shared repository query, pagination, and PostgreSQL error inspection helpers."""

from __future__ import annotations

from typing import Any

from sqlalchemy import Select, func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession


def escape_like(term: str) -> str:
    """Escape SQL LIKE/ILIKE wildcard characters in user search input."""
    return term.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


async def execute_paginated(
    session: AsyncSession,
    stmt: Select[Any],
    *,
    limit: int,
    offset: int,
) -> tuple[list[Any], int]:
    """Execute a filtered, ordered SQLAlchemy select with SQL-side total count."""
    count_stmt = select(func.count()).select_from(stmt.order_by(None).subquery())
    total = int((await session.execute(count_stmt)).scalar_one())
    rows = list(
        (await session.execute(stmt.limit(limit).offset(offset))).scalars().all()
    )
    return rows, total


def extract_constraint_name(exc: IntegrityError) -> str | None:
    """Extract violated PostgreSQL constraint or index name from an IntegrityError."""
    orig = getattr(exc, "orig", None)
    if orig is None:
        return None
    for candidate in (orig, getattr(orig, "__cause__", None)):
        if candidate is None:
            continue
        name = getattr(candidate, "constraint_name", None)
        if isinstance(name, str) and name:
            return name
    return None
