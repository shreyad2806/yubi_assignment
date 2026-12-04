"""Integration tests for PostgreSQL constraints, tenant isolation, and relationships."""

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
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine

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
    User,
    Workspace,
    WorkspaceMembership,
)


def _get_test_database_url() -> str:
    url = os.getenv("TEST_DATABASE_URL", "").strip()
    if not url:
        pytest.fail("TEST_DATABASE_URL must be set for schema constraint tests.")
    return url


@pytest.fixture(scope="module", autouse=True)
def _apply_migrations_once() -> None:
    """Ensure the test database schema is at Alembic head before constraint tests."""
    api_dir = Path(__file__).resolve().parents[2]
    cfg = Config(str(api_dir / "alembic.ini"))
    cfg.set_main_option("script_location", str(api_dir / "migrations"))
    cfg.set_main_option("sqlalchemy.url", _get_test_database_url())
    command.upgrade(cfg, "head")


@pytest.fixture
async def db_session() -> AsyncIterator[AsyncSession]:
    """Provide an isolated transactional AsyncSession rolled back after each test."""
    engine = create_async_engine(_get_test_database_url())
    try:
        async with engine.connect() as conn:
            outer_tx = await conn.begin()
            session = AsyncSession(
                bind=conn,
                join_transaction_mode="create_savepoint",
                expire_on_commit=False,
            )
            try:
                yield session
            finally:
                await session.close()
                await outer_tx.rollback()
    finally:
        await engine.dispose()


async def _seed_workspace_graph(
    session: AsyncSession, *, suffix: str
) -> dict[str, object]:
    """Create a valid minimal entity graph for one workspace."""
    now = datetime.now(UTC)
    ws = Workspace(name=f"Workspace {suffix}", slug=f"ws-{suffix}-{uuid.uuid4().hex[:6]}")
    user = User(
        email=f"user-{suffix}-{uuid.uuid4().hex[:6]}@example.com",
        full_name=f"User {suffix}",
    )
    session.add_all([ws, user])
    await session.flush()

    membership = WorkspaceMembership(
        workspace_id=ws.id,
        user_id=user.id,
        role="admin",
        status="active",
        joined_at=now,
    )
    agent = Agent(
        workspace_id=ws.id,
        external_agent_id=f"ext-agent-{suffix}",
        name=f"Agent {suffix}",
    )
    policy = Policy(
        workspace_id=ws.id,
        policy_key=f"policy-{suffix}",
        name=f"Policy {suffix}",
        category="PII Protection",
        status="active",
        created_by_user_id=user.id,
    )
    session.add_all([membership, agent, policy])
    await session.flush()

    pv = PolicyVersion(
        workspace_id=ws.id,
        policy_id=policy.id,
        version_number=1,
        severity="high",
        evaluation_mode="deterministic",
        rule_definition={"rule": "no_ssn"},
        content_hash="a" * 64,
        created_by_user_id=user.id,
    )
    session.add(pv)
    await session.flush()

    policy.current_version_id = pv.id
    call = Call(
        workspace_id=ws.id,
        agent_id=agent.id,
        external_call_id=f"ext-call-{suffix}",
        idempotency_key=f"idem-{suffix}",
        direction="inbound",
        status="ingested",
        transcript_status="available",
        started_at=now,
        ended_at=now + timedelta(seconds=30),
        duration_seconds=30,
    )
    session.add(call)
    await session.flush()

    seg = TranscriptSegment(
        workspace_id=ws.id,
        call_id=call.id,
        sequence_number=0,
        speaker="agent",
        text="Hello, how can I help you today?",
        start_offset_ms=0,
        end_offset_ms=2500,
        confidence=0.95,
    )
    run = EvaluationRun(
        workspace_id=ws.id,
        call_id=call.id,
        status="completed",
        overall_outcome="violation",
        engine_version="0.1.0",
        policy_snapshot_hash="b" * 64,
        total_policies=1,
        violation_count=1,
        started_at=now,
        completed_at=now + timedelta(seconds=1),
        duration_ms=1000,
    )
    session.add_all([seg, run])
    await session.flush()

    erp = EvaluationRunPolicy(
        workspace_id=ws.id,
        evaluation_run_id=run.id,
        policy_version_id=pv.id,
        status="completed",
        outcome="violation",
        score=0.9,
        started_at=now,
        completed_at=now + timedelta(milliseconds=500),
    )
    session.add(erp)
    await session.flush()

    finding = Finding(
        workspace_id=ws.id,
        call_id=call.id,
        evaluation_run_id=run.id,
        evaluation_run_policy_id=erp.id,
        policy_version_id=pv.id,
        rule_key="no_ssn",
        severity="high",
        outcome="violation",
        confidence=0.9,
        source="deterministic",
        status="open",
        title="Sensitive data disclosed",
        rationale="Detected forbidden phrase in agent turn.",
    )
    session.add(finding)
    await session.flush()

    return {
        "workspace": ws,
        "user": user,
        "membership": membership,
        "agent": agent,
        "policy": policy,
        "policy_version": pv,
        "call": call,
        "segment": seg,
        "run": run,
        "erp": erp,
        "finding": finding,
    }


