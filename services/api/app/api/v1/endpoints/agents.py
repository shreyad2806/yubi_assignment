"""Agent management API endpoints."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Query, Request, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.workspace import (
    WorkspaceContext,
    extract_request_metadata,
    get_workspace_context,
)
from app.db.session import get_db_session
from app.models.enums import AgentStatus
from app.schemas.agent import AgentCreateRequest, AgentResponse, AgentSummary
from app.schemas.common import ErrorResponse, PaginatedResponse, PaginationMeta
from app.services.agent import AgentService

router = APIRouter(prefix="/agents", tags=["Agents"])


@router.post(
    "",
    response_model=AgentResponse,
    status_code=status.HTTP_201_CREATED,
    responses={
        400: {"model": ErrorResponse},
        403: {"model": ErrorResponse},
        404: {"model": ErrorResponse},
        409: {"model": ErrorResponse},
        422: {"model": ErrorResponse},
    },
    summary="Create agent",
    description="Register a voice agent within the active workspace.",
)
async def create_agent(
    payload: AgentCreateRequest,
    request: Request,
    ctx: WorkspaceContext = Depends(get_workspace_context),
    session: AsyncSession = Depends(get_db_session),
) -> AgentResponse:
    request_id, ip_address = extract_request_metadata(request)
    agent = await AgentService.create_agent(
        session,
        workspace_id=ctx.workspace_id,
        request=payload,
        request_id=request_id,
        ip_address=ip_address,
    )
    return AgentResponse.model_validate(agent)


@router.get(
    "",
    response_model=PaginatedResponse[AgentSummary],
    status_code=status.HTTP_200_OK,
    responses={
        400: {"model": ErrorResponse},
        403: {"model": ErrorResponse},
        404: {"model": ErrorResponse},
        422: {"model": ErrorResponse},
    },
    summary="List agents",
    description="List voice agents belonging to the active workspace.",
)
async def list_agents(
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    search: str | None = Query(default=None, max_length=255),
    agent_status: AgentStatus | None = Query(default=None, alias="status"),
    ctx: WorkspaceContext = Depends(get_workspace_context),
    session: AsyncSession = Depends(get_db_session),
) -> PaginatedResponse[AgentSummary]:
    items, total = await AgentService.list_agents(
        session,
        workspace_id=ctx.workspace_id,
        limit=limit,
        offset=offset,
        search=search,
        status=agent_status.value if agent_status is not None else None,
    )
    return PaginatedResponse[AgentSummary](
        items=[AgentSummary.model_validate(item) for item in items],
        pagination=PaginationMeta(
            limit=limit,
            offset=offset,
            total=total,
            has_more=(offset + len(items)) < total,
        ),
    )
