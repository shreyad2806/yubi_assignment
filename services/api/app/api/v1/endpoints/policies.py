"""Policy management and immutable version publishing API endpoints."""

from __future__ import annotations

from typing import Any
from uuid import UUID

from fastapi import APIRouter, Body, Depends, Query, Request, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.workspace import (
    WorkspaceContext,
    extract_request_metadata,
    get_workspace_context,
)
from app.db.session import get_db_session
from app.models.enums import PolicyStatus
from app.schemas.common import ErrorResponse, PaginatedResponse, PaginationMeta
from app.schemas.policy import (
    PolicyArchiveRequest,
    PolicyCreateRequest,
    PolicyResponse,
    PolicySummary,
    PolicyVersionCreateInput,
    PolicyVersionListResponse,
    PolicyVersionResponse,
)
from app.services.policy import PolicyService

router = APIRouter(prefix="/policies", tags=["Policies"])


@router.post(
    "",
    response_model=PolicyResponse,
    status_code=status.HTTP_201_CREATED,
    responses={
        400: {"model": ErrorResponse},
        403: {"model": ErrorResponse},
        404: {"model": ErrorResponse},
        409: {"model": ErrorResponse},
        422: {"model": ErrorResponse},
    },
    summary="Create policy",
    description="Create a workspace-scoped policy and its immutable version 1.",
)
async def create_policy(
    payload: PolicyCreateRequest,
    request: Request,
    ctx: WorkspaceContext = Depends(get_workspace_context),
    session: AsyncSession = Depends(get_db_session),
) -> PolicyResponse:
    request_id, ip_address = extract_request_metadata(request)
    policy = await PolicyService.create_policy(
        session,
        workspace_id=ctx.workspace_id,
        request=payload,
        request_id=request_id,
        ip_address=ip_address,
    )
    return PolicyResponse.model_validate(policy)


@router.get(
    "",
    response_model=PaginatedResponse[PolicySummary],
    status_code=status.HTTP_200_OK,
    responses={
        400: {"model": ErrorResponse},
        403: {"model": ErrorResponse},
        404: {"model": ErrorResponse},
        422: {"model": ErrorResponse},
    },
    summary="List policies",
    description="List policies belonging to the active workspace.",
)
async def list_policies(
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    search: str | None = Query(default=None, max_length=255),
    policy_status: PolicyStatus | None = Query(default=None, alias="status"),
    category: str | None = Query(default=None, max_length=64),
    ctx: WorkspaceContext = Depends(get_workspace_context),
    session: AsyncSession = Depends(get_db_session),
) -> PaginatedResponse[PolicySummary]:
    policies, total = await PolicyService.list_policies(
        session,
        workspace_id=ctx.workspace_id,
        limit=limit,
        offset=offset,
        search=search,
        status=policy_status.value if policy_status is not None else None,
        category=category,
    )
    summaries = [
        PolicySummary(
            id=policy.id,
            policy_key=policy.policy_key,
            name=policy.name,
            description=policy.description,
            category=policy.category,
            status=policy.status,
            current_version_number=(
                policy.current_version.version_number
                if policy.current_version is not None
                else None
            ),
            created_at=policy.created_at,
            updated_at=policy.updated_at,
        )
        for policy in policies
    ]
    return PaginatedResponse[PolicySummary](
        items=summaries,
        pagination=PaginationMeta(
            limit=limit,
            offset=offset,
            total=total,
            has_more=(offset + len(summaries)) < total,
        ),
    )


@router.get(
    "/{policy_id}",
    response_model=PolicyResponse,
    status_code=status.HTTP_200_OK,
    responses={
        400: {"model": ErrorResponse},
        403: {"model": ErrorResponse},
        404: {"model": ErrorResponse},
    },
    summary="Get policy detail",
    description="Retrieve a policy and its current version summary.",
)
async def get_policy(
    policy_id: UUID,
    ctx: WorkspaceContext = Depends(get_workspace_context),
    session: AsyncSession = Depends(get_db_session),
) -> PolicyResponse:
    policy = await PolicyService.get_policy(
        session,
        workspace_id=ctx.workspace_id,
        policy_id=policy_id,
    )
    return PolicyResponse.model_validate(policy)


