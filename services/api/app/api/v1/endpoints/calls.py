"""Call ingestion, call retrieval, and transcript API endpoints."""

from __future__ import annotations

from uuid import UUID

from fastapi import APIRouter, Depends, Header, Query, Request, Response, status
from pydantic import AwareDatetime
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.workspace import (
    WorkspaceContext,
    extract_request_metadata,
    get_workspace_context,
)
from app.db.session import get_db_session
from app.models.enums import CallDirection, CallStatus
from app.schemas.call import (
    CallIngestRequest,
    CallIngestResponse,
    CallIngestionMeta,
    CallResponse,
    CallSummary,
)
from app.schemas.common import ErrorResponse, PaginatedResponse, PaginationMeta
from app.schemas.transcript import (
    TranscriptAppendResponse,
    TranscriptIngestRequest,
    TranscriptListResponse,
    TranscriptSegmentResponse,
)
from app.services.call import CallIngestionService
from app.services.transcript import TranscriptService

router = APIRouter(prefix="/calls", tags=["Calls"])


@router.post(
    "",
    response_model=CallIngestResponse,
    status_code=status.HTTP_201_CREATED,
    responses={
        200: {
            "model": CallIngestResponse,
            "description": "Idempotent replay returning the existing ingested call.",
        },
        201: {
            "model": CallIngestResponse,
            "description": "Call ingested and queued for future evaluation.",
        },
        400: {"model": ErrorResponse},
        403: {"model": ErrorResponse},
        404: {"model": ErrorResponse},
        409: {"model": ErrorResponse},
        422: {"model": ErrorResponse},
    },
    summary="Ingest call",
    description=(
        "Atomically ingest a call, optional transcript segments, audit event, and "
        "pending evaluation job without running evaluation."
    ),
)
async def ingest_call(
    payload: CallIngestRequest,
    request: Request,
    response: Response,
    idempotency_key: str | None = Header(
        default=None,
        alias="Idempotency-Key",
        description="Optional workspace-scoped idempotency key for safe retries.",
    ),
    ctx: WorkspaceContext = Depends(get_workspace_context),
    session: AsyncSession = Depends(get_db_session),
) -> CallIngestResponse:
    request_id, ip_address = extract_request_metadata(request)
    result = await CallIngestionService.ingest_call(
        session,
        workspace_id=ctx.workspace_id,
        request=payload,
        idempotency_key=idempotency_key,
        request_id=request_id,
        ip_address=ip_address,
        max_attempts=request.app.state.settings.WORKER_MAX_ATTEMPTS,
    )
    response.status_code = (
        status.HTTP_200_OK if result.is_replay else status.HTTP_201_CREATED
    )
    return CallIngestResponse(
        call=CallResponse.model_validate(result.call),
        ingestion=CallIngestionMeta(
            status="replayed" if result.is_replay else "accepted",
            transcript_segments_created=result.transcript_segments_created,
            current_transcript_segments=result.current_transcript_segments,
            evaluation_job_id=result.evaluation_job_id,
            evaluation_status="queued",
        ),
    )


@router.get(
    "",
    response_model=PaginatedResponse[CallSummary],
    status_code=status.HTTP_200_OK,
    responses={
        400: {"model": ErrorResponse},
        403: {"model": ErrorResponse},
        404: {"model": ErrorResponse},
        422: {"model": ErrorResponse},
    },
    summary="List calls",
    description="List ingested calls within the active workspace.",
)
async def list_calls(
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    agent_id: UUID | None = Query(default=None),
    call_status: CallStatus | None = Query(default=None, alias="status"),
    direction: CallDirection | None = Query(default=None),
    started_from: AwareDatetime | None = Query(default=None),
    started_to: AwareDatetime | None = Query(default=None),
    search: str | None = Query(default=None, max_length=255),
    ctx: WorkspaceContext = Depends(get_workspace_context),
    session: AsyncSession = Depends(get_db_session),
) -> PaginatedResponse[CallSummary]:
    items, total = await CallIngestionService.list_calls(
        session,
        workspace_id=ctx.workspace_id,
        limit=limit,
        offset=offset,
        agent_id=agent_id,
        status=call_status.value if call_status is not None else None,
        direction=direction.value if direction is not None else None,
        started_from=started_from,
        started_to=started_to,
        search=search,
    )
    return PaginatedResponse[CallSummary](
        items=[CallSummary.model_validate(item) for item in items],
        pagination=PaginationMeta(
            limit=limit,
            offset=offset,
            total=total,
            has_more=(offset + len(items)) < total,
        ),
    )


@router.get(
    "/{call_id}",
    response_model=CallResponse,
    status_code=status.HTTP_200_OK,
    responses={
        400: {"model": ErrorResponse},
        403: {"model": ErrorResponse},
        404: {"model": ErrorResponse},
    },
    summary="Get call detail",
    description="Retrieve metadata for a call scoped to the active workspace.",
)
async def get_call(
    call_id: UUID,
    ctx: WorkspaceContext = Depends(get_workspace_context),
    session: AsyncSession = Depends(get_db_session),
) -> CallResponse:
    call = await CallIngestionService.get_call(
        session,
        workspace_id=ctx.workspace_id,
        call_id=call_id,
    )
    return CallResponse.model_validate(call)


@router.post(
    "/{call_id}/transcript",
    response_model=TranscriptAppendResponse,
    status_code=status.HTTP_201_CREATED,
    responses={
        400: {"model": ErrorResponse},
        403: {"model": ErrorResponse},
        404: {"model": ErrorResponse},
        409: {"model": ErrorResponse},
        422: {"model": ErrorResponse},
    },
    summary="Append transcript segments",
    description="Atomically append non-overlapping transcript segments to a call.",
)
async def append_transcript(
    call_id: UUID,
    payload: TranscriptIngestRequest,
    request: Request,
    ctx: WorkspaceContext = Depends(get_workspace_context),
    session: AsyncSession = Depends(get_db_session),
) -> TranscriptAppendResponse:
    request_id, ip_address = extract_request_metadata(request)
    created = await TranscriptService.append_segments(
        session,
        workspace_id=ctx.workspace_id,
        call_id=call_id,
        request=payload,
        request_id=request_id,
        ip_address=ip_address,
    )
    return TranscriptAppendResponse(
        call_id=call_id,
        created_count=len(created),
        segments=[TranscriptSegmentResponse.model_validate(seg) for seg in created],
    )


@router.get(
    "/{call_id}/transcript",
    response_model=TranscriptListResponse,
    status_code=status.HTTP_200_OK,
    responses={
        400: {"model": ErrorResponse},
        403: {"model": ErrorResponse},
        404: {"model": ErrorResponse},
        422: {"model": ErrorResponse},
    },
    summary="Get call transcript",
    description="Retrieve ordered transcript segments for a workspace-owned call.",
)
async def get_transcript(
    call_id: UUID,
    limit: int = Query(default=100, ge=1, le=500),
    offset: int = Query(default=0, ge=0),
    ctx: WorkspaceContext = Depends(get_workspace_context),
    session: AsyncSession = Depends(get_db_session),
) -> TranscriptListResponse:
    items, total = await TranscriptService.list_transcript(
        session,
        workspace_id=ctx.workspace_id,
        call_id=call_id,
        limit=limit,
        offset=offset,
    )
    return TranscriptListResponse(
        call_id=call_id,
        items=[TranscriptSegmentResponse.model_validate(item) for item in items],
        pagination=PaginationMeta(
            limit=limit,
            offset=offset,
            total=total,
            has_more=(offset + len(items)) < total,
        ),
    )
