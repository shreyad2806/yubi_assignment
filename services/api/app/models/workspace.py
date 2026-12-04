"""Workspace and WorkspaceMembership ORM models."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import TYPE_CHECKING, Any

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    String,
    UniqueConstraint,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB, UUID as PG_UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base
from app.models.base import TimestampMixin, UUIDPrimaryKeyMixin
from app.models.enums import (
    MembershipRole,
    MembershipStatus,
    WorkspaceStatus,
    sql_enum_values,
)

if TYPE_CHECKING:
    from app.models.agent import Agent
    from app.models.audit import AuditEvent
    from app.models.call import Call
    from app.models.policy import Policy
    from app.models.user import User


class Workspace(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Tenant isolation boundary for agents, calls, policies, and audit data."""

    __tablename__ = "workspaces"
    __table_args__ = (
        UniqueConstraint("slug", name="uq_workspaces_slug"),
        CheckConstraint(
            f"status IN ({sql_enum_values(WorkspaceStatus)})",
            name="valid_status",
        ),
        CheckConstraint("length(trim(slug)) > 0", name="non_empty_slug"),
        Index("ix_workspaces_status", "status"),
    )

    name: Mapped[str] = mapped_column(String(255), nullable=False)
    slug: Mapped[str] = mapped_column(String(128), nullable=False)
    status: Mapped[str] = mapped_column(
        String(32),
        nullable=False,
        default=WorkspaceStatus.ACTIVE.value,
        server_default=text(f"'{WorkspaceStatus.ACTIVE.value}'"),
    )
    settings: Mapped[dict[str, Any]] = mapped_column(
        JSONB,
        nullable=False,
        default=dict,
        server_default=text("'{}'::jsonb"),
    )

    memberships: Mapped[list[WorkspaceMembership]] = relationship(
        back_populates="workspace",
        cascade="save-update, merge",
    )
    agents: Mapped[list[Agent]] = relationship(
        back_populates="workspace",
        cascade="save-update, merge",
    )
    calls: Mapped[list[Call]] = relationship(
        back_populates="workspace",
        cascade="save-update, merge",
        overlaps="agent,calls",
    )
    policies: Mapped[list[Policy]] = relationship(
        back_populates="workspace",
        cascade="save-update, merge",
    )
    audit_events: Mapped[list[AuditEvent]] = relationship(
        back_populates="workspace",
        cascade="save-update, merge",
    )


class WorkspaceMembership(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Role-based membership linking a user to a workspace."""

    __tablename__ = "workspace_memberships"
    __table_args__ = (
        UniqueConstraint(
            "workspace_id",
            "user_id",
            name="uq_workspace_memberships_workspace_user",
        ),
        UniqueConstraint(
            "workspace_id",
            "id",
            name="uq_workspace_memberships_workspace_id_id",
        ),
        CheckConstraint(
            f"role IN ({sql_enum_values(MembershipRole)})",
            name="valid_role",
        ),
        CheckConstraint(
            f"status IN ({sql_enum_values(MembershipStatus)})",
            name="valid_status",
        ),
        Index("ix_workspace_memberships_workspace_id", "workspace_id"),
        Index("ix_workspace_memberships_user_id", "user_id"),
    )

    workspace_id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("workspaces.id", ondelete="RESTRICT"),
        nullable=False,
    )
    user_id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="RESTRICT"),
        nullable=False,
    )
    role: Mapped[str] = mapped_column(
        String(32),
        nullable=False,
        default=MembershipRole.VIEWER.value,
        server_default=text(f"'{MembershipRole.VIEWER.value}'"),
    )
    status: Mapped[str] = mapped_column(
        String(32),
        nullable=False,
        default=MembershipStatus.ACTIVE.value,
        server_default=text(f"'{MembershipStatus.ACTIVE.value}'"),
    )
    invited_by_user_id: Mapped[uuid.UUID | None] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )
    joined_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )

    workspace: Mapped[Workspace] = relationship(back_populates="memberships")
    user: Mapped[User] = relationship(
        back_populates="memberships",
        foreign_keys=[user_id],
    )
    invited_by: Mapped[User | None] = relationship(
        foreign_keys=[invited_by_user_id],
    )