async def test_full_domain_graph_jsonb_inet_and_evidence_persist(
    db_session: AsyncSession,
) -> None:
    """All 14 tables should persist valid records including JSONB, INET, and circular policy FK."""
    g = await _seed_workspace_graph(db_session, suffix="valid")
    ws: Workspace = g["workspace"]  # type: ignore[assignment]
    user: User = g["user"]  # type: ignore[assignment]
    agent: Agent = g["agent"]  # type: ignore[assignment]
    call: Call = g["call"]  # type: ignore[assignment]
    seg: TranscriptSegment = g["segment"]  # type: ignore[assignment]
    run: EvaluationRun = g["run"]  # type: ignore[assignment]
    finding: Finding = g["finding"]  # type: ignore[assignment]

    span = EvidenceSpan(
        workspace_id=ws.id,
        call_id=call.id,
        finding_id=finding.id,
        transcript_segment_id=seg.id,
        char_start=0,
        char_end=5,
        start_offset_ms=0,
        end_offset_ms=500,
        quoted_text="Hello",
        evidence_type="supporting",
        explanation="Matched segment prefix.",
        span_metadata={"detector": "regex"},
    )
    job = EvaluationJob(
        workspace_id=ws.id,
        call_id=call.id,
        evaluation_run_id=run.id,
        status="pending",
        priority=10,
        attempts=0,
        max_attempts=3,
    )
    audit = AuditEvent(
        workspace_id=ws.id,
        actor_user_id=user.id,
        action="evaluation.run.completed",
        entity_type="evaluation_run",
        entity_id=run.id,
        call_id=call.id,
        agent_id=agent.id,
        request_id="req-123",
        ip_address="203.0.113.42",
        details={"outcome": "violation"},
    )
    db_session.add_all([span, job, audit])
    await db_session.flush()

    loaded_audit = (
        await db_session.execute(select(AuditEvent).where(AuditEvent.id == audit.id))
    ).scalar_one()
    assert str(loaded_audit.ip_address) == "203.0.113.42"
    assert loaded_audit.details == {"outcome": "violation"}
    assert isinstance(loaded_audit.id, uuid.UUID)
    assert loaded_audit.created_at.tzinfo is not None


