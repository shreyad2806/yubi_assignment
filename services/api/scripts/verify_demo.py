"""Verify seeded demo data and evaluation outcomes against database aggregates.

Run after seeding and draining the worker:
    uv run python -m scripts.verify_demo
"""
from __future__ import annotations

import asyncio

from sqlalchemy import func, select

from app.core.config import get_settings
from app.db.session import create_db_engine, create_session_factory
from app.models.audit import AuditEvent
from app.models.call import Call
from app.models.enums import EvaluationJobStatus
from app.models.evaluation import EvaluationRun
from app.models.finding import EvidenceSpan, Finding
from app.models.job import EvaluationJob
from app.models.workspace import Workspace

WORKSPACE_SLUG = "voiceguard-demo"


async def verify_demo() -> None:
    engine = create_db_engine(get_settings())
    factory = create_session_factory(engine)
    try:
        async with factory() as session:
            workspace = await session.scalar(select(Workspace).where(Workspace.slug == WORKSPACE_SLUG))
            if workspace is None:
                raise SystemExit("Demo workspace is missing. Run scripts.seed_demo first.")

            async def count(model, *criteria):
                return int(await session.scalar(
                    select(func.count()).select_from(model).where(*criteria)
                ) or 0)

            scope = model_scope = []
            calls = await count(Call, Call.workspace_id == workspace.id)
            jobs_completed = await count(
                EvaluationJob, EvaluationJob.workspace_id == workspace.id,
                EvaluationJob.status == EvaluationJobStatus.COMPLETED.value,
            )
            jobs_pending = await count(
                EvaluationJob, EvaluationJob.workspace_id == workspace.id,
                EvaluationJob.status == EvaluationJobStatus.PENDING.value,
            )
            runs = await count(EvaluationRun, EvaluationRun.workspace_id == workspace.id)
            findings = await count(Finding, Finding.workspace_id == workspace.id)
            evidence = await count(EvidenceSpan, EvidenceSpan.workspace_id == workspace.id)
            audit = await count(AuditEvent, AuditEvent.workspace_id == workspace.id)

            # Independent aggregate used by the dashboard summary contract.
            violation_runs = int(await session.scalar(
                select(func.count()).select_from(EvaluationRun).where(
                    EvaluationRun.workspace_id == workspace.id,
                    EvaluationRun.overall_outcome == "violation",
                )
            ) or 0)
            completed_runs = int(await session.scalar(
                select(func.count()).select_from(EvaluationRun).where(
                    EvaluationRun.workspace_id == workspace.id,
                    EvaluationRun.status == "completed",
                )
            ) or 0)
            violation_rate = violation_runs / completed_runs if completed_runs else 0.0

            print(f"Workspace: {workspace.slug}")
            print(f"Calls: {calls}")
            print(f"Completed jobs: {jobs_completed}")
            print(f"Pending jobs: {jobs_pending}")
            print(f"Evaluation runs: {runs}")
            print(f"Findings: {findings}")
            print(f"Evidence spans: {evidence}")
            print(f"Audit events: {audit}")
            print(f"Violation evaluations: {violation_runs}")
            print(f"Completed evaluations: {completed_runs}")
            print(f"Violation rate: {violation_rate:.4f}")

            if calls < 24:
                raise SystemExit("Expected at least 24 synthetic demo calls.")
            if jobs_pending:
                raise SystemExit("Some demo evaluation jobs are still pending; drain the worker.")
            if jobs_completed != calls:
                raise SystemExit("Completed job count does not match seeded calls.")
            if runs != jobs_completed:
                raise SystemExit("Evaluation run count does not match completed jobs.")
            if findings == 0 or evidence == 0:
                raise SystemExit("Expected deterministic findings and evidence spans.")
            if audit < calls:
                raise SystemExit("Expected at least one ingestion audit event per call.")
            print("PASS: seeded demo aggregates are internally consistent.")
    finally:
        await engine.dispose()


if __name__ == "__main__":
    asyncio.run(verify_demo())
