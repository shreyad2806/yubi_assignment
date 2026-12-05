"""Workspace-scoped repository for voice agents."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any
from uuid import UUID

from sqlalchemy import or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.agent import Agent
from app.models.enums import AgentStatus
from app.repositories.base import escape_like, execute_paginated


@dataclass(frozen=True, slots=True)
class AgentCreateData:
    """Validated values for creating a workspace-scoped agent."""

    name: str
    external_agent_id: str | None = None
    description: str | None = None
    environment: str = "production"
    status: str = AgentStatus.ACTIVE.value
    metadata: dict[str, Any] = field(default_factory=dict)


class AgentRepository:
    """Data access methods for the agents table."""

    @staticmethod
    async def create(
        session: AsyncSession,
        *,
        workspace_id: UUID,
        values: AgentCreateData,
    ) -> Agent:
        agent = Agent(
            workspace_id=workspace_id,
            name=values.name,
            external_agent_id=values.external_agent_id,
            description=values.description,
            environment=values.environment,
            status=values.status,
            agent_metadata=values.metadata,
        )
        session.add(agent)
        await session.flush()
        await session.refresh(agent)
        return agent

    @staticmethod
    async def get_by_id(
        session: AsyncSession,
        *,
        workspace_id: UUID,
        agent_id: UUID,
    ) -> Agent | None:
        stmt = select(Agent).where(
            Agent.workspace_id == workspace_id,
            Agent.id == agent_id,
        )
        return (await session.execute(stmt)).scalar_one_or_none()

    @staticmethod
    async def get_by_external_id(
        session: AsyncSession,
        *,
        workspace_id: UUID,
        external_agent_id: str,
    ) -> Agent | None:
        stmt = select(Agent).where(
            Agent.workspace_id == workspace_id,
            Agent.external_agent_id == external_agent_id,
        )
        return (await session.execute(stmt)).scalar_one_or_none()

    @staticmethod
    async def list(
        session: AsyncSession,
        *,
        workspace_id: UUID,
        limit: int,
        offset: int,
        search: str | None = None,
        status: str | None = None,
    ) -> tuple[list[Agent], int]:
        stmt = select(Agent).where(Agent.workspace_id == workspace_id)

        if status is not None:
            stmt = stmt.where(Agent.status == status)

        if search is not None and search.strip():
            pattern = f"%{escape_like(search.strip())}%"
            stmt = stmt.where(
                or_(
                    Agent.name.ilike(pattern, escape="\\"),
                    Agent.external_agent_id.ilike(pattern, escape="\\"),
                )
            )

        stmt = stmt.order_by(Agent.created_at.desc(), Agent.id.desc())
        return await execute_paginated(session, stmt, limit=limit, offset=offset)
