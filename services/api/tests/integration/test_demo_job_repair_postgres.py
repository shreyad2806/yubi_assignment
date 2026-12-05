"""PostgreSQL tests for demo evaluation trigger seeding and repair."""

from __future__ import annotations

import os
import uuid
from collections.abc import AsyncIterator
from datetime import UTC, datetime
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine

from app.models.agent import Agent
from app.models.call import Call
from app.models.enums import EvaluationJobStatus, EvaluationRunTrigger
from app.models.job import EvaluationJob
from app.models.workspace import Workspace
from scripts.repair_demo_jobs import repair_pending_demo_jobs
from scripts.seed_demo import WORKSPACE_SLUG, seed_calls


def _test_database_url() -> str:
    value = os.getenv("TEST_DATABASE_URL", "").strip()
    if not value:
        pytest.fail("TEST_DATABASE_URL must be set for demo-job integration tests.")
    return value


@pytest.fixture(scope="module", autouse=True)
def _apply_migrations() -> None:
    api_dir = Path(__file__).resolve().parents[2]
    config = Config(str(api_dir / "alembic.ini"))
    config.set_main_option("script_location", str(api_dir / "migrations"))
    config.set_main_option("sqlalchemy.url", _test_database_url())
    command.upgrade(config, "head")


@pytest.fixture
async def session() -> AsyncIterator[AsyncSession]:
    engine = create_async_engine(_test_database_url())
    async with engine.connect() as connection:
        transaction = await connection.begin()
        db = AsyncSession(
            bind=connection,
            expire_on_commit=False,
            join_transaction_mode="create_savepoint",
        )
        try:
            yield db
        finally:
            await db.close()
            if transaction.is_active:
                await transaction.rollback()
    await engine.dispose()


async def _workspace_and_agent(
    session: AsyncSession,
    *,
    slug: str,
) -> tuple[Workspace, Agent]:
    workspace = Workspace(
        name=f"Demo Repair Test {slug}",
        slug=slug,
        status="active",
        settings={},
    )
    session.add(workspace)
    await session.flush()
    agent = Agent(
        workspace_id=workspace.id,
        name=f"Demo Repair Agent {slug}",
        status="active",
    )
    session.add(agent)
    await session.flush()
    return workspace, agent


async def _job(
    session: AsyncSession,
    *,
    workspace_id: uuid.UUID,
    agent_id: uuid.UUID,
    status: str,
    payload: dict[str, object],
) -> EvaluationJob:
    call = Call(
        workspace_id=workspace_id,
        agent_id=agent_id,
        direction="inbound",
        started_at=datetime.now(UTC),
    )
    session.add(call)
    await session.flush()
    job = EvaluationJob(
        workspace_id=workspace_id,
        call_id=call.id,
        status=status,
        attempts=0,
        max_attempts=3,
        payload=payload,
        locked_by="active-worker" if status == "processing" else None,
    )
    session.add(job)
    await session.flush()
    return job


async def test_seeded_demo_jobs_use_supported_batch_trigger(
    session: AsyncSession,
) -> None:
    async with session.begin():
        workspace, agent = await _workspace_and_agent(
            session,
            slug=WORKSPACE_SLUG,
        )
        created = await seed_calls(session, workspace, agent)
        jobs = (
            await session.execute(
                select(EvaluationJob).where(
                    EvaluationJob.workspace_id == workspace.id
                )
            )
        ).scalars().all()

    supported_triggers = {trigger.value for trigger in EvaluationRunTrigger}
    assert created == 24
    assert len(jobs) == 24
    assert all(job.payload["trigger"] == EvaluationRunTrigger.BATCH.value for job in jobs)
    assert all(job.payload["trigger"] in supported_triggers for job in jobs)


async def test_repair_updates_only_matching_pending_demo_job_triggers(
    session: AsyncSession,
) -> None:
    async with session.begin():
        demo_workspace, demo_agent = await _workspace_and_agent(
            session,
            slug=WORKSPACE_SLUG,
        )
        other_workspace, other_agent = await _workspace_and_agent(
            session,
            slug=f"not-demo-{uuid.uuid4().hex}",
        )
        matching_one = await _job(
            session,
            workspace_id=demo_workspace.id,
            agent_id=demo_agent.id,
            status=EvaluationJobStatus.PENDING.value,
            payload={
                "trigger": "synthetic_demo_seed",
                "seed_version": 1,
                "custom": {"preserve": True},
            },
        )
        matching_two = await _job(
            session,
            workspace_id=demo_workspace.id,
            agent_id=demo_agent.id,
            status=EvaluationJobStatus.PENDING.value,
            payload={"trigger": "synthetic_demo_seed", "batch_id": "repair-me"},
        )
        other_trigger = await _job(
            session,
            workspace_id=demo_workspace.id,
            agent_id=demo_agent.id,
            status=EvaluationJobStatus.PENDING.value,
            payload={"trigger": "batch", "seed_version": 1},
        )
        completed = await _job(
            session,
            workspace_id=demo_workspace.id,
            agent_id=demo_agent.id,
            status=EvaluationJobStatus.COMPLETED.value,
            payload={"trigger": "synthetic_demo_seed", "keep": "completed"},
        )
        processing = await _job(
            session,
            workspace_id=demo_workspace.id,
            agent_id=demo_agent.id,
            status=EvaluationJobStatus.PROCESSING.value,
            payload={"trigger": "synthetic_demo_seed", "keep": "processing"},
        )
        other_workspace_job = await _job(
            session,
            workspace_id=other_workspace.id,
            agent_id=other_agent.id,
            status=EvaluationJobStatus.PENDING.value,
            payload={"trigger": "synthetic_demo_seed", "keep": "other"},
        )

        assert await repair_pending_demo_jobs(session) == 2
        assert await repair_pending_demo_jobs(session) == 0

        job_ids = {
            "matching_one": matching_one.id,
            "matching_two": matching_two.id,
            "other_trigger": other_trigger.id,
            "completed": completed.id,
            "processing": processing.id,
            "other_workspace": other_workspace_job.id,
        }
        session.expire_all()
        refreshed = {
            name: await session.get(EvaluationJob, job_id)
            for name, job_id in job_ids.items()
        }

    repaired_one = refreshed["matching_one"]
    repaired_two = refreshed["matching_two"]
    assert repaired_one is not None
    assert repaired_one.payload == {
        "trigger": "batch",
        "seed_version": 1,
        "custom": {"preserve": True},
    }
    assert repaired_two is not None
    assert repaired_two.payload == {
        "trigger": "batch",
        "batch_id": "repair-me",
    }
    assert refreshed["other_trigger"].payload["trigger"] == "batch"
    assert refreshed["completed"].payload == {
        "trigger": "synthetic_demo_seed",
        "keep": "completed",
    }
    assert refreshed["processing"].payload == {
        "trigger": "synthetic_demo_seed",
        "keep": "processing",
    }
    assert refreshed["other_workspace"].payload == {
        "trigger": "synthetic_demo_seed",
        "keep": "other",
    }
