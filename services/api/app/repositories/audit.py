"""Workspace-scoped append-only repository for audit events."""

from __future__ import annotations

from typing import Any
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.logging import sanitize_value
from app.models.audit import AuditEvent


class AuditRepository:
    """Data access methods for the append-only audit_events table."""

    @staticmethod
    async def create(
        session: AsyncSession,
        *,
        workspace_id: UUID,
        action: str,
        entity_type: str,
        entity_id: UUID | None = None,
        actor_user_id: UUID | None = None,
        call_id: UUID | None = None,
        agent_id: UUID | None = None,
        request_id: str | None = None,
        ip_address: str | None = None,
        metadata: dict[str, Any] | None = None,
    ) -> AuditEvent:
        sanitized_details = sanitize_value(metadata or {})
        event = AuditEvent(
            workspace_id=workspace_id,
            actor_user_id=actor_user_id,
            action=action,
            entity_type=entity_type,
            entity_id=entity_id,
            call_id=call_id,
            agent_id=agent_id,
            request_id=request_id,
            ip_address=ip_address,
            details=sanitized_details,
        )
        session.add(event)
        await session.flush()
        return event
