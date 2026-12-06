"""Synthetic CSV import endpoints for the evaluator quickstart."""

from __future__ import annotations

import csv
import io
from datetime import datetime
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from pydantic import ValidationError
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.workspace import WorkspaceContext, extract_request_metadata, get_workspace_context
from app.db.session import get_db_session
from app.models.call import Call
from app.models.evaluation import EvaluationRun
from app.models.job import EvaluationJob
from app.repositories.agent import AgentRepository
from app.schemas.call import CallIngestRequest
from app.schemas.transcript import TranscriptIngestRequest, TranscriptSegmentCreate
from app.models.enums import CallDirection, SpeakerRole
from app.services.call import CallIngestionService

router = APIRouter(prefix="/demo-imports", tags=["Evaluator Quickstart"])
MAX_CSV_BYTES = 5 * 1024 * 1024
MAX_ROWS = 100
REQUIRED_COLUMNS = {
    "external_call_id", "started_at", "direction", "duration_seconds",
    "speaker", "text", "start_offset_ms", "end_offset_ms",
}


def parse_demo_csv(content: str) -> list[dict[str, str]]:
    """Parse and structurally validate a one-row-per-call synthetic CSV."""
    reader = csv.DictReader(io.StringIO(content))
    if reader.fieldnames is None:
        raise ValueError("CSV is empty or has no header row.")
    missing = REQUIRED_COLUMNS - set(reader.fieldnames)
    if missing:
        raise ValueError(f"Missing required CSV columns: {', '.join(sorted(missing))}.")
    rows: list[dict[str, str]] = []
    seen: set[str] = set()
    for line, raw in enumerate(reader, start=2):
        if not raw or not any((value or "").strip() for value in raw.values()):
            continue
        row = {key: (value or "").strip() for key, value in raw.items() if key is not None}
        external_id = row.get("external_call_id", "")
        if not external_id:
            raise ValueError(f"Row {line}: external_call_id is required.")
        if external_id in seen:
            raise ValueError(f"Row {line}: duplicate external_call_id '{external_id}' in CSV.")
        seen.add(external_id)
        if len(rows) >= MAX_ROWS:
            raise ValueError(f"CSV exceeds the {MAX_ROWS}-call import limit.")
        rows.append(row)
    if not rows:
        raise ValueError("CSV contains no call records.")
    return rows


@router.post("")
async def import_demo_csv(
    request: Request,
    agent_id: UUID = Query(..., description="Agent in the active workspace that owns imported calls."),
    ctx: WorkspaceContext = Depends(get_workspace_context),
    session: AsyncSession = Depends(get_db_session),
) -> dict:
    """Validate the complete CSV before queuing any calls for evaluation."""
    body = await request.body()
    if len(body) > MAX_CSV_BYTES:
        raise HTTPException(status_code=413, detail="CSV exceeds the 5 MiB upload limit.")
    try:
        content = body.decode("utf-8-sig")
        rows = parse_demo_csv(content)
    except (UnicodeDecodeError, ValueError) as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc

    agent = await AgentRepository.get_by_id(session, workspace_id=ctx.workspace_id, agent_id=agent_id)
    if agent is None:
        raise HTTPException(status_code=404, detail="Agent not found in the active workspace.")

    prepared: list[CallIngestRequest] = []
    for line, row in enumerate(rows, start=2):
        try:
            speaker = SpeakerRole(row["speaker"].lower())
            direction = CallDirection(row["direction"].lower())
            started_at = datetime.fromisoformat(row["started_at"].replace("Z", "+00:00"))
            duration = int(row["duration_seconds"]) if row["duration_seconds"] else None
            start_ms = int(row["start_offset_ms"])
            end_ms = int(row["end_offset_ms"])
            payload = CallIngestRequest(
                agent_id=agent_id,
                external_call_id=row["external_call_id"],
                started_at=started_at,
                duration_seconds=duration,
                direction=direction,
                channel="voice",
                metadata={"source": "evaluator_quickstart", "synthetic": True},
                transcript=TranscriptIngestRequest(segments=[
                    TranscriptSegmentCreate(
                        sequence_number=1, speaker=speaker, text=row["text"],
                        start_offset_ms=start_ms, end_offset_ms=end_ms,
                    )
                ]),
            )
            if duration is not None and end_ms > duration * 1000:
                raise ValueError("transcript end_offset_ms exceeds duration_seconds.")
            prepared.append(payload)
        except (ValueError, ValidationError, KeyError) as exc:
            raise HTTPException(status_code=422, detail=f"Row {line}: {exc}") from exc

    request_id, ip_address = extract_request_metadata(request)
    accepted: list[dict] = []
    for payload in prepared:
        result = await CallIngestionService.ingest_call(
            session, workspace_id=ctx.workspace_id, request=payload,
            idempotency_key=f"quickstart:{payload.external_call_id}",
            request_id=request_id, ip_address=ip_address,
            max_attempts=request.app.state.settings.WORKER_MAX_ATTEMPTS,
        )
        accepted.append({"call_id": str(result.call.id), "external_call_id": payload.external_call_id,
                         "replayed": result.is_replay, "status": result.call.status})
    created_count = sum(1 for item in accepted if not item["replayed"])
    replayed_count = len(accepted) - created_count
    return {
        "accepted": len(accepted),
        "created_count": created_count,
        "replayed_count": replayed_count,
        "calls": accepted,
        "message": "Calls queued; evaluations run asynchronously.",
    }


