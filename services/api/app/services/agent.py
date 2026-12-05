"""Business logic for workspace-scoped voice agent management."""

from __future__ import annotations

from uuid import UUID

from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import AgentExternalIdConflictError
from app.core.logging import get_logger
from app.models.agent import Agent
from app.repositories.agent import AgentCreateData, AgentRepository
from app.repositories.audit import AuditRepository
from app.repositories.base import extract_constraint_name
from app.schemas.agent import AgentCreateRequest

logger = get_logger(__name__)


class AgentService:
    """Coordinates agent registration, listing, and audit logging."""

    @staticmethod
    async def create_agent(
        session: AsyncSession,
        *,
        workspace_id: UUID,
        request: AgentCreateRequest,
        request_id: str | None = None,
        ip_address: str | None = None,
    ) -> Agent:
        """Create a workspace-scoped agent and emit an audit event atomically."""
        values = AgentCreateData(
            name=request.name,
            external_agent_id=request.external_agent_id,
            description=request.description,
            environment=request.environment,
            status=request.status.value,
            metadata=request.metadata,
        )
        try:
            agent = await AgentRepository.create(
                session,
                workspace_id=workspace_id,
                values=values,
            )
            await AuditRepository.create(
                session,
                workspace_id=workspace_id,
                action="agent.created",
                entity_type="agent",
                entity_id=agent.id,
                agent_id=agent.id,
                request_id=request_id,
                ip_address=ip_address,
                metadata={
                    "name": agent.name,
                    "external_agent_id": agent.external_agent_id,
                    "environment": agent.environment,
                    "status": agent.status,
                },
            )
            await session.commit()
        except IntegrityError as exc:
            await session.rollback()
            constraint = extract_constraint_name(exc)
            if constraint == "uq_agents_workspace_external_agent_id":
                raise AgentExternalIdConflictError() from exc
            raise
        except Exception:
            await session.rollback()
            raise

        logger.info(
            "agent_created",
            workspace_id=str(workspace_id),
            agent_id=str(agent.id),
        )
        return agent

    @staticmethod
    async def list_agents(
        session: AsyncSession,
        *,
        workspace_id: UUID,
        limit: int,
        offset: int,
        search: str | None = None,
        status: str | None = None,
    ) -> tuple[list[Agent], int]:
        """List agents within the active workspace."""
        return await AgentRepository.list(
            session,
            workspace_id=workspace_id,
            limit=limit,
            offset=offset,
            search=search,
            status=status,
        )