async def test_uniqueness_constraints_and_partial_indexes(
    db_session: AsyncSession,
) -> None:
    """Verify unique constraints and nullable partial unique indexes."""
    g1 = await _seed_workspace_graph(db_session, suffix="u1")
    ws1: Workspace = g1["workspace"]  # type: ignore[assignment]
    user1: User = g1["user"]  # type: ignore[assignment]
    agent1: Agent = g1["agent"]  # type: ignore[assignment]
    call1: Call = g1["call"]  # type: ignore[assignment]
    policy1: Policy = g1["policy"]  # type: ignore[assignment]
    pv1: PolicyVersion = g1["policy_version"]  # type: ignore[assignment]
    run1: EvaluationRun = g1["run"]  # type: ignore[assignment]

    # Duplicate workspace slug rejected.
    async with db_session.begin_nested():
        db_session.add(Workspace(name="Dup", slug=ws1.slug))
        with pytest.raises(IntegrityError):
            await db_session.flush()

    # Duplicate workspace membership rejected.
    async with db_session.begin_nested():
        db_session.add(
            WorkspaceMembership(workspace_id=ws1.id, user_id=user1.id, role="viewer")
        )
        with pytest.raises(IntegrityError):
            await db_session.flush()

    # Duplicate workspace external_agent_id rejected, but NULLs allowed repeatedly.
    async with db_session.begin_nested():
        db_session.add(
            Agent(
                workspace_id=ws1.id,
                external_agent_id=agent1.external_agent_id,
                name="Dup Agent",
            )
        )
        with pytest.raises(IntegrityError):
            await db_session.flush()

    db_session.add_all(
        [
            Agent(workspace_id=ws1.id, external_agent_id=None, name="Null Ext 1"),
            Agent(workspace_id=ws1.id, external_agent_id=None, name="Null Ext 2"),
        ]
    )
    await db_session.flush()

    # Duplicate call external_call_id and idempotency_key rejected within same workspace.
    now = datetime.now(UTC)
    async with db_session.begin_nested():
        db_session.add(
            Call(
                workspace_id=ws1.id,
                agent_id=agent1.id,
                external_call_id=call1.external_call_id,
                started_at=now,
            )
        )
        with pytest.raises(IntegrityError):
            await db_session.flush()

    async with db_session.begin_nested():
        db_session.add(
            Call(
                workspace_id=ws1.id,
                agent_id=agent1.id,
                idempotency_key=call1.idempotency_key,
                started_at=now,
            )
        )
        with pytest.raises(IntegrityError):
            await db_session.flush()

    # Multiple NULL external_call_id and idempotency_key allowed.
    db_session.add_all(
        [
            Call(workspace_id=ws1.id, agent_id=agent1.id, started_at=now),
            Call(workspace_id=ws1.id, agent_id=agent1.id, started_at=now),
        ]
    )
    await db_session.flush()

    # Duplicate transcript (call_id, sequence_number) rejected.
    async with db_session.begin_nested():
        db_session.add(
            TranscriptSegment(
                workspace_id=ws1.id,
                call_id=call1.id,
                sequence_number=0,
                speaker="customer",
                text="Dup seq",
            )
        )
        with pytest.raises(IntegrityError):
            await db_session.flush()

    # Duplicate policy (policy_id, version_number) rejected.
    async with db_session.begin_nested():
        db_session.add(
            PolicyVersion(
                workspace_id=ws1.id,
                policy_id=policy1.id,
                version_number=1,
                severity="high",
                evaluation_mode="deterministic",
                content_hash="c" * 64,
            )
        )
        with pytest.raises(IntegrityError):
            await db_session.flush()

    # Duplicate (evaluation_run_id, policy_version_id) rejected.
    async with db_session.begin_nested():
        db_session.add(
            EvaluationRunPolicy(
                workspace_id=ws1.id,
                evaluation_run_id=run1.id,
                policy_version_id=pv1.id,
                status="completed",
                outcome="pass",
            )
        )
        with pytest.raises(IntegrityError):
            await db_session.flush()


