"""Workspace context extraction and tenant validation dependency.

Interim Stage 3 mechanism: derives workspace scope from the X-Workspace-ID
request header. Production authentication will later bind workspace membership
from the authenticated principal.
"""

from __future__ import annotations

from dataclasses import dataclass
from ipaddress import ip_address
from uuid import UUID

from fastapi import Depends, Header, Request
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import (
    DomainValidationError,
    InvalidWorkspaceIdError,
    WorkspaceContextRequiredError,
    WorkspaceInactiveError,
    WorkspaceNotFoundError,
)
from app.db.session import get_db_session
from app.models.enums import WorkspaceStatus
from app.models.workspace import Workspace

MAX_REQUEST_ID_LENGTH = 128


@dataclass(frozen=True, slots=True)
class WorkspaceContext:
    """Validated workspace tenant scope for the current request."""

    workspace_id: UUID
    status: str = WorkspaceStatus.ACTIVE.value


async def get_workspace_context(
    x_workspace_id: str | None = Header(
        default=None,
        alias="X-Workspace-ID",
        description="UUID of the active workspace tenant scope.",
    ),
    session: AsyncSession = Depends(get_db_session),
) -> WorkspaceContext:
    """Validate X-Workspace-ID header and ensure the workspace exists and is active."""
    if x_workspace_id is None or not x_workspace_id.strip():
        raise WorkspaceContextRequiredError()

    try:
        workspace_uuid = UUID(x_workspace_id.strip())
    except ValueError as exc:
        raise InvalidWorkspaceIdError() from exc

    stmt = select(Workspace.id, Workspace.status).where(Workspace.id == workspace_uuid)
    row = (await session.execute(stmt)).first()
    if row is None:
        raise WorkspaceNotFoundError()

    workspace_id, workspace_status = row
    if workspace_status != WorkspaceStatus.ACTIVE.value:
        raise WorkspaceInactiveError()

    return WorkspaceContext(workspace_id=workspace_id, status=workspace_status)


def extract_request_metadata(request: Request) -> tuple[str | None, str | None]:
    """Extract correlation request_id (<= 128 chars) and validated IPv4/IPv6 client IP."""
    raw_req_id = request.headers.get("X-Request-ID")
    request_id = raw_req_id.strip() if raw_req_id and raw_req_id.strip() else None
    if request_id is not None and len(request_id) > MAX_REQUEST_ID_LENGTH:
        raise DomainValidationError(
            f"X-Request-ID header cannot exceed {MAX_REQUEST_ID_LENGTH} characters.",
            details={
                "header": "X-Request-ID",
                "max_length": MAX_REQUEST_ID_LENGTH,
                "actual_length": len(request_id),
            },
        )

    client_ip: str | None = None
    if request.client is not None and request.client.host:
        try:
            client_ip = str(ip_address(request.client.host))
        except ValueError:
            client_ip = None

    return request_id, client_ip
