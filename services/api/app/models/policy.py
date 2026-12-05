"""Policy and immutable PolicyVersion ORM models."""

from __future__ import annotations

import uuid
from typing import TYPE_CHECKING, Any

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB, UUID as PG_UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base
from app.models.base import CreatedAtMixin, TimestampMixin, UUIDPrimaryKeyMixin
from app.models.enums import (
    EvaluationMode,
    PolicyStatus,
    Severity,
    sql_enum_values,
)

if TYPE_CHECKING:
    from app.models.evaluation import EvaluationRunPolicy
    from app.models.user import User
    from app.models.workspace import Workspace


class Policy(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Versioned safety policy owned by a workspace."""

    __tablename__ = "policies"
    __table_args__ = (
        UniqueConstraint("workspace_id", "id", name="uq_policies_workspace_id_id"),
        UniqueConstraint(
            "workspace_id",
            "policy_key",
            name="uq_policies_workspace_policy_key",
        ),
        ForeignKeyConstraint(
            ["workspace_id", "id", "current_version_id"],
            [
                "policy_versions.workspace_id",
                "policy_versions.policy_id",
                "policy_versions.id",
            ],
            name="fk_policies_current_version",
            ondelete="RESTRICT",
            use_alter=True,
        ),
        CheckConstraint(
            f"status IN ({sql_enum_values(PolicyStatus)})",
            name="valid_status",
        ),
        CheckConstraint("length(trim(policy_key)) > 0", name="non_empty_policy_key"),
        Index("ix_policies_workspace_status", "workspace_id", "status"),
    )

    workspace_id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("workspaces.id", ondelete="RESTRICT"),
        nullable=False,
    )
    policy_key: Mapped[str] = mapped_column(String(128), nullable=False)
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    category: Mapped[str] = mapped_column(String(64), nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    status: Mapped[str] = mapped_column(
        String(32),
        nullable=False,
        default=PolicyStatus.DRAFT.value,
        server_default=text(f"'{PolicyStatus.DRAFT.value}'"),
    )
    current_version_id: Mapped[uuid.UUID | None] = mapped_column(
        PG_UUID(as_uuid=True),
        nullable=True,
    )
    created_by_user_id: Mapped[uuid.UUID | None] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )

    workspace: Mapped[Workspace] = relationship(
        back_populates="policies",
        foreign_keys=[workspace_id],
    )
    created_by: Mapped[User | None] = relationship(foreign_keys=[created_by_user_id])
    versions: Mapped[list[PolicyVersion]] = relationship(
        back_populates="policy",
        primaryjoin="and_(Policy.workspace_id == PolicyVersion.workspace_id, Policy.id == PolicyVersion.policy_id)",
        foreign_keys="[PolicyVersion.workspace_id, PolicyVersion.policy_id]",
        overlaps="workspace,policies",
    )
    current_version: Mapped[PolicyVersion | None] = relationship(
        primaryjoin="and_(Policy.workspace_id == PolicyVersion.workspace_id, Policy.id == PolicyVersion.policy_id, Policy.current_version_id == PolicyVersion.id)",
        foreign_keys="[Policy.workspace_id, Policy.id, Policy.current_version_id]",
        post_update=True,
        uselist=False,
        overlaps="policy,versions,workspace,policies",
    )


class PolicyVersion(UUIDPrimaryKeyMixin, CreatedAtMixin, Base):
    """Immutable snapshot of a policy rule definition and metadata.

    Policy versions are append-only by application contract: updates to rule
    logic or severity must create a new PolicyVersion with an incremented
    version_number rather than mutating existing rows.
    """

    __tablename__ = "policy_versions"
    __table_args__ = (
        UniqueConstraint(
            "policy_id",
            "version_number",
            name="uq_policy_versions_policy_version_num",
        ),
        UniqueConstraint(
            "workspace_id",
            "id",
            name="uq_policy_versions_workspace_id_id",
        ),
        UniqueConstraint(
            "workspace_id",
            "policy_id",
            "id",
            name="uq_policy_versions_workspace_policy_id",
        ),
        ForeignKeyConstraint(
            ["workspace_id", "policy_id"],
            ["policies.workspace_id", "policies.id"],
            name="fk_policy_versions_workspace_policy",
            ondelete="RESTRICT",
        ),
        CheckConstraint("version_number > 0", name="positive_version_number"),
        CheckConstraint(
            f"severity IN ({sql_enum_values(Severity)})",
            name="valid_severity",
        ),
        CheckConstraint(
            f"evaluation_mode IN ({sql_enum_values(EvaluationMode)})",
            name="valid_evaluation_mode",
        ),
        CheckConstraint(
            "length(trim(content_hash)) > 0",
            name="non_empty_content_hash",
        ),
        Index(
            "ix_policy_versions_policy_version_num",
            "policy_id",
            "version_number",
        ),
        Index(
            "ix_policy_versions_workspace_policy",
            "workspace_id",
            "policy_id",
        ),
    )

    workspace_id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("workspaces.id", ondelete="RESTRICT"),
        nullable=False,
    )
    policy_id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        nullable=False,
    )
    version_number: Mapped[int] = mapped_column(Integer, nullable=False)
    version_label: Mapped[str | None] = mapped_column(String(64), nullable=True)
    severity: Mapped[str] = mapped_column(String(32), nullable=False)
    evaluation_mode: Mapped[str] = mapped_column(String(32), nullable=False)
    rule_definition: Mapped[dict[str, Any]] = mapped_column(
        JSONB,
        nullable=False,
        default=dict,
        server_default=text("'{}'::jsonb"),
    )
    change_summary: Mapped[str | None] = mapped_column(Text, nullable=True)
    rationale: Mapped[str | None] = mapped_column(Text, nullable=True)
    content_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    is_published: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        default=True,
        server_default=text("true"),
    )
    created_by_user_id: Mapped[uuid.UUID | None] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )

    policy: Mapped[Policy] = relationship(
        back_populates="versions",
        primaryjoin="and_(PolicyVersion.workspace_id == Policy.workspace_id, PolicyVersion.policy_id == Policy.id)",
        foreign_keys="[PolicyVersion.workspace_id, PolicyVersion.policy_id]",
        overlaps="current_version",
    )
    created_by: Mapped[User | None] = relationship(foreign_keys=[created_by_user_id])
    evaluation_run_policies: Mapped[list[EvaluationRunPolicy]] = relationship(
        back_populates="policy_version",
        primaryjoin="and_(PolicyVersion.workspace_id == EvaluationRunPolicy.workspace_id, PolicyVersion.id == EvaluationRunPolicy.policy_version_id)",
        foreign_keys="[EvaluationRunPolicy.workspace_id, EvaluationRunPolicy.policy_version_id]",
        overlaps="evaluation_run,policy_results",
    )