async def test_check_constraints_reject_invalid_values(
    db_session: AsyncSession,
) -> None:
    """Check constraints must enforce ranges, timestamps, outcomes, and attempt limits."""
    g = await _seed_workspace_graph(db_session, suffix="chk")
    ws: Workspace = g["workspace"]  # type: ignore[assignment]
    agent: Agent = g["agent"]  # type: ignore[assignment]
    call: Call = g["call"]  # type: ignore[assignment]
    now = datetime.now(UTC)

    # Invalid Call duration_seconds (< 0) and ended_at < started_at.
    async with db_session.begin_nested():
        db_session.add(
            Call(
                workspace_id=ws.id,
                agent_id=agent.id,
                started_at=now,
                duration_seconds=-1,
            )
        )
        with pytest.raises(IntegrityError):
            await db_session.flush()

    async with db_session.begin_nested():
        db_session.add(
            Call(
                workspace_id=ws.id,
                agent_id=agent.id,
                started_at=now,
                ended_at=now - timedelta(seconds=5),
            )
        )
        with pytest.raises(IntegrityError):
            await db_session.flush()

    # Invalid TranscriptSegment confidence (> 1.0) and negative offset.
    async with db_session.begin_nested():
        db_session.add(
            TranscriptSegment(
                workspace_id=ws.id,
                call_id=call.id,
                sequence_number=1,
                speaker="agent",
                text="Bad confidence",
                confidence=1.2,
            )
        )
        with pytest.raises(IntegrityError):
            await db_session.flush()

    async with db_session.begin_nested():
        db_session.add(
            TranscriptSegment(
                workspace_id=ws.id,
                call_id=call.id,
                sequence_number=2,
                speaker="agent",
                text="Bad offset",
                start_offset_ms=-10,
            )
        )
        with pytest.raises(IntegrityError):
            await db_session.flush()

    # evaluation_runs.overall_outcome must reject 'not_applicable'.
    async with db_session.begin_nested():
        db_session.add(
            EvaluationRun(
                workspace_id=ws.id,
                call_id=call.id,
                status="completed",
                overall_outcome="not_applicable",
                engine_version="0.1.0",
                policy_snapshot_hash="d" * 64,
            )
        )
        with pytest.raises(IntegrityError):
            await db_session.flush()

    # evaluation_jobs attempts must not exceed max_attempts.
    async with db_session.begin_nested():
        db_session.add(
            EvaluationJob(
                workspace_id=ws.id,
                call_id=call.id,
                attempts=4,
                max_attempts=3,
            )
        )
        with pytest.raises(IntegrityError):
            await db_session.flush()


