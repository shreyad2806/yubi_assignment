"""Voice Agent ORM model."""

from __future__ import annotations

import uuid
from typing import TYPE_CHECKING, Any

from sqlalchemy import (
    CheckConstraint,
    ForeignKey,
    Index,
    String,
    Text,
    UniqueConstraint,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB, UUID as PG_UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base
from app.models.base import TimestampMixin, UUIDPrimaryKeyMixin
from app.models.enums import AgentStatus, sql_enum_values

if TYPE_CHECKING:
    from app.models.call import Call
    from app.models.workspace import Workspace


class Agent(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Autonomous voice agent registered within a workspace."""

    __tablename__ = "agents"
    __table_args__ = (
        UniqueConstraint("workspace_id", "id", name="uq_agents_workspace_id_id"),
        CheckConstraint(
            f"status IN ({sql_enum_values(AgentStatus)})",
            name="valid_status",
        ),
        Index(
            "uq_agents_workspace_external_agent_id",
            "workspace_id",
            "external_agent_id",
            unique=True,
            postgresql_where=text("external_agent_id IS NOT NULL"),
        ),
        Index("ix_agents_workspace_status", "workspace_id", "status"),
    )

    workspace_id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("workspaces.id", ondelete="RESTRICT"),
        nullable=False,
    )
    external_agent_id: Mapped[str | None] = mapped_column(String(255), nullable=True)
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    environment: Mapped[str] = mapped_column(
        String(64),
        nullable=False,
        default="production",
        server_default=text("'production'"),
    )
    status: Mapped[str] = mapped_column(
        String(32),
        nullable=False,
        default=AgentStatus.ACTIVE.value,
        server_default=text(f"'{AgentStatus.ACTIVE.value}'"),
    )
    agent_metadata: Mapped[dict[str, Any]] = mapped_column(
        "metadata",
        JSONB,
        nullable=False,
        default=dict,
        server_default=text("'{}'::jsonb"),
    )

    workspace: Mapped[Workspace] = relationship(back_populates="agents")
    calls: Mapped[list[Call]] = relationship(
        back_populates="agent",
        primaryjoin="and_(Agent.workspace_id == Call.workspace_id, Agent.id == Call.agent_id)",
        foreign_keys="[Call.workspace_id, Call.agent_id]",
        overlaps="workspace,calls",
    )