@router.get("/progress")
async def import_progress(
    call_ids: list[UUID] = Query(..., min_length=1, max_length=MAX_ROWS),
    ctx: WorkspaceContext = Depends(get_workspace_context),
    session: AsyncSession = Depends(get_db_session),
) -> dict:
    """Return persisted call and latest evaluation states for an imported batch."""
    calls = (await session.execute(select(Call).where(
        Call.workspace_id == ctx.workspace_id, Call.id.in_(call_ids)
    ))).scalars().all()
    if len(calls) != len(set(call_ids)):
        raise HTTPException(status_code=404, detail="One or more calls were not found in this workspace.")
    runs = (await session.execute(select(EvaluationRun).where(
        EvaluationRun.workspace_id == ctx.workspace_id,
        EvaluationRun.call_id.in_(call_ids),
    ).order_by(EvaluationRun.created_at.desc()))).scalars().all()
    latest_runs: dict[UUID, EvaluationRun] = {}
    for run in runs:
        latest_runs.setdefault(run.call_id, run)

    jobs = (await session.execute(select(EvaluationJob).where(
        EvaluationJob.workspace_id == ctx.workspace_id,
        EvaluationJob.call_id.in_(call_ids),
    ).order_by(EvaluationJob.created_at.desc()))).scalars().all()
    latest_jobs: dict[UUID, EvaluationJob] = {}
    for job in jobs:
        latest_jobs.setdefault(job.call_id, job)

    items = []
    for call in calls:
        run = latest_runs.get(call.id)
        job = latest_jobs.get(call.id)
        job_status = job.status if job else "pending"
        # The run is created only after a worker has finished evaluating. Read
        # the durable queue row as the source of truth while it is pending or
        # processing, rather than incorrectly reporting every missing run as queued.
        if run is not None:
            evaluation_status = run.status
        elif job_status == "processing":
            evaluation_status = "running"
        elif job_status == "failed":
            evaluation_status = "failed"
        elif job_status == "cancelled":
            evaluation_status = "failed"
        else:
            evaluation_status = "queued"
        items.append({
            "call_id": str(call.id),
            "status": call.status,
            "evaluation_status": evaluation_status,
            "outcome": run.overall_outcome if run else None,
            "duration_seconds": call.duration_seconds,
            "evaluation_duration_ms": run.duration_ms if run else None,
            "attempts": job.attempts if job else 0,
            "max_attempts": job.max_attempts if job else 0,
            "last_error": job.last_error if job and evaluation_status == "failed" else None,
        })
    counts = {key: sum(1 for item in items if item["evaluation_status"] == key)
              for key in ("queued", "running", "completed", "partial", "failed")}
    return {"items": items, "counts": counts, "total": len(items)}