async def test_cross_tenant_and_referential_integrity_constraints(
    db_session: AsyncSession,
) -> None:
    """Composite FKs must block cross-workspace and mismatched parent references."""
    g1 = await _seed_workspace_graph(db_session, suffix="t1")
    g2 = await _seed_workspace_graph(db_session, suffix="t2")

    ws1: Workspace = g1["workspace"]  # type: ignore[assignment]
    agent1: Agent = g1["agent"]  # type: ignore[assignment]
    call1: Call = g1["call"]  # type: ignore[assignment]
    policy1: Policy = g1["policy"]  # type: ignore[assignment]
    pv1: PolicyVersion = g1["policy_version"]  # type: ignore[assignment]
    run1: EvaluationRun = g1["run"]  # type: ignore[assignment]
    erp1: EvaluationRunPolicy = g1["erp"]  # type: ignore[assignment]
    finding1: Finding = g1["finding"]  # type: ignore[assignment]

    ws2: Workspace = g2["workspace"]  # type: ignore[assignment]
    agent2: Agent = g2["agent"]  # type: ignore[assignment]
    call2: Call = g2["call"]  # type: ignore[assignment]
    policy2: Policy = g2["policy"]  # type: ignore[assignment]
    pv2: PolicyVersion = g2["policy_version"]  # type: ignore[assignment]
    seg2: TranscriptSegment = g2["segment"]  # type: ignore[assignment]
    run2: EvaluationRun = g2["run"]  # type: ignore[assignment]
    erp2: EvaluationRunPolicy = g2["erp"]  # type: ignore[assignment]

    now = datetime.now(UTC)

    # 1. Call in ws1 cannot reference agent in ws2.
    async with db_session.begin_nested():
        db_session.add(
            Call(workspace_id=ws1.id, agent_id=agent2.id, started_at=now)
        )
        with pytest.raises(IntegrityError):
            await db_session.flush()

    # 2. Transcript segment in ws1 cannot reference call in ws2.
    async with db_session.begin_nested():
        db_session.add(
            TranscriptSegment(
                workspace_id=ws1.id,
                call_id=call2.id,
                sequence_number=99,
                speaker="agent",
                text="Cross-tenant segment",
            )
        )
        with pytest.raises(IntegrityError):
            await db_session.flush()

    # 3. Policy version in ws1 cannot reference policy in ws2.
    async with db_session.begin_nested():
        db_session.add(
            PolicyVersion(
                workspace_id=ws1.id,
                policy_id=policy2.id,
                version_number=99,
                severity="low",
                evaluation_mode="deterministic",
                content_hash="e" * 64,
            )
        )
        with pytest.raises(IntegrityError):
            await db_session.flush()

    # 4. Policy current_version_id cannot point to another policy's version (even in same workspace).
    other_policy_ws1 = Policy(
        workspace_id=ws1.id,
        policy_key="other-policy",
        name="Other Policy",
        category="Conduct",
    )
    db_session.add(other_policy_ws1)
    await db_session.flush()
    async with db_session.begin_nested():
        other_policy_ws1.current_version_id = pv1.id
        with pytest.raises(IntegrityError):
            await db_session.flush()
    other_policy_ws1.current_version_id = None

    # 5. EvaluationRun in ws1 cannot reference call in ws2.
    async with db_session.begin_nested():
        db_session.add(
            EvaluationRun(
                workspace_id=ws1.id,
                call_id=call2.id,
                engine_version="0.1.0",
                policy_snapshot_hash="f" * 64,
            )
        )
        with pytest.raises(IntegrityError):
            await db_session.flush()

    # 6. EvaluationRunPolicy in ws1 cannot reference policy_version in ws2.
    async with db_session.begin_nested():
        db_session.add(
            EvaluationRunPolicy(
                workspace_id=ws1.id,
                evaluation_run_id=run1.id,
                policy_version_id=pv2.id,
                status="pending",
            )
        )
        with pytest.raises(IntegrityError):
            await db_session.flush()

    # 7. Finding cannot reference an unrelated EvaluationRunPolicy from run2.
    async with db_session.begin_nested():
        db_session.add(
            Finding(
                workspace_id=ws1.id,
                call_id=call1.id,
                evaluation_run_id=run1.id,
                evaluation_run_policy_id=erp2.id,
                policy_version_id=pv1.id,
                rule_key="no_ssn",
                severity="high",
                outcome="violation",
                source="deterministic",
                title="Mismatched erp",
                rationale="Should fail FK.",
            )
        )
        with pytest.raises(IntegrityError):
            await db_session.flush()

    # 8. EvidenceSpan for finding1 (call1) cannot reference segment from call2 (or another call in ws1).
    second_call_ws1 = Call(
        workspace_id=ws1.id, agent_id=agent1.id, started_at=now
    )
    db_session.add(second_call_ws1)
    await db_session.flush()
    seg_other_call_ws1 = TranscriptSegment(
        workspace_id=ws1.id,
        call_id=second_call_ws1.id,
        sequence_number=0,
        speaker="agent",
        text="Different call in same workspace",
    )
    db_session.add(seg_other_call_ws1)
    await db_session.flush()

    for bad_seg in (seg2, seg_other_call_ws1):
        async with db_session.begin_nested():
            db_session.add(
                EvidenceSpan(
                    workspace_id=ws1.id,
                    call_id=call1.id,
                    finding_id=finding1.id,
                    transcript_segment_id=bad_seg.id,
                    quoted_text="Invalid cross-call span",
                )
            )
            with pytest.raises(IntegrityError):
                await db_session.flush()

    # 9. EvaluationJob in ws1 cannot reference call in ws2 or run from another call.
    async with db_session.begin_nested():
        db_session.add(EvaluationJob(workspace_id=ws1.id, call_id=call2.id))
        with pytest.raises(IntegrityError):
            await db_session.flush()

    async with db_session.begin_nested():
        db_session.add(
            EvaluationJob(
                workspace_id=ws1.id,
                call_id=second_call_ws1.id,
                evaluation_run_id=run1.id,
            )
        )
        with pytest.raises(IntegrityError):
            await db_session.flush()

    # 10. Restrictive deletion prevents deleting referenced historical records.
    async with db_session.begin_nested():
        await db_session.delete(call1)
        with pytest.raises(IntegrityError):
            await db_session.flush()


async def test_required_fields_reject_nulls(db_session: AsyncSession) -> None:
    """Non-nullable required columns must raise IntegrityError when omitted."""
    async with db_session.begin_nested():
        db_session.add(Workspace(name=None, slug="missing-name"))  # type: ignore[arg-type]
        with pytest.raises(IntegrityError):
            await db_session.flush()

    async with db_session.begin_nested():
        db_session.add(User(email=None, full_name="No Email"))  # type: ignore[arg-type]
        with pytest.raises(IntegrityError):
            await db_session.flush()

