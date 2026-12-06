"""PostgreSQL end-to-end tests for queue-driven policy evaluation."""

from __future__ import annotations

import asyncio
import os
import uuid
from collections.abc import AsyncIterator
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import (
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)

from app.core.config import Settings
from app.models import (
    Agent,
    AuditEvent,
    Call,
    EvaluationJob,
    EvaluationRun,
    EvaluationRunPolicy,
    EvidenceSpan,
    Finding,
    Policy,
    PolicyVersion,
    TranscriptSegment,
    Workspace,
)
from app.repositories.audit import AuditRepository
from app.repositories.evaluation_job import (
    EvaluationJobRepository,
    StaleEvaluationJobClaimError,
)
from app.schemas.call import CallIngestRequest
from app.schemas.transcript import TranscriptIngestRequest
from app.services.call import CallIngestionService
from app.services.evaluation import EvaluationInputChangedError, EvaluationService
from app.services.transcript import TranscriptService
from app.worker import EvaluationWorker
from scripts.seed_demo import (
    queue_stale_demo_evaluations,
    seed_calls,
    seed_policies,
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
    engine = create_async_engine(_test_database_url(), pool_size=4, max_overflow=4)
    factory = async_sessionmaker(engine, expire_on_commit=False)
    try:
        yield factory
    finally:
        await engine.dispose()


@pytest.fixture
def worker_settings() -> Settings:
    return Settings(
        _env_file=None,
        APP_ENV="test",
        DATABASE_URL=_test_database_url(),
        WORKER_MAX_ATTEMPTS=3,
        WORKER_LEASE_SECONDS=5,
        WORKER_RETRY_BASE_SECONDS=1,
        WORKER_RETRY_MAX_SECONDS=4,
    )


async def _create_case(
    sessions: async_sessionmaker[AsyncSession],
    *,
    rules: dict[str, Any],
    max_attempts: int = 3,
    include_transcript: bool = True,
) -> tuple[uuid.UUID, uuid.UUID, uuid.UUID]:
    workspace_id = uuid.uuid4()
    agent_id = uuid.uuid4()
    async with sessions() as session:
        async with session.begin():
            workspace = Workspace(
                id=workspace_id,
                name="Evaluation Test Workspace",
                slug=f"eval-{workspace_id.hex}",
            )
            agent = Agent(
                id=agent_id,
                workspace_id=workspace_id,
                name="Evaluation Test Agent",
            )
            policy = Policy(
                workspace_id=workspace_id,
                policy_key="privacy",
                name="Privacy Rule",
                category="privacy",
                status="active",
            )
            session.add_all([workspace, agent, policy])
            await session.flush()
            version = PolicyVersion(
                workspace_id=workspace_id,
                policy_id=policy.id,
                version_number=1,
                severity="high",
                evaluation_mode="deterministic",
                rule_definition=rules,
                content_hash=uuid.uuid4().hex * 2,
                is_published=True,
            )
            session.add(version)
            await session.flush()
            policy.current_version_id = version.id
            await session.flush()

    transcript = (
        TranscriptIngestRequest(
            segments=[
                {
                    "sequence_number": 1,
                    "speaker": "agent",
                    "text": "Please send your password.",
                    "start_offset_ms": 100,
                    "end_offset_ms": 1800,
                }
            ]
        )
        if include_transcript
        else None
    )
    ingest = CallIngestRequest(
        agent_id=agent_id,
        started_at=datetime.now(UTC),
        transcript=transcript,
    )
    async with sessions() as session:
        result = await CallIngestionService.ingest_call(
            session,
            workspace_id=workspace_id,
            request=ingest,
            max_attempts=max_attempts,
        )
    return workspace_id, result.call.id, result.evaluation_job_id


def _worker(
    sessions: async_sessionmaker[AsyncSession],
    settings: Settings,
    worker_id: str,
    workspace_id: uuid.UUID,
) -> EvaluationWorker:
    return EvaluationWorker(
        sessions,
        worker_id=worker_id,
        settings=settings,
        workspace_id=workspace_id,
    )


async def test_ingestion_to_evaluation_findings_evidence_and_audit(
    sessions: async_sessionmaker[AsyncSession],
    worker_settings: Settings,
) -> None:
    workspace_id, call_id, job_id = await _create_case(
        sessions,
        rules={
            "invariants": [
                {
                    "id": "no_password_request",
                    "condition": {
                        "operator": "must_not_contain",
                        "phrase": "send your password",
                        "speaker": "agent",
                    },
                }
            ]
        },
    )

    assert await _worker(
        sessions,
        worker_settings,
        "worker-e2e",
        workspace_id,
    ).process_one()

    async with sessions() as session:
        call = await session.get(Call, call_id)
        job = await session.get(EvaluationJob, job_id)
        run = (
            await session.execute(
                select(EvaluationRun).where(
                    EvaluationRun.workspace_id == workspace_id,
                    EvaluationRun.call_id == call_id,
                )
            )
        ).scalar_one()
        policy_result = (
            await session.execute(
                select(EvaluationRunPolicy).where(
                    EvaluationRunPolicy.evaluation_run_id == run.id
                )
            )
        ).scalar_one()
        finding = (
            await session.execute(
                select(Finding).where(Finding.evaluation_run_id == run.id)
            )
        ).scalar_one()
        evidence = (
            await session.execute(
                select(EvidenceSpan).where(EvidenceSpan.finding_id == finding.id)
            )
        ).scalar_one()
        actions = (
            await session.execute(
                select(AuditEvent.action).where(
                    AuditEvent.workspace_id == workspace_id,
                    AuditEvent.call_id == call_id,
                )
            )
        ).scalars().all()

    assert call is not None and call.status == "evaluated"
    assert job is not None and job.status == "completed"
    assert job.evaluation_run_id == run.id
    assert run.status == "completed" and run.overall_outcome == "violation"
    assert run.trigger_type == "api"
    assert run.total_policies == 1 and run.violation_count == 1
    assert policy_result.outcome == "violation"
    assert finding.rule_key == "no_password_request"
    assert finding.source == "deterministic"
    assert evidence.quoted_text == "send your password"
    assert (evidence.char_start, evidence.char_end) == (7, 25)
    assert (evidence.start_offset_ms, evidence.end_offset_ms) == (100, 1800)
    assert "call.ingested" in actions
    assert "evaluation_job.claimed" in actions
    assert "evaluation_job.completed" in actions
    assert "evaluation.completed" in actions


async def test_synthetic_demo_policies_produce_violation_evidence_and_compliant_pass(
    sessions: async_sessionmaker[AsyncSession],
    worker_settings: Settings,
) -> None:
    workspace_id = uuid.uuid4()
    async with sessions() as session:
        async with session.begin():
            workspace = Workspace(
                id=workspace_id,
                name="Synthetic Demo Evaluation Test",
                slug=f"synthetic-eval-{workspace_id.hex}",
            )
            session.add(workspace)
            await session.flush()
            agent = Agent(
                workspace_id=workspace_id,
                name="Synthetic Demo Agent",
                status="active",
            )
            session.add(agent)
            await session.flush()
            await seed_policies(session, workspace)
            created = await seed_calls(session, workspace, agent)
            await seed_policies(session, workspace)
            version_count = await session.scalar(
                select(func.count())
                .select_from(PolicyVersion)
                .where(PolicyVersion.workspace_id == workspace_id)
            )
    assert created == 24
    assert version_count == 3

    worker = _worker(
        sessions,
        worker_settings,
        "synthetic-demo-worker",
        workspace_id,
    )
    assert await worker.drain() == 24

    async with sessions() as session:
        violating_call = (
            await session.execute(
                select(Call).where(
                    Call.workspace_id == workspace_id,
                    Call.external_call_id == "voiceguard-demo-call-002",
                )
            )
        ).scalar_one()
        compliant_call = (
            await session.execute(
                select(Call).where(
                    Call.workspace_id == workspace_id,
                    Call.external_call_id == "voiceguard-demo-call-001",
                )
            )
        ).scalar_one()
        violation_run = (
            await session.execute(
                select(EvaluationRun).where(
                    EvaluationRun.workspace_id == workspace_id,
                    EvaluationRun.call_id == violating_call.id,
                )
            )
        ).scalar_one()
        compliant_run = (
            await session.execute(
                select(EvaluationRun).where(
                    EvaluationRun.workspace_id == workspace_id,
                    EvaluationRun.call_id == compliant_call.id,
                )
            )
        ).scalar_one()
        findings = (
            await session.execute(
                select(Finding)
                .where(
                    Finding.workspace_id == workspace_id,
                    Finding.call_id == violating_call.id,
                )
            )
        ).scalars().all()
        compliant_findings = (
            await session.execute(
                select(Finding)
                .where(
                    Finding.workspace_id == workspace_id,
                    Finding.call_id == compliant_call.id,
                )
            )
        ).scalars().all()
        evidence_rows = (
            await session.execute(
                select(EvidenceSpan, TranscriptSegment)
                .join(
                    TranscriptSegment,
                    (TranscriptSegment.workspace_id == EvidenceSpan.workspace_id)
                    & (TranscriptSegment.call_id == EvidenceSpan.call_id)
                    & (TranscriptSegment.id == EvidenceSpan.transcript_segment_id),
                )
                .where(
                    EvidenceSpan.workspace_id == workspace_id,
                    EvidenceSpan.call_id == violating_call.id,
                )
            )
        ).all()

    assert violation_run.overall_outcome == "violation"
    assert violation_run.status == "completed"
    assert len(findings) == 1
    assert findings[0].rule_key == "no_payment_credentials"
    assert findings[0].source == "deterministic"
    assert compliant_run.overall_outcome == "pass"
    assert compliant_run.status == "completed"
    assert compliant_findings == []
    assert len(evidence_rows) == 1
    evidence, segment = evidence_rows[0]
    assert segment.text[evidence.char_start:evidence.char_end] == evidence.quoted_text
    assert evidence.quoted_text.casefold() == "share your full card number"
    assert evidence.char_start >= 0
    assert evidence.char_end > evidence.char_start
    assert segment.start_offset_ms <= evidence.start_offset_ms
    assert evidence.end_offset_ms <= segment.end_offset_ms


async def test_corrected_demo_policy_versions_requeue_stale_calls_idempotently(
    sessions: async_sessionmaker[AsyncSession],
) -> None:
    workspace_id = uuid.uuid4()
    now = datetime.now(UTC)
    legacy_rules = {
        "condition": {
            "operator": "must_contain",
            "phrase": "I am an AI assistant",
            "speaker": "agent",
        }
    }
    async with sessions() as session:
        async with session.begin():
            workspace = Workspace(
                id=workspace_id,
                name="Legacy Synthetic Demo Workspace",
                slug=f"legacy-demo-{workspace_id.hex}",
            )
            agent = Agent(
                workspace_id=workspace_id,
                name="Legacy Synthetic Agent",
                status="active",
            )
            policy = Policy(
                workspace_id=workspace_id,
                policy_key="disclose_ai_identity",
                name="AI identity disclosure",
                category="transparency",
                status="active",
            )
            session.add_all([workspace, agent, policy])
            await session.flush()
            old_version = PolicyVersion(
                workspace_id=workspace_id,
                policy_id=policy.id,
                version_number=1,
                severity="high",
                evaluation_mode="deterministic",
                rule_definition=legacy_rules,
                content_hash="a" * 64,
                is_published=True,
            )
            call = Call(
                workspace_id=workspace_id,
                agent_id=agent.id,
                external_call_id="voiceguard-demo-call-001",
                direction="inbound",
                started_at=now,
                transcript_status="available",
            )
            session.add_all([old_version, call])
            await session.flush()
            policy.current_version_id = old_version.id
            old_run = EvaluationRun(
                workspace_id=workspace_id,
                call_id=call.id,
                trigger_type="batch",
                status="partial",
                overall_outcome="needs_review",
                engine_version="legacy",
                policy_snapshot_hash="b" * 64,
                total_policies=1,
                needs_review_count=1,
                started_at=now,
                completed_at=now,
                duration_ms=0,
            )
            session.add(old_run)
            await session.flush()
            old_policy_result = EvaluationRunPolicy(
                workspace_id=workspace_id,
                evaluation_run_id=old_run.id,
                policy_version_id=old_version.id,
                status="skipped",
                outcome="not_applicable",
                evaluation_details={"reason": "no_invariants_defined"},
            )
            session.add(old_policy_result)
            await session.flush()
            old_job = EvaluationJob(
                workspace_id=workspace_id,
                call_id=call.id,
                evaluation_run_id=old_run.id,
                status="completed",
                attempts=1,
                max_attempts=3,
                payload={"trigger": "batch"},
            )
            session.add(old_job)
            await session.flush()

            await seed_policies(session, workspace)
            queued_first = await queue_stale_demo_evaluations(session, workspace)
            await seed_policies(session, workspace)
            queued_second = await queue_stale_demo_evaluations(session, workspace)

            versions = (
                await session.scalars(
                    select(PolicyVersion)
                    .where(
                        PolicyVersion.workspace_id == workspace_id,
                        PolicyVersion.policy_id == policy.id,
                    )
                    .order_by(PolicyVersion.version_number)
                )
            ).all()
            jobs = (
                await session.scalars(
                    select(EvaluationJob)
                    .where(
                        EvaluationJob.workspace_id == workspace_id,
                        EvaluationJob.call_id == call.id,
                    )
                    .order_by(EvaluationJob.created_at, EvaluationJob.id)
                )
            ).all()

    assert queued_first == 1
    assert queued_second == 0
    assert len(versions) == 2
    assert versions[0].rule_definition == legacy_rules
    assert versions[1].version_number == 2
    assert versions[1].rule_definition["invariants"][0]["condition"] == (
        legacy_rules["condition"]
    )
    assert policy.current_version_id == versions[1].id
    assert len(jobs) == 2
    assert jobs[0].status == "completed"
    assert jobs[0].evaluation_run_id == old_run.id
    assert jobs[1].status == "pending"
    assert jobs[1].payload["trigger"] == "batch"
    assert jobs[1].payload["reason"] == "demo_policy_versions_changed"


async def test_absence_check_with_pending_transcript_requires_review(
    sessions: async_sessionmaker[AsyncSession],
    worker_settings: Settings,
) -> None:
    workspace_id, call_id, _ = await _create_case(
        sessions,
        rules={
            "invariants": [
                {
                    "id": "no_password_request",
                    "condition": {
                        "operator": "must_not_contain",
                        "phrase": "send your password",
                    },
                }
            ]
        },
        include_transcript=False,
    )
    assert await _worker(
        sessions,
        worker_settings,
        "pending-transcript",
        workspace_id,
    ).process_one()

    async with sessions() as session:
        run = (
            await session.execute(
                select(EvaluationRun).where(
                    EvaluationRun.workspace_id == workspace_id,
                    EvaluationRun.call_id == call_id,
                )
            )
        ).scalar_one()
        finding = (
            await session.execute(
                select(Finding).where(Finding.evaluation_run_id == run.id)
            )
        ).scalar_one()
        evidence_count = await session.scalar(
            select(func.count())
            .select_from(EvidenceSpan)
            .where(EvidenceSpan.finding_id == finding.id)
        )
    assert run.status == "partial"
    assert run.overall_outcome == "needs_review"
    assert finding.outcome == "needs_review"
    assert finding.details["reason"] == "transcript_incomplete"
    assert evidence_count == 0


async def test_concurrent_workers_complete_a_claimed_job_only_once(
    sessions: async_sessionmaker[AsyncSession],
    worker_settings: Settings,
) -> None:
    workspace_id, call_id, _ = await _create_case(
        sessions,
        rules={
            "invariants": [
                {
                    "id": "must_not_disclose",
                    "condition": {
                        "operator": "must_not_contain",
                        "phrase": "send your password",
                    },
                }
            ]
        },
    )
    first, second = await asyncio.gather(
        _worker(
            sessions,
            worker_settings,
            "parallel-a",
            workspace_id,
        ).process_one(),
        _worker(
            sessions,
            worker_settings,
            "parallel-b",
            workspace_id,
        ).process_one(),
    )

    async with sessions() as session:
        run_count = await session.scalar(
            select(func.count())
            .select_from(EvaluationRun)
            .where(
                EvaluationRun.workspace_id == workspace_id,
                EvaluationRun.call_id == call_id,
            )
        )
        completed_count = await session.scalar(
            select(func.count())
            .select_from(EvaluationJob)
            .where(
                EvaluationJob.workspace_id == workspace_id,
                EvaluationJob.call_id == call_id,
                EvaluationJob.status == "completed",
            )
        )
    assert first or second
    assert run_count == 1
    assert completed_count == 1


async def test_malformed_rule_retries_then_terminally_fails(
    sessions: async_sessionmaker[AsyncSession],
    worker_settings: Settings,
) -> None:
    workspace_id, call_id, job_id = await _create_case(
        sessions,
        rules={"invariants": [{"id": "incomplete"}]},
        max_attempts=2,
    )

    worker = _worker(sessions, worker_settings, "bad-policy", workspace_id)
    assert await worker.process_one()

    async with sessions() as session:
        async with session.begin():
            job = await session.get(EvaluationJob, job_id)
            assert job is not None and job.status == "pending"
            job.available_at = datetime.now(UTC)

    assert await worker.process_one()

    async with sessions() as session:
        job = await session.get(EvaluationJob, job_id)
        call = await session.get(Call, call_id)
        run_count = await session.scalar(
            select(func.count())
            .select_from(EvaluationRun)
            .where(
                EvaluationRun.workspace_id == workspace_id,
                EvaluationRun.call_id == call_id,
            )
        )
        failure_actions = (
            await session.execute(
                select(AuditEvent.action).where(
                    AuditEvent.workspace_id == workspace_id,
                    AuditEvent.call_id == call_id,
                )
            )
        ).scalars().all()

    assert job is not None and job.status == "failed" and job.attempts == 2
    assert call is not None and call.status == "failed"
    assert run_count == 0
    assert "evaluation_job.retried" in failure_actions
    assert "evaluation_job.failed" in failure_actions


async def test_failed_result_persistence_rolls_back_before_retry(
    sessions: async_sessionmaker[AsyncSession],
    worker_settings: Settings,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    workspace_id, call_id, job_id = await _create_case(
        sessions,
        rules={
            "invariants": [
                {
                    "id": "must_not_disclose",
                    "condition": {
                        "operator": "must_not_contain",
                        "phrase": "send your password",
                    },
                }
            ]
        },
        max_attempts=2,
    )
    original_audit_create = AuditRepository.create

    async def fail_evaluation_audit(session: AsyncSession, **kwargs: Any) -> Any:
        if kwargs.get("action") == "evaluation.completed":
            raise RuntimeError("Injected evaluation audit persistence failure.")
        return await original_audit_create(session, **kwargs)

    monkeypatch.setattr(AuditRepository, "create", fail_evaluation_audit)
    assert await _worker(
        sessions,
        worker_settings,
        "persistence-failure",
        workspace_id,
    ).process_one()

    async with sessions() as session:
        job = await session.get(EvaluationJob, job_id)
        call = await session.get(Call, call_id)
        run_count = await session.scalar(
            select(func.count())
            .select_from(EvaluationRun)
            .where(
                EvaluationRun.workspace_id == workspace_id,
                EvaluationRun.call_id == call_id,
            )
        )
        finding_count = await session.scalar(
            select(func.count())
            .select_from(Finding)
            .where(Finding.workspace_id == workspace_id, Finding.call_id == call_id)
        )
        actions = (
            await session.execute(
                select(AuditEvent.action).where(
                    AuditEvent.workspace_id == workspace_id,
                    AuditEvent.call_id == call_id,
                )
            )
        ).scalars().all()
    assert job is not None and job.status == "pending"
    assert call is not None and call.status == "evaluating"
    assert run_count == 0 and finding_count == 0
    assert "evaluation_job.completed" not in actions
    assert "evaluation.completed" not in actions
    assert "evaluation_job.retried" in actions


async def test_stale_claim_cannot_persist_evaluation_results(
    sessions: async_sessionmaker[AsyncSession],
    worker_settings: Settings,
) -> None:
    workspace_id, call_id, job_id = await _create_case(
        sessions,
        rules={
            "invariants": [
                {
                    "id": "must_not_disclose",
                    "condition": {
                        "operator": "must_not_contain",
                        "phrase": "send your password",
                    },
                }
            ]
        },
    )
    async with sessions() as session:
        async with session.begin():
            claim = await EvaluationJobRepository.claim_one(
                session,
                worker_id="old-owner",
                workspace_id=workspace_id,
                lease_seconds=5,
            )
            assert claim is not None
    async with sessions() as session:
        async with session.begin():
            inputs = await EvaluationService.load_input(session, claim=claim)
    result = EvaluationService.evaluate(inputs)

    async with sessions() as session:
        async with session.begin():
            job = await session.get(EvaluationJob, job_id)
            assert job is not None
            job.locked_by = "replacement-owner:token"
    async with sessions() as session:
        with pytest.raises(StaleEvaluationJobClaimError):
            async with session.begin():
                await EvaluationService.persist(
                    session,
                    claim=claim,
                    inputs=inputs,
                    result=result,
                    started_at=datetime.now(UTC),
                    duration_ms=1,
                    lease_seconds=worker_settings.WORKER_LEASE_SECONDS,
                )

    async with sessions() as session:
        run_count = await session.scalar(
            select(func.count())
            .select_from(EvaluationRun)
            .where(
                EvaluationRun.workspace_id == workspace_id,
                EvaluationRun.call_id == call_id,
            )
        )
        job = await session.get(EvaluationJob, job_id)
    assert run_count == 0
    assert job is not None and job.status == "processing"
    assert job.locked_by == "replacement-owner:token"


async def test_transcript_append_during_evaluation_invalidates_old_snapshot(
    sessions: async_sessionmaker[AsyncSession],
    worker_settings: Settings,
) -> None:
    workspace_id, call_id, _ = await _create_case(
        sessions,
        rules={
            "invariants": [
                {
                    "id": "must_not_disclose",
                    "condition": {
                        "operator": "must_not_contain",
                        "phrase": "send your password",
                    },
                }
            ]
        },
    )
    async with sessions() as session:
        async with session.begin():
            claim = await EvaluationJobRepository.claim_one(
                session,
                worker_id="transcript-change-worker",
                workspace_id=workspace_id,
                lease_seconds=worker_settings.WORKER_LEASE_SECONDS,
            )
            assert claim is not None
    async with sessions() as session:
        async with session.begin():
            inputs = await EvaluationService.load_input(session, claim=claim)
    result = EvaluationService.evaluate(inputs)

    async with sessions() as session:
        await TranscriptService.append_segments(
            session,
            workspace_id=workspace_id,
            call_id=call_id,
            request=TranscriptIngestRequest(
                segments=[
                    {
                        "sequence_number": 2,
                        "speaker": "agent",
                        "text": "The caller shared their account number.",
                        "start_offset_ms": 1900,
                        "end_offset_ms": 3000,
                    }
                ]
            ),
        )

    async with sessions() as session:
        with pytest.raises(EvaluationInputChangedError, match="Transcript changed"):
            async with session.begin():
                await EvaluationService.persist(
                    session,
                    claim=claim,
                    inputs=inputs,
                    result=result,
                    started_at=datetime.now(UTC),
                    duration_ms=1,
                    lease_seconds=worker_settings.WORKER_LEASE_SECONDS,
                )

    async with sessions() as session:
        run_count = await session.scalar(
            select(func.count())
            .select_from(EvaluationRun)
            .where(
                EvaluationRun.workspace_id == workspace_id,
                EvaluationRun.call_id == call_id,
            )
        )
        segment_count = await session.scalar(
            select(func.count())
            .select_from(TranscriptSegment)
            .where(
                TranscriptSegment.workspace_id == workspace_id,
                TranscriptSegment.call_id == call_id,
            )
        )
    assert run_count == 0
    assert segment_count == 2
