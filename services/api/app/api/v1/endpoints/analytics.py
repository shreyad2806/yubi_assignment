"""Workspace-scoped dashboard, findings, evaluation, audit, and investigation APIs."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from typing import Any
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import and_, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.workspace import WorkspaceContext, get_workspace_context
from app.db.session import get_db_session
from app.models.audit import AuditEvent
from app.models.call import Call
from app.models.enums import FindingStatus, Severity
from app.models.evaluation import EvaluationRun, EvaluationRunPolicy
from app.models.finding import EvidenceSpan, Finding
from app.models.policy import PolicyVersion
from app.models.transcript import TranscriptSegment

router = APIRouter(tags=["Dashboard", "Findings", "Evaluations", "Audit", "Investigations"])


def _page(items: list[dict[str, Any]], total: int, limit: int, offset: int) -> dict[str, Any]:
    return {
        "items": items,
        "pagination": {
            "limit": limit,
            "offset": offset,
            "total": total,
            "has_more": offset + len(items) < total,
        },
    }


def _finding_dict(row: Finding) -> dict[str, Any]:
    return {
        "id": str(row.id), "call_id": str(row.call_id),
        "evaluation_run_id": str(row.evaluation_run_id),
        "policy_version_id": str(row.policy_version_id),
        "rule_key": row.rule_key, "severity": row.severity,
        "outcome": row.outcome, "confidence": row.confidence,
        "source": row.source, "status": row.status, "title": row.title,
        "rationale": row.rationale, "details": row.details,
        "created_at": row.created_at.isoformat(),
        "updated_at": row.updated_at.isoformat(),
    }


@router.get("/dashboard/summary")
async def dashboard_summary(
    days: int = Query(default=30, ge=1, le=365),
    ctx: WorkspaceContext = Depends(get_workspace_context),
    session: AsyncSession = Depends(get_db_session),
) -> dict[str, Any]:
    since = datetime.now(UTC) - timedelta(days=days)
    call_count = await session.scalar(select(func.count()).select_from(Call).where(
        Call.workspace_id == ctx.workspace_id, Call.started_at >= since
    ))
    finding_count = await session.scalar(select(func.count()).select_from(Finding).where(
        Finding.workspace_id == ctx.workspace_id, Finding.created_at >= since
    ))
    open_findings = await session.scalar(select(func.count()).select_from(Finding).where(
        Finding.workspace_id == ctx.workspace_id, Finding.status == FindingStatus.OPEN.value
    ))
    critical_findings = await session.scalar(select(func.count()).select_from(Finding).where(
        Finding.workspace_id == ctx.workspace_id, Finding.severity == Severity.CRITICAL.value,
        Finding.status == FindingStatus.OPEN.value
    ))
    completed_runs = await session.scalar(select(func.count()).select_from(EvaluationRun).where(
        EvaluationRun.workspace_id == ctx.workspace_id, EvaluationRun.status == "completed",
        EvaluationRun.created_at >= since
    ))
    violations = await session.scalar(select(func.count()).select_from(EvaluationRun).where(
        EvaluationRun.workspace_id == ctx.workspace_id, EvaluationRun.overall_outcome == "violation",
        EvaluationRun.created_at >= since
    ))
    return {
        "window_days": days, "calls": int(call_count or 0),
        "findings": int(finding_count or 0), "open_findings": int(open_findings or 0),
        "critical_open_findings": int(critical_findings or 0),
        "completed_evaluations": int(completed_runs or 0),
        "violation_evaluations": int(violations or 0),
        "violation_rate": round((violations or 0) / completed_runs, 4) if completed_runs else 0.0,
    }


@router.get("/dashboard/trends")
async def dashboard_trends(
    days: int = Query(default=30, ge=1, le=365),
    ctx: WorkspaceContext = Depends(get_workspace_context),
    session: AsyncSession = Depends(get_db_session),
) -> dict[str, Any]:
    since = datetime.now(UTC) - timedelta(days=days)
    day = func.date_trunc("day", EvaluationRun.created_at).label("day")
    rows = (await session.execute(
        select(day, func.count(EvaluationRun.id).label("evaluations"),
               func.count(EvaluationRun.id).filter(EvaluationRun.overall_outcome == "violation").label("violations"))
        .where(EvaluationRun.workspace_id == ctx.workspace_id, EvaluationRun.created_at >= since)
        .group_by(day).order_by(day)
    )).all()
    return {"items": [
        {"date": row.day.date().isoformat(), "evaluations": row.evaluations, "violations": row.violations}
        for row in rows
    ]}


@router.get("/findings")
async def list_findings(
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    severity: str | None = Query(default=None),
    finding_status: str | None = Query(default=None, alias="status"),
    call_id: UUID | None = Query(default=None),
    sort: str = Query(default="created_at", pattern="^(created_at|severity|status)$"),
    order: str = Query(default="desc", pattern="^(asc|desc)$"),
    ctx: WorkspaceContext = Depends(get_workspace_context),
    session: AsyncSession = Depends(get_db_session),
) -> dict[str, Any]:
    stmt = select(Finding).where(Finding.workspace_id == ctx.workspace_id)
    if severity:
        stmt = stmt.where(Finding.severity == severity)
    if finding_status:
        stmt = stmt.where(Finding.status == finding_status)
    if call_id:
        stmt = stmt.where(Finding.call_id == call_id)
    total = await session.scalar(select(func.count()).select_from(stmt.subquery()))
    sort_column = getattr(Finding, sort)
    stmt = stmt.order_by(sort_column.asc() if order == "asc" else sort_column.desc(), Finding.id)
    rows = (await session.execute(stmt.offset(offset).limit(limit))).scalars().all()
    return _page([_finding_dict(row) for row in rows], int(total or 0), limit, offset)


@router.get("/findings/{finding_id}")
async def get_finding(
    finding_id: UUID,
    ctx: WorkspaceContext = Depends(get_workspace_context),
    session: AsyncSession = Depends(get_db_session),
) -> dict[str, Any]:
    row = (await session.execute(select(Finding).where(
        Finding.workspace_id == ctx.workspace_id, Finding.id == finding_id
    ))).scalar_one_or_none()
    if row is None:
        raise HTTPException(status_code=404, detail="Finding not found.")
    evidence = (await session.execute(select(EvidenceSpan).where(
        EvidenceSpan.workspace_id == ctx.workspace_id, EvidenceSpan.call_id == row.call_id,
        EvidenceSpan.finding_id == row.id
    ).order_by(EvidenceSpan.created_at))).scalars().all()
    return {
        **_finding_dict(row),
        "evidence": [{
            "id": str(item.id), "transcript_segment_id": str(item.transcript_segment_id),
            "quoted_text": item.quoted_text, "char_start": item.char_start,
            "char_end": item.char_end, "start_offset_ms": item.start_offset_ms,
            "end_offset_ms": item.end_offset_ms, "evidence_type": item.evidence_type,
            "explanation": item.explanation,
        } for item in evidence],
    }


@router.get("/evaluations")
async def list_evaluations(
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    run_status: str | None = Query(default=None, alias="status"),
    outcome: str | None = Query(default=None),
    call_id: UUID | None = Query(default=None),
    ctx: WorkspaceContext = Depends(get_workspace_context),
    session: AsyncSession = Depends(get_db_session),
) -> dict[str, Any]:
    stmt = select(EvaluationRun).where(EvaluationRun.workspace_id == ctx.workspace_id)
    if run_status:
        stmt = stmt.where(EvaluationRun.status == run_status)
    if outcome:
        stmt = stmt.where(EvaluationRun.overall_outcome == outcome)
    if call_id:
        stmt = stmt.where(EvaluationRun.call_id == call_id)
    total = await session.scalar(select(func.count()).select_from(stmt.subquery()))
    rows = (await session.execute(
        select(EvaluationRun, Call.started_at)
        .join(
            Call,
            and_(
                Call.workspace_id == EvaluationRun.workspace_id,
                Call.id == EvaluationRun.call_id,
            ),
        )
        .where(*stmt.whereclause.clauses)
        .order_by(EvaluationRun.created_at.desc(), EvaluationRun.id)
        .offset(offset)
        .limit(limit)
    )).all()
    items = [{
        "id": str(r.id), "call_id": str(r.call_id), "status": r.status,
        "overall_outcome": r.overall_outcome, "trigger_type": r.trigger_type,
        "total_policies": r.total_policies, "passed_count": r.passed_count,
        "violation_count": r.violation_count, "needs_review_count": r.needs_review_count,
        "not_applicable_count": r.not_applicable_count, "error_count": r.error_count,
        "duration_ms": r.duration_ms, "created_at": r.created_at.isoformat(),
        "call_started_at": call_started_at.isoformat(),
        "completed_at": r.completed_at.isoformat() if r.completed_at else None,
    } for r, call_started_at in rows]
    return _page(items, int(total or 0), limit, offset)


@router.get("/evaluations/{run_id}")
async def get_evaluation(
    run_id: UUID,
    ctx: WorkspaceContext = Depends(get_workspace_context),
    session: AsyncSession = Depends(get_db_session),
) -> dict[str, Any]:
    run = (await session.execute(select(EvaluationRun).where(
        EvaluationRun.workspace_id == ctx.workspace_id, EvaluationRun.id == run_id
    ))).scalar_one_or_none()
    if run is None:
        raise HTTPException(status_code=404, detail="Evaluation run not found.")
    results = (await session.execute(select(EvaluationRunPolicy).where(
        EvaluationRunPolicy.workspace_id == ctx.workspace_id,
        EvaluationRunPolicy.evaluation_run_id == run.id
    ).order_by(EvaluationRunPolicy.created_at))).scalars().all()
    return {
        "id": str(run.id), "call_id": str(run.call_id), "status": run.status,
        "overall_outcome": run.overall_outcome, "policy_snapshot_hash": run.policy_snapshot_hash,
        "counts": {"total": run.total_policies, "passed": run.passed_count,
                   "violations": run.violation_count, "needs_review": run.needs_review_count,
                   "not_applicable": run.not_applicable_count, "errors": run.error_count},
        "duration_ms": run.duration_ms,
        "policy_results": [{
            "id": str(x.id), "policy_version_id": str(x.policy_version_id),
            "status": x.status, "outcome": x.outcome, "score": x.score,
            "evaluation_details": x.evaluation_details, "error_details": x.error_details,
        } for x in results],
    }


@router.get("/audit-events")
async def list_audit_events(
    limit: int = Query(default=50, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    action: str | None = Query(default=None, max_length=128),
    entity_type: str | None = Query(default=None, max_length=64),
    call_id: UUID | None = Query(default=None),
    ctx: WorkspaceContext = Depends(get_workspace_context),
    session: AsyncSession = Depends(get_db_session),
) -> dict[str, Any]:
    stmt = select(AuditEvent).where(AuditEvent.workspace_id == ctx.workspace_id)
    if action:
        stmt = stmt.where(AuditEvent.action == action)
    if entity_type:
        stmt = stmt.where(AuditEvent.entity_type == entity_type)
    if call_id:
        stmt = stmt.where(AuditEvent.call_id == call_id)
    total = await session.scalar(select(func.count()).select_from(stmt.subquery()))
    rows = (await session.execute(stmt.order_by(AuditEvent.created_at.desc(), AuditEvent.id)
                                  .offset(offset).limit(limit))).scalars().all()
    items = [{
        "id": str(r.id), "action": r.action, "entity_type": r.entity_type,
        "entity_id": str(r.entity_id) if r.entity_id else None,
        "call_id": str(r.call_id) if r.call_id else None,
        "agent_id": str(r.agent_id) if r.agent_id else None,
        "request_id": r.request_id, "details": r.details,
        "created_at": r.created_at.isoformat(),
    } for r in rows]
    return _page(items, int(total or 0), limit, offset)


@router.get("/investigations/calls/{call_id}")
async def get_call_investigation(
    call_id: UUID,
    ctx: WorkspaceContext = Depends(get_workspace_context),
    session: AsyncSession = Depends(get_db_session),
) -> dict[str, Any]:
    call = (await session.execute(select(Call).where(
        Call.workspace_id == ctx.workspace_id, Call.id == call_id
    ))).scalar_one_or_none()
    if call is None:
        raise HTTPException(status_code=404, detail="Call not found.")
    segments = (await session.execute(select(TranscriptSegment).where(
        TranscriptSegment.workspace_id == ctx.workspace_id, TranscriptSegment.call_id == call_id
    ).order_by(TranscriptSegment.sequence_number))).scalars().all()
    runs = (await session.execute(select(EvaluationRun).where(
        EvaluationRun.workspace_id == ctx.workspace_id, EvaluationRun.call_id == call_id
    ).order_by(EvaluationRun.created_at.desc()))).scalars().all()
    findings = (await session.execute(select(Finding).where(
        Finding.workspace_id == ctx.workspace_id, Finding.call_id == call_id
    ).order_by(Finding.created_at.desc()))).scalars().all()
    return {
        "call": {"id": str(call.id), "agent_id": str(call.agent_id), "direction": call.direction,
                 "status": call.status, "started_at": call.started_at.isoformat(),
                 "ended_at": call.ended_at.isoformat() if call.ended_at else None,
                 "duration_seconds": call.duration_seconds, "metadata": call.call_metadata},
        "transcript": [{"id": str(s.id), "sequence_number": s.sequence_number,
                        "speaker": s.speaker, "text": s.text,
                        "start_offset_ms": s.start_offset_ms, "end_offset_ms": s.end_offset_ms}
                       for s in segments],
        "evaluations": [{"id": str(r.id), "status": r.status,
                         "overall_outcome": r.overall_outcome, "created_at": r.created_at.isoformat()}
                        for r in runs],
        "findings": [_finding_dict(f) for f in findings],
    }
