"""Workspace-scoped repository for voice-agent calls."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from typing import Any
from uuid import UUID

from sqlalchemy import or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.call import Call
from app.models.enums import CallStatus, TranscriptStatus
from app.repositories.base import escape_like, execute_paginated


@dataclass(frozen=True, slots=True)
class CallCreateData:
    """Validated values for creating a workspace-scoped call."""

    agent_id: UUID
    started_at: datetime
    direction: str
    external_call_id: str | None = None
    idempotency_key: str | None = None
    request_fingerprint: str | None = None
    ended_at: datetime | None = None
    duration_seconds: int | None = None
    channel: str | None = None
    customer_ref: str | None = None
    status: str = CallStatus.INGESTED.value
    transcript_status: str = TranscriptStatus.PENDING.value
    metadata: dict[str, Any] = field(default_factory=dict)


class CallRepository:
    """Data access methods for the calls table."""

    @staticmethod
    async def create(
        session: AsyncSession,
        *,
        workspace_id: UUID,
        values: CallCreateData,
    ) -> Call:
        call = Call(
            workspace_id=workspace_id,
            agent_id=values.agent_id,
            external_call_id=values.external_call_id,
            idempotency_key=values.idempotency_key,
            request_fingerprint=values.request_fingerprint,
            direction=values.direction,
            status=values.status,
            transcript_status=values.transcript_status,
            channel=values.channel,
            customer_ref=values.customer_ref,
            started_at=values.started_at,
            ended_at=values.ended_at,
            duration_seconds=values.duration_seconds,
            raw_payload={},
            call_metadata=values.metadata,
        )
        session.add(call)
        await session.flush()
        await session.refresh(call)
        return call

    @staticmethod
    async def get_by_id(
        session: AsyncSession,
        *,
        workspace_id: UUID,
        call_id: UUID,
    ) -> Call | None:
        stmt = select(Call).where(
            Call.workspace_id == workspace_id,
            Call.id == call_id,
        )
        return (await session.execute(stmt)).scalar_one_or_none()

    @staticmethod
    async def get_by_external_id(
        session: AsyncSession,
        *,
        workspace_id: UUID,
        external_call_id: str,
    ) -> Call | None:
        stmt = select(Call).where(
            Call.workspace_id == workspace_id,
            Call.external_call_id == external_call_id,
        )
        return (await session.execute(stmt)).scalar_one_or_none()

    @staticmethod
    async def get_by_idempotency_key(
        session: AsyncSession,
        *,
        workspace_id: UUID,
        idempotency_key: str,
    ) -> Call | None:
        stmt = select(Call).where(
            Call.workspace_id == workspace_id,
            Call.idempotency_key == idempotency_key,
        )
        return (await session.execute(stmt)).scalar_one_or_none()

    @staticmethod
    async def list(
        session: AsyncSession,
        *,
        workspace_id: UUID,
        limit: int,
        offset: int,
        agent_id: UUID | None = None,
        status: str | None = None,
        direction: str | None = None,
        started_from: datetime | None = None,
        started_to: datetime | None = None,
        search: str | None = None,
    ) -> tuple[list[Call], int]:
        stmt = select(Call).where(Call.workspace_id == workspace_id)

        if agent_id is not None:
            stmt = stmt.where(Call.agent_id == agent_id)
        if status is not None:
            stmt = stmt.where(Call.status == status)
        if direction is not None:
            stmt = stmt.where(Call.direction == direction)
        if started_from is not None:
            stmt = stmt.where(Call.started_at >= started_from)
        if started_to is not None:
            stmt = stmt.where(Call.started_at <= started_to)

        if search is not None and search.strip():
            pattern = f"%{escape_like(search.strip())}%"
            stmt = stmt.where(
                or_(
                    Call.external_call_id.ilike(pattern, escape="\\"),
                    Call.customer_ref.ilike(pattern, escape="\\"),
                )
            )

        stmt = stmt.order_by(Call.started_at.desc(), Call.id.desc())
        return await execute_paginated(session, stmt, limit=limit, offset=offset)
