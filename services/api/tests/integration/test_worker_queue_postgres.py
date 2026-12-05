"""PostgreSQL-specific tests for atomic evaluation-job queue transitions."""

from __future__ import annotations

import os
import uuid
from collections.abc import AsyncIterator
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import select
from sqlalchemy.ext.asyncio import (
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)

from app.models import Agent, AuditEvent, Call, EvaluationJob, Workspace
from app.repositories.evaluation_job import (
    EvaluationJobClaim,
    EvaluationJobRepository,
    StaleEvaluationJobClaimError,
)


def _test_database_url() -> str:
    value = os.getenv("TEST_DATABASE_URL", "").strip()
    if not value:
        pytest.fail("TEST_DATABASE_URL must be set for worker integration tests.")
    return value


@pytest.fixture(scope="module", autouse=True)
def _apply_migrations() -> None:
    api_dir = Path(__file__).resolve().parents[2]
    config = Config(str(api_dir / "alembic.ini"))
    config.set_main_option("script_location", str(api_dir / "migrations"))
    config.set_main_option("sqlalchemy.url", _test_database_url())
    command.upgrade(config, "head")


@pytest.fixture
async def sessions() -> AsyncIterator[async_sessionmaker[AsyncSession]]:
    engine = create_async_engine(_test_database_url(), pool_size=4, max_overflow=2)
    factory = async_sessionmaker(engine, expire_on_commit=False)
    try:
        yield factory
    finally:
        await engine.dispose()


async def _create_jobs(
    sessions: async_sessionmaker[AsyncSession],
    *,
    count: int,
    max_attempts: int = 3,
) -> tuple[uuid.UUID, list[uuid.UUID]]:
    workspace_id = uuid.uuid4()
    job_ids: list[uuid.UUID] = []
    now = datetime.now(UTC)
    async with sessions() as session:
        async with session.begin():
            workspace = Workspace(
                id=workspace_id,
                name="Worker Test Workspace",
                slug=f"worker-{workspace_id.hex}",
            )
            session.add(workspace)
            await session.flush()
            agent = Agent(workspace_id=workspace_id, name="Worker Test Agent")
            session.add(agent)
            await session.flush()
            for _ in range(count):
                call = Call(
                    workspace_id=workspace_id,
                    agent_id=agent.id,
                    direction="inbound",
                    started_at=now,
                )
                session.add(call)
                await session.flush()
                job = await EvaluationJobRepository.create_for_call(
                    session,
                    workspace_id=workspace_id,
                    call_id=call.id,
                    max_attempts=max_attempts,
                )
                job_ids.append(job.id)
    return workspace_id, job_ids


async def _claim(
    session: AsyncSession,
    *,
    workspace_id: uuid.UUID,
    worker_id: str,
    now: datetime | None = None,
) -> EvaluationJobClaim | None:
    return await EvaluationJobRepository.claim_one(
        session,
        worker_id=worker_id,
        workspace_id=workspace_id,
        lease_seconds=30,
        retry_base_seconds=2,
        retry_max_seconds=16,
        now=now,
    )


async def test_concurrent_claims_skip_locked_rows_and_prevent_duplicates(
    sessions: async_sessionmaker[AsyncSession],
) -> None:
    workspace_id, job_ids = await _create_jobs(sessions, count=2)
    now = datetime.now(UTC)

    async with sessions() as first, sessions() as second:
        async with first.begin():
            first_claim = await _claim(
                first,
                workspace_id=workspace_id,
                worker_id="worker-one",
                now=now,
            )
            assert first_claim is not None
            async with second.begin():
                second_claim = await _claim(
                    second,
                    workspace_id=workspace_id,
                    worker_id="worker-two",
                    now=now,
                )
                assert second_claim is not None
                assert second_claim.job_id != first_claim.job_id
        assert {first_claim.job_id, second_claim.job_id} == set(job_ids)

    async with sessions() as first, sessions() as second:
        async with first.begin():
            only_claim = await _claim(
                first,
                workspace_id=workspace_id,
                worker_id="worker-three",
            )
            assert only_claim is None
            async with second.begin():
                no_duplicate = await _claim(
                    second,
                    workspace_id=workspace_id,
                    worker_id="worker-four",
                )
                assert no_duplicate is None

    async with sessions() as session:
        claimed_events = (
            await session.execute(
                select(AuditEvent).where(
                    AuditEvent.workspace_id == workspace_id,
                    AuditEvent.action == "evaluation_job.claimed",
                )
            )
        ).scalars().all()
    assert len(claimed_events) == 2


