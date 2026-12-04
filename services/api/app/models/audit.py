"""Append-only AuditEvent ORM model."""

from __future__ import annotations

import uuid
from typing import TYPE_CHECKING, Any

from sqlalchemy import (
    CheckConstraint,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    String,
    text,
)
from sqlalchemy.dialects.postgresql import INET, JSONB, UUID as PG_UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base
from app.models.base import CreatedAtMixin, UUIDPrimaryKeyMixin

if TYPE_CHECKING:
    from app.models.agent import Agent
    from app.models.call import Call
    from app.models.user import User
    from app.models.workspace import Workspace


class AuditEvent(UUIDPrimaryKeyMixin, CreatedAtMixin, Base):
    """Append-only audit trail entry scoped to a workspace.

    Application services must treat AuditEvent rows as immutable and never store
    credentials, API keys, tokens, or secrets in details.
    """

    __tablename__ = "audit_events"
    __table_args__ = (
        ForeignKeyConstraint(
            ["workspace_id", "call_id"],
            ["calls.workspace_id", "calls.id"],
            name="fk_audit_events_workspace_call",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["workspace_id", "agent_id"],
            ["agents.workspace_id", "agents.id"],
            name="fk_audit_events_workspace_agent",
            ondelete="RESTRICT",
        ),
        CheckConstraint("length(trim(action)) > 0", name="non_empty_action"),
        CheckConstraint(
            "length(trim(entity_type)) > 0",
            name="non_empty_entity_type",
        ),
        Index(
            "ix_audit_events_workspace_created_at_desc",
            "workspace_id",
            text("created_at DESC"),
        ),
        Index(
            "ix_audit_events_workspace_entity",
            "workspace_id",
            "entity_type",
            "entity_id",
        ),
    )

    workspace_id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("workspaces.id", ondelete="RESTRICT"),
        nullable=False,
    )
    actor_user_id: Mapped[uuid.UUID | None] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )
    action: Mapped[str] = mapped_column(String(128), nullable=False)
    entity_type: Mapped[str] = mapped_column(String(64), nullable=False)
    entity_id: Mapped[uuid.UUID | None] = mapped_column(
        PG_UUID(as_uuid=True),
        nullable=True,
    )
    call_id: Mapped[uuid.UUID | None] = mapped_column(
        PG_UUID(as_uuid=True),
        nullable=True,
    )
    agent_id: Mapped[uuid.UUID | None] = mapped_column(
        PG_UUID(as_uuid=True),
        nullable=True,
    )
    request_id: Mapped[str | None] = mapped_column(String(128), nullable=True)
    ip_address: Mapped[str | None] = mapped_column(INET, nullable=True)
    details: Mapped[dict[str, Any]] = mapped_column(
        JSONB,
        nullable=False,
        default=dict,
        server_default=text("'{}'::jsonb"),
    )

    workspace: Mapped[Workspace] = relationship(
        back_populates="audit_events",
        foreign_keys=[workspace_id],
    )
    actor: Mapped[User | None] = relationship(foreign_keys=[actor_user_id])
    call: Mapped[Call | None] = relationship(
        primaryjoin="and_(AuditEvent.workspace_id == Call.workspace_id, AuditEvent.call_id == Call.id)",
        foreign_keys="[AuditEvent.workspace_id, AuditEvent.call_id]",
        overlaps="workspace,audit_events",
    )
    agent: Mapped[Agent | None] = relationship(
        primaryjoin="and_(AuditEvent.workspace_id == Agent.workspace_id, AuditEvent.agent_id == Agent.id)",
        foreign_keys="[AuditEvent.workspace_id, AuditEvent.agent_id]",
        overlaps="call,workspace,audit_events",
    )
