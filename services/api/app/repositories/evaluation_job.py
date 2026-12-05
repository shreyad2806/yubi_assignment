"""Workspace-scoped repository for queued evaluation jobs."""

from __future__ import annotations

from typing import Any
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.enums import EvaluationJobStatus
from app.models.job import EvaluationJob


class EvaluationJobRepository:
    """Data access methods for the evaluation_jobs queue table."""

    @staticmethod
    async def create_for_call(
        session: AsyncSession,
        *,
        workspace_id: UUID,
        call_id: UUID,
        payload: dict[str, Any] | None = None,
    ) -> EvaluationJob:
        job = EvaluationJob(
            workspace_id=workspace_id,
            call_id=call_id,
            evaluation_run_id=None,
            status=EvaluationJobStatus.PENDING.value,
            payload=payload or {"trigger": "ingestion"},
        )
        session.add(job)
        await session.flush()
        await session.refresh(job)
        return job

    @staticmethod
    async def get_latest_for_call(
        session: AsyncSession,
        *,
        workspace_id: UUID,
        call_id: UUID,
    ) -> EvaluationJob | None:
        stmt = (
            select(EvaluationJob)
            .where(
                EvaluationJob.workspace_id == workspace_id,
                EvaluationJob.call_id == call_id,
            )
            .order_by(EvaluationJob.created_at.desc(), EvaluationJob.id.desc())
            .limit(1)
        )
        return (await session.execute(stmt)).scalar_one_or_none()
