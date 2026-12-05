"""Repair invalid pending evaluation triggers in the synthetic demo workspace.

Run from services/api:
    uv run python scripts/repair_demo_jobs.py

Only pending jobs in the `voiceguard-demo` workspace whose trigger is
`synthetic_demo_seed` are updated. The transaction preserves all other records
and payload fields.
"""

from __future__ import annotations

import asyncio

from sqlalchemy import func, literal, select, update
from sqlalchemy.dialects.postgresql import JSONB, array
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.db.session import create_db_engine, create_session_factory
from app.models.enums import EvaluationJobStatus, EvaluationRunTrigger
from app.models.job import EvaluationJob
from app.models.workspace import Workspace

WORKSPACE_SLUG = "voiceguard-demo"
INVALID_TRIGGER = "synthetic_demo_seed"


async def repair_pending_demo_jobs(session: AsyncSession) -> int:
    """Update matching demo job triggers and return the affected row count."""
    demo_workspace_id = (
        select(Workspace.id)
        .where(Workspace.slug == WORKSPACE_SLUG)
        .scalar_subquery()
    )
    statement = (
        update(EvaluationJob)
        .where(
            EvaluationJob.workspace_id == demo_workspace_id,
            EvaluationJob.status == EvaluationJobStatus.PENDING.value,
            EvaluationJob.payload["trigger"].astext == INVALID_TRIGGER,
        )
        .values(
            payload=func.jsonb_set(
                EvaluationJob.payload,
                array(["trigger"]),
                literal(EvaluationRunTrigger.BATCH.value, type_=JSONB),
                False,
            )
        )
        .execution_options(synchronize_session=False)
    )
    result = await session.execute(statement)
    return result.rowcount or 0


async def repair_demo_jobs() -> int:
    """Repair pending demo jobs in one transaction and dispose the engine."""
    engine = create_db_engine(get_settings())
    sessions = create_session_factory(engine)
    try:
        async with sessions() as session:
            async with session.begin():
                repaired = await repair_pending_demo_jobs(session)
        print(f"Repaired demo jobs: {repaired}")
        return repaired
    finally:
        await engine.dispose()


if __name__ == "__main__":
    asyncio.run(repair_demo_jobs())
