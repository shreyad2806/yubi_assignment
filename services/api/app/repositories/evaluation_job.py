"""Workspace-scoped repository for queued evaluation jobs."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Any
from uuid import UUID, uuid4

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.logging import sanitize_string
from app.models.call import Call
from app.models.enums import CallStatus, EvaluationJobStatus
from app.models.job import EvaluationJob
from app.repositories.audit import AuditRepository


class StaleEvaluationJobClaimError(RuntimeError):
    """Raised when a worker no longer owns a live evaluation job lease."""


@dataclass(frozen=True, slots=True)
class EvaluationJobClaim:
    """Lease token and immutable job identifiers assigned to one worker attempt."""

    job_id: UUID
    workspace_id: UUID
    call_id: UUID
    worker_id: str
    lease_token: str
    attempts: int
    max_attempts: int
    payload: dict[str, Any]


def retry_delay_seconds(
    attempts: int,
    *,
    base_seconds: int,
    max_seconds: int,
) -> int:
    """Return capped exponential backoff for a one-based attempt number."""
    if attempts < 1:
        raise ValueError("attempts must be at least 1.")
    if base_seconds < 1:
        raise ValueError("base_seconds must be at least 1.")
    if max_seconds < base_seconds:
        raise ValueError("max_seconds must be greater than or equal to base_seconds.")
    return min(base_seconds * (2 ** min(attempts - 1, 62)), max_seconds)


class EvaluationJobRepository:
    """Data access methods for the evaluation_jobs queue table."""

    @staticmethod
    async def create_for_call(
        session: AsyncSession,
        *,
        workspace_id: UUID,
        call_id: UUID,
        payload: dict[str, Any] | None = None,
        max_attempts: int | None = None,
    ) -> EvaluationJob:
        if max_attempts is None:
            max_attempts = get_settings().WORKER_MAX_ATTEMPTS
        if max_attempts < 1:
            raise ValueError("max_attempts must be at least 1.")
        job = EvaluationJob(
            workspace_id=workspace_id,
            call_id=call_id,
            evaluation_run_id=None,
            status=EvaluationJobStatus.PENDING.value,
            max_attempts=max_attempts,
            payload=payload or {"trigger": "ingestion"},
        )
        session.add(job)
        await session.flush()
        await session.refresh(job)
        return job

    @staticmethod
    async def claim_one(
        session: AsyncSession,
        *,
        worker_id: str,
        workspace_id: UUID | None = None,
        lease_seconds: int | None = None,
        retry_base_seconds: int | None = None,
        retry_max_seconds: int | None = None,
        now: datetime | None = None,
        recovery_limit: int = 100,
    ) -> EvaluationJobClaim | None:
        """Recover expired leases and atomically claim the highest-priority due job.

        The caller owns the transaction and must commit before starting work.
        """
        settings = get_settings()
        if lease_seconds is None:
            lease_seconds = settings.WORKER_LEASE_SECONDS
        if retry_base_seconds is None:
            retry_base_seconds = settings.WORKER_RETRY_BASE_SECONDS
        if retry_max_seconds is None:
            retry_max_seconds = settings.WORKER_RETRY_MAX_SECONDS
        _validate_worker_options(
            worker_id=worker_id,
            lease_seconds=lease_seconds,
            retry_base_seconds=retry_base_seconds,
            retry_max_seconds=retry_max_seconds,
            recovery_limit=recovery_limit,
        )
        current_time = _utc_now(now)
        await EvaluationJobRepository._recover_expired_leases(
            session,
            workspace_id=workspace_id,
            now=current_time,
            lease_seconds=lease_seconds,
            retry_base_seconds=retry_base_seconds,
            retry_max_seconds=retry_max_seconds,
            limit=recovery_limit,
        )

        stmt = (
            select(EvaluationJob)
            .where(
                EvaluationJob.status == EvaluationJobStatus.PENDING.value,
                EvaluationJob.available_at <= current_time,
            )
        )
        if workspace_id is not None:
            stmt = stmt.where(EvaluationJob.workspace_id == workspace_id)
        stmt = (
            stmt
            .order_by(
                EvaluationJob.priority.desc(),
                EvaluationJob.available_at.asc(),
                EvaluationJob.created_at.asc(),
                EvaluationJob.id.asc(),
            )
            .limit(1)
            .with_for_update(skip_locked=True)
        )
        job = (await session.execute(stmt)).scalar_one_or_none()
        if job is None:
            return None

        lease_token = f"{worker_id}:{uuid4().hex}"
        job.status = EvaluationJobStatus.PROCESSING.value
        job.attempts += 1
        job.locked_by = lease_token
        job.locked_at = current_time
        await session.flush()

        call = (
            await session.execute(
                select(Call)
                .where(
                    Call.workspace_id == job.workspace_id,
                    Call.id == job.call_id,
                )
                .with_for_update()
            )
        ).scalar_one()
        call.status = CallStatus.EVALUATING.value
        await session.flush()
        await AuditRepository.create(
            session,
            workspace_id=job.workspace_id,
            action="evaluation_job.claimed",
            entity_type="evaluation_job",
            entity_id=job.id,
            call_id=job.call_id,
            metadata={
                "attempt": job.attempts,
                "max_attempts": job.max_attempts,
                "worker_id": worker_id,
            },
        )
        return EvaluationJobClaim(
            job_id=job.id,
            workspace_id=job.workspace_id,
            call_id=job.call_id,
            worker_id=worker_id,
            lease_token=lease_token,
            attempts=job.attempts,
            max_attempts=job.max_attempts,
            payload=dict(job.payload),
        )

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

    @staticmethod
    async def renew_lease(
        session: AsyncSession,
        *,
        claim: EvaluationJobClaim,
        lease_seconds: int | None = None,
        now: datetime | None = None,
    ) -> None:
        """Extend a live lease only while its exact claim token still owns the job."""
        if lease_seconds is None:
            lease_seconds = get_settings().WORKER_LEASE_SECONDS
        if lease_seconds < 1:
            raise ValueError("lease_seconds must be at least 1.")
        current_time = _utc_now(now)
        job = await EvaluationJobRepository._get_owned_claim(
            session,
            claim=claim,
            now=current_time,
            lease_seconds=lease_seconds,
        )
        job.locked_at = current_time
        await session.flush()

    @staticmethod
    async def complete(
        session: AsyncSession,
        *,
        claim: EvaluationJobClaim,
        evaluation_run_id: UUID,
        outcome: str,
        lease_seconds: int | None = None,
        now: datetime | None = None,
    ) -> None:
        """Complete a job and its call only while the exact live claim owns it."""
        if lease_seconds is None:
            lease_seconds = get_settings().WORKER_LEASE_SECONDS
        current_time = _utc_now(now)
        job = await EvaluationJobRepository._get_owned_claim(
            session,
            claim=claim,
            now=current_time,
            lease_seconds=lease_seconds,
        )
        call = (
            await session.execute(
                select(Call)
                .where(
                    Call.workspace_id == job.workspace_id,
                    Call.id == job.call_id,
                )
                .with_for_update()
            )
        ).scalar_one()
        job.status = EvaluationJobStatus.COMPLETED.value
        job.evaluation_run_id = evaluation_run_id
        job.locked_by = None
        job.locked_at = None
        job.last_error = None
        call.status = CallStatus.EVALUATED.value
        await session.flush()
        await AuditRepository.create(
            session,
            workspace_id=job.workspace_id,
            action="evaluation_job.completed",
            entity_type="evaluation_job",
            entity_id=job.id,
            call_id=job.call_id,
            metadata={
                "attempt": job.attempts,
                "evaluation_run_id": str(evaluation_run_id),
                "overall_outcome": outcome,
            },
        )

    @staticmethod
    async def verify_live_claim(
        session: AsyncSession,
        *,
        claim: EvaluationJobClaim,
        lease_seconds: int,
        now: datetime | None = None,
    ) -> None:
        """Lock and validate a claim before other worker-owned rows are locked."""
        await EvaluationJobRepository._get_owned_claim(
            session,
            claim=claim,
            now=_utc_now(now),
            lease_seconds=lease_seconds,
        )

    @staticmethod
    async def record_failure(
        session: AsyncSession,
        *,
        claim: EvaluationJobClaim,
        error: Exception | str,
        lease_seconds: int | None = None,
        retry_base_seconds: int | None = None,
        retry_max_seconds: int | None = None,
        now: datetime | None = None,
    ) -> str:
        """Schedule a retry or mark the job and call terminally failed."""
        settings = get_settings()
        if lease_seconds is None:
            lease_seconds = settings.WORKER_LEASE_SECONDS
        if retry_base_seconds is None:
            retry_base_seconds = settings.WORKER_RETRY_BASE_SECONDS
        if retry_max_seconds is None:
            retry_max_seconds = settings.WORKER_RETRY_MAX_SECONDS
        if retry_base_seconds < 1 or retry_max_seconds < retry_base_seconds:
            raise ValueError(
                "Retry delay limits must be positive and max >= base."
            )
        current_time = _utc_now(now)
        job = await EvaluationJobRepository._get_owned_claim(
            session,
            claim=claim,
            now=current_time,
            lease_seconds=lease_seconds,
        )
        message = sanitize_string(str(error))[:4000] or "Evaluation job failed."
        job.last_error = message
        job.locked_by = None
        job.locked_at = None

        if job.attempts >= job.max_attempts:
            job.status = EvaluationJobStatus.FAILED.value
            await EvaluationJobRepository._set_call_status(
                session,
                workspace_id=job.workspace_id,
                call_id=job.call_id,
                status=CallStatus.FAILED.value,
            )
            action = "evaluation_job.failed"
            details = {
                "attempts": job.attempts,
                "max_attempts": job.max_attempts,
                "error": message,
                "reason": "processing_error",
            }
        else:
            delay = retry_delay_seconds(
                job.attempts,
                base_seconds=retry_base_seconds,
                max_seconds=retry_max_seconds,
            )
            job.status = EvaluationJobStatus.PENDING.value
            job.available_at = current_time + timedelta(seconds=delay)
            action = "evaluation_job.retried"
            details = {
                "attempt": job.attempts,
                "max_attempts": job.max_attempts,
                "error": message,
                "retry_after_seconds": delay,
                "reason": "processing_error",
            }
        await session.flush()
        await AuditRepository.create(
            session,
            workspace_id=job.workspace_id,
            action=action,
            entity_type="evaluation_job",
            entity_id=job.id,
            call_id=job.call_id,
            metadata=details,
        )
        return job.status

    @staticmethod
    async def _recover_expired_leases(
        session: AsyncSession,
        *,
        workspace_id: UUID | None,
        now: datetime,
        lease_seconds: int,
        retry_base_seconds: int,
        retry_max_seconds: int,
        limit: int,
    ) -> None:
        expired_stmt = (
            select(EvaluationJob)
            .where(
                EvaluationJob.status == EvaluationJobStatus.PROCESSING.value,
                EvaluationJob.locked_at <= now - timedelta(seconds=lease_seconds),
            )
        )
        if workspace_id is not None:
            expired_stmt = expired_stmt.where(
                EvaluationJob.workspace_id == workspace_id
            )
        expired_stmt = (
            expired_stmt
            .order_by(EvaluationJob.locked_at.asc(), EvaluationJob.id.asc())
            .limit(limit)
            .with_for_update(skip_locked=True)
        )
        expired_jobs = (await session.execute(expired_stmt)).scalars().all()
        for job in expired_jobs:
            job.last_error = "Worker lease expired."
            job.locked_by = None
            job.locked_at = None
            if job.attempts >= job.max_attempts:
                job.status = EvaluationJobStatus.FAILED.value
                await EvaluationJobRepository._set_call_status(
                    session,
                    workspace_id=job.workspace_id,
                    call_id=job.call_id,
                    status=CallStatus.FAILED.value,
                )
                action = "evaluation_job.failed"
                details = {
                    "attempts": job.attempts,
                    "max_attempts": job.max_attempts,
                    "reason": "lease_expired",
                }
            else:
                delay = retry_delay_seconds(
                    job.attempts,
                    base_seconds=retry_base_seconds,
                    max_seconds=retry_max_seconds,
                )
                job.status = EvaluationJobStatus.PENDING.value
                job.available_at = now + timedelta(seconds=delay)
                action = "evaluation_job.retried"
                details = {
                    "attempt": job.attempts,
                    "max_attempts": job.max_attempts,
                    "retry_after_seconds": delay,
                    "reason": "lease_expired",
                }
            await AuditRepository.create(
                session,
                workspace_id=job.workspace_id,
                action=action,
                entity_type="evaluation_job",
                entity_id=job.id,
                call_id=job.call_id,
                metadata=details,
            )
        await session.flush()

    @staticmethod
    async def _get_owned_claim(
        session: AsyncSession,
        *,
        claim: EvaluationJobClaim,
        now: datetime,
        lease_seconds: int,
    ) -> EvaluationJob:
        if lease_seconds < 1:
            raise ValueError("lease_seconds must be at least 1.")
        stmt = (
            select(EvaluationJob)
            .where(
                EvaluationJob.id == claim.job_id,
                EvaluationJob.workspace_id == claim.workspace_id,
            )
            .with_for_update()
        )
        job = (await session.execute(stmt)).scalar_one_or_none()
        cutoff = now - timedelta(seconds=lease_seconds)
        if (
            job is None
            or job.status != EvaluationJobStatus.PROCESSING.value
            or job.locked_by != claim.lease_token
            or job.locked_at is None
            or job.locked_at <= cutoff
        ):
            raise StaleEvaluationJobClaimError(
                f"Worker {claim.worker_id!r} no longer owns a live claim "
                f"for evaluation job {claim.job_id}."
            )
        return job

    @staticmethod
    async def _set_call_status(
        session: AsyncSession,
        *,
        workspace_id: UUID,
        call_id: UUID,
        status: str,
    ) -> None:
        await session.execute(
            Call.__table__.update()
            .where(
                Call.workspace_id == workspace_id,
                Call.id == call_id,
            )
            .values(status=status)
        )


def _validate_worker_options(
    *,
    worker_id: str,
    lease_seconds: int,
    retry_base_seconds: int,
    retry_max_seconds: int,
    recovery_limit: int,
) -> None:
    if not worker_id.strip() or len(worker_id) > 200:
        raise ValueError("worker_id must contain 1 to 200 non-whitespace characters.")
    if lease_seconds < 1:
        raise ValueError("lease_seconds must be at least 1.")
    if retry_base_seconds < 1 or retry_max_seconds < retry_base_seconds:
        raise ValueError("Retry delay limits must be positive and max >= base.")
    if recovery_limit < 1:
        raise ValueError("recovery_limit must be at least 1.")


def _utc_now(value: datetime | None) -> datetime:
    current_time = value or datetime.now(UTC)
    if current_time.tzinfo is None or current_time.utcoffset() is None:
        raise ValueError("Worker timestamps must be timezone-aware.")
    return current_time.astimezone(UTC)