@router.post(
    "/{policy_id}/versions",
    response_model=PolicyVersionResponse,
    status_code=status.HTTP_201_CREATED,
    responses={
        400: {"model": ErrorResponse},
        403: {"model": ErrorResponse},
        404: {"model": ErrorResponse},
        409: {"model": ErrorResponse},
        422: {"model": ErrorResponse},
    },
    summary="Publish policy version",
    description="Publish a new immutable policy version and update current_version_id.",
)
async def publish_policy_version(
    policy_id: UUID,
    payload: PolicyVersionCreateInput,
    request: Request,
    ctx: WorkspaceContext = Depends(get_workspace_context),
    session: AsyncSession = Depends(get_db_session),
) -> PolicyVersionResponse:
    request_id, ip_address = extract_request_metadata(request)
    version = await PolicyService.publish_version(
        session,
        workspace_id=ctx.workspace_id,
        policy_id=policy_id,
        request=payload,
        request_id=request_id,
        ip_address=ip_address,
    )
    return PolicyVersionResponse.model_validate(version)


@router.get(
    "/{policy_id}/versions",
    response_model=PolicyVersionListResponse,
    status_code=status.HTTP_200_OK,
    responses={
        400: {"model": ErrorResponse},
        403: {"model": ErrorResponse},
        404: {"model": ErrorResponse},
        422: {"model": ErrorResponse},
    },
    summary="List policy versions",
    description="List immutable historical policy versions ordered by version_number DESC.",
)
async def list_policy_versions(
    policy_id: UUID,
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    ctx: WorkspaceContext = Depends(get_workspace_context),
    session: AsyncSession = Depends(get_db_session),
) -> PolicyVersionListResponse:
    versions, total = await PolicyService.list_versions(
        session,
        workspace_id=ctx.workspace_id,
        policy_id=policy_id,
        limit=limit,
        offset=offset,
    )
    return PolicyVersionListResponse(
        policy_id=policy_id,
        items=[PolicyVersionResponse.model_validate(v) for v in versions],
        pagination=PaginationMeta(
            limit=limit,
            offset=offset,
            total=total,
            has_more=(offset + len(versions)) < total,
        ),
    )


@router.post(
    "/{policy_id}/activate",
    response_model=PolicyResponse,
    status_code=status.HTTP_200_OK,
    responses={
        400: {"model": ErrorResponse},
        403: {"model": ErrorResponse},
        404: {"model": ErrorResponse},
        409: {"model": ErrorResponse},
    },
    summary="Activate policy",
    description="Activate an eligible policy without mutating historical versions.",
)
async def activate_policy(
    policy_id: UUID,
    request: Request,
    _payload: dict[str, Any] | None = Body(default=None),
    ctx: WorkspaceContext = Depends(get_workspace_context),
    session: AsyncSession = Depends(get_db_session),
) -> PolicyResponse:
    request_id, ip_address = extract_request_metadata(request)
    policy = await PolicyService.activate_policy(
        session,
        workspace_id=ctx.workspace_id,
        policy_id=policy_id,
        request_id=request_id,
        ip_address=ip_address,
    )
    return PolicyResponse.model_validate(policy)


@router.post(
    "/{policy_id}/archive",
    response_model=PolicyResponse,
    status_code=status.HTTP_200_OK,
    responses={
        400: {"model": ErrorResponse},
        403: {"model": ErrorResponse},
        404: {"model": ErrorResponse},
        409: {"model": ErrorResponse},
        422: {"model": ErrorResponse},
    },
    summary="Archive policy",
    description="Archive a policy while retaining all immutable versions and audit trails.",
)
async def archive_policy(
    policy_id: UUID,
    request: Request,
    payload: PolicyArchiveRequest | None = Body(default=None),
    ctx: WorkspaceContext = Depends(get_workspace_context),
    session: AsyncSession = Depends(get_db_session),
) -> PolicyResponse:
    request_id, ip_address = extract_request_metadata(request)
    reason = payload.reason if payload is not None else None
    policy = await PolicyService.archive_policy(
        session,
        workspace_id=ctx.workspace_id,
        policy_id=policy_id,
        reason=reason,
        request_id=request_id,
        ip_address=ip_address,
    )
    return PolicyResponse.model_validate(policy)