async def test_retries_back_off_then_mark_call_and_job_failed(
    sessions: async_sessionmaker[AsyncSession],
) -> None:
    workspace_id, job_ids = await _create_jobs(sessions, count=1, max_attempts=2)
    now = datetime.now(UTC)

    async with sessions() as session:
        async with session.begin():
            first_claim = await _claim(
                session,
                workspace_id=workspace_id,
                worker_id="retry-worker",
                now=now,
            )
            assert first_claim is not None
            assert first_claim.attempts == 1
            status = await EvaluationJobRepository.record_failure(
                session,
                claim=first_claim,
                error="temporary failure",
                lease_seconds=30,
                retry_base_seconds=2,
                retry_max_seconds=16,
                now=now,
            )
            assert status == "pending"

    async with sessions() as session:
        async with session.begin():
            job = await session.get(EvaluationJob, job_ids[0])
            assert job is not None
            assert job.available_at == now + timedelta(seconds=2)
            job.available_at = now

    async with sessions() as session:
        async with session.begin():
            second_claim = await _claim(
                session,
                workspace_id=workspace_id,
                worker_id="retry-worker",
                now=now + timedelta(seconds=3),
            )
            assert second_claim is not None
            assert second_claim.attempts == 2
            status = await EvaluationJobRepository.record_failure(
                session,
                claim=second_claim,
                error="terminal failure",
                lease_seconds=30,
                retry_base_seconds=2,
                retry_max_seconds=16,
                now=now + timedelta(seconds=3),
            )
            assert status == "failed"

    async with sessions() as session:
        job = await session.get(EvaluationJob, job_ids[0])
        call = (
            await session.execute(
                select(Call).where(
                    Call.workspace_id == workspace_id,
                    Call.id == second_claim.call_id,
                )
            )
        ).scalar_one()
        actions = (
            await session.execute(
                select(AuditEvent.action).where(
                    AuditEvent.workspace_id == workspace_id,
                    AuditEvent.entity_id == job_ids[0],
                )
            )
        ).scalars().all()
    assert job is not None and job.status == "failed"
    assert call.status == "failed"
    assert actions.count("evaluation_job.claimed") == 2
    assert actions.count("evaluation_job.retried") == 1
    assert actions.count("evaluation_job.failed") == 1


async def test_expired_lease_is_recovered_and_stale_owner_is_rejected(
    sessions: async_sessionmaker[AsyncSession],
) -> None:
    workspace_id, job_ids = await _create_jobs(sessions, count=1)
    now = datetime.now(UTC)

    async with sessions() as session:
        async with session.begin():
            stale_claim = await _claim(
                session,
                workspace_id=workspace_id,
                worker_id="crashed-worker",
                now=now,
            )
            assert stale_claim is not None

    async with sessions() as session:
        async with session.begin():
            job = await session.get(EvaluationJob, job_ids[0])
            assert job is not None
            job.locked_at = now - timedelta(seconds=31)

    async with sessions() as session:
        async with session.begin():
            assert await _claim(
                session,
                workspace_id=workspace_id,
                worker_id="recovery-worker",
                now=now,
            ) is None

    async with sessions() as session:
        async with session.begin():
            job = await session.get(EvaluationJob, job_ids[0])
            assert job is not None and job.status == "pending"
            assert job.locked_by is None
            assert job.last_error == "Worker lease expired."
            job.available_at = now

    async with sessions() as session:
        async with session.begin():
            new_claim = await _claim(
                session,
                workspace_id=workspace_id,
                worker_id="recovery-worker",
                now=now,
            )
            assert new_claim is not None
            assert new_claim.job_id == stale_claim.job_id
            assert new_claim.attempts == 2

    async with sessions() as session:
        async with session.begin():
            with pytest.raises(StaleEvaluationJobClaimError):
                await EvaluationJobRepository.renew_lease(
                    session,
                    claim=stale_claim,
                    lease_seconds=30,
                    now=now,
                )

    async with sessions() as session:
        job = await session.get(EvaluationJob, job_ids[0])
        audit = (
            await session.execute(
                select(AuditEvent).where(
                    AuditEvent.workspace_id == workspace_id,
                    AuditEvent.action == "evaluation_job.retried",
                    AuditEvent.entity_id == job_ids[0],
                )
            )
        ).scalar_one()
    assert job is not None and job.locked_by == new_claim.lease_token
    assert audit.details["reason"] == "lease_expired"
