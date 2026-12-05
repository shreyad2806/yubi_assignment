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

            calls = await count(Call, Call.workspace_id == workspace.id)
            historical_jobs_completed = await count(
                EvaluationJob, EvaluationJob.workspace_id == workspace.id,
                EvaluationJob.status == EvaluationJobStatus.COMPLETED.value,
            )
            historical_runs = await count(
                EvaluationRun, EvaluationRun.workspace_id == workspace.id
            )
            latest_jobs = (
                select(
                    EvaluationJob.id.label("id"),
                    EvaluationJob.call_id.label("call_id"),
                    EvaluationJob.status.label("status"),
                    EvaluationJob.evaluation_run_id.label("evaluation_run_id"),
                    func.row_number().over(
                        partition_by=EvaluationJob.call_id,
                        order_by=(
                            EvaluationJob.created_at.desc(),
                            EvaluationJob.id.desc(),
                        ),
                    ).label("position"),
                )
                .where(EvaluationJob.workspace_id == workspace.id)
                .cte("latest_demo_jobs")
            )
            latest_job_filter = latest_jobs.c.position == 1
            latest_jobs_count = int(await session.scalar(
                select(func.count()).select_from(latest_jobs).where(latest_job_filter)
            ) or 0)
            latest_jobs_completed = int(await session.scalar(
                select(func.count()).select_from(latest_jobs).where(
                    latest_job_filter,
                    latest_jobs.c.status == EvaluationJobStatus.COMPLETED.value,
                )
            ) or 0)
            latest_jobs_pending = int(await session.scalar(
                select(func.count()).select_from(latest_jobs).where(
                    latest_job_filter,
                    latest_jobs.c.status.in_(
                        [
                            EvaluationJobStatus.PENDING.value,
                            EvaluationJobStatus.PROCESSING.value,
                        ]
                    ),
                )
            ) or 0)
            latest_run_ids = select(latest_jobs.c.evaluation_run_id).where(
                latest_job_filter,
                latest_jobs.c.status == EvaluationJobStatus.COMPLETED.value,
                latest_jobs.c.evaluation_run_id.is_not(None),
            )
            latest_runs_count = int(await session.scalar(
                select(func.count()).select_from(EvaluationRun).where(
                    EvaluationRun.workspace_id == workspace.id,
                    EvaluationRun.id.in_(latest_run_ids),
                )
            ) or 0)
            latest_runs_completed = int(await session.scalar(
                select(func.count()).select_from(EvaluationRun).where(
                    EvaluationRun.workspace_id == workspace.id,
                    EvaluationRun.id.in_(latest_run_ids),
                    EvaluationRun.status == "completed",
                )
            ) or 0)
            violation_runs = int(await session.scalar(
                select(func.count()).select_from(EvaluationRun).where(
                    EvaluationRun.workspace_id == workspace.id,
                    EvaluationRun.id.in_(latest_run_ids),
                    EvaluationRun.overall_outcome == "violation",
                )
            ) or 0)
            jobs_pending = await count(
                EvaluationJob, EvaluationJob.workspace_id == workspace.id,
                EvaluationJob.status == EvaluationJobStatus.PENDING.value,
            )
            findings = await count(Finding, Finding.workspace_id == workspace.id)
            evidence = await count(EvidenceSpan, EvidenceSpan.workspace_id == workspace.id)
            audit = await count(AuditEvent, AuditEvent.workspace_id == workspace.id)

            violation_rate = (
                violation_runs / latest_runs_completed if latest_runs_completed else 0.0
            )

            print(f"Workspace: {workspace.slug}")
            print(f"Calls: {calls}")
            print(f"Completed jobs (latest per call): {latest_jobs_completed}")
            print(f"Pending jobs (latest per call): {latest_jobs_pending}")
            print(f"Evaluation runs (latest jobs): {latest_runs_count}")
            print(f"Historical completed jobs: {historical_jobs_completed}")
            print(f"Historical evaluation runs: {historical_runs}")
            print(f"Findings: {findings}")
            print(f"Evidence spans: {evidence}")
            print(f"Audit events: {audit}")
            print(f"Violation evaluations: {violation_runs}")
            print(f"Completed evaluations: {latest_runs_completed}")
            print(f"Violation rate: {violation_rate:.4f}")

            if calls < 24:
                raise SystemExit("Expected at least 24 synthetic demo calls.")
            if latest_jobs_pending or jobs_pending:
                raise SystemExit("Some demo evaluation jobs are still pending; drain the worker.")
            if latest_jobs_count != calls or latest_jobs_completed != calls:
                raise SystemExit(
                    "Latest completed job count does not match demo calls."
                )
            if latest_runs_count != latest_jobs_completed:
                raise SystemExit(
                    "Latest evaluation run count does not match completed jobs."
                )
            if latest_runs_completed != latest_jobs_completed:
                raise SystemExit(
                    "Latest evaluations are not all completed."
                )
            if findings == 0 or evidence == 0:
                raise SystemExit("Expected deterministic findings and evidence spans.")
            if audit < calls:
                raise SystemExit("Expected at least one ingestion audit event per call.")
            print("PASS: seeded demo aggregates are internally consistent.")
    finally:
        await engine.dispose()


if __name__ == "__main__":
    asyncio.run(verify_demo())
