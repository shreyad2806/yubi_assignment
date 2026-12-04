"""EvaluationRun and EvaluationRunPolicy ORM models."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import TYPE_CHECKING, Any

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    Float,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    Integer,
    String,
    UniqueConstraint,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB, UUID as PG_UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base
from app.models.base import CreatedAtMixin, UUIDPrimaryKeyMixin
from app.models.enums import (
    EvaluationOverallOutcome,
    EvaluationPolicyStatus,
    EvaluationRunStatus,
    EvaluationRunTrigger,
    PolicyOutcome,
    sql_enum_values,
)

if TYPE_CHECKING:
    from app.models.call import Call
    from app.models.finding import Finding
    from app.models.policy import PolicyVersion


class EvaluationRun(UUIDPrimaryKeyMixin, CreatedAtMixin, Base):
    """Execution record for evaluating a call against a snapshot of policies."""

    __tablename__ = "evaluation_runs"
    __table_args__ = (
        UniqueConstraint(
            "workspace_id",
            "id",
            name="uq_evaluation_runs_workspace_id_id",
        ),
        UniqueConstraint(
            "workspace_id",
            "call_id",
            "id",
            name="uq_evaluation_runs_workspace_call_id",
        ),
        ForeignKeyConstraint(
            ["workspace_id", "call_id"],
            ["calls.workspace_id", "calls.id"],
            name="fk_evaluation_runs_workspace_call",
            ondelete="RESTRICT",
        ),
        CheckConstraint(
            f"status IN ({sql_enum_values(EvaluationRunStatus)})",
            name="valid_status",
        ),
        CheckConstraint(
            f"overall_outcome IS NULL OR overall_outcome IN ({sql_enum_values(EvaluationOverallOutcome)})",
            name="valid_overall_outcome",
        ),
        CheckConstraint(
            f"trigger_type IN ({sql_enum_values(EvaluationRunTrigger)})",
            name="valid_trigger_type",
        ),
        CheckConstraint(
            "total_policies >= 0 AND passed_count >= 0 AND violation_count >= 0 "
            "AND needs_review_count >= 0 AND not_applicable_count >= 0 AND error_count >= 0",
            name="non_negative_counts",
        ),
        CheckConstraint(
            "passed_count + violation_count + needs_review_count + not_applicable_count + error_count <= total_policies",
            name="valid_count_sum",
        ),
        CheckConstraint(
            "duration_ms IS NULL OR duration_ms >= 0",
            name="non_negative_duration",
        ),
        CheckConstraint(
            "started_at IS NULL OR completed_at IS NULL OR completed_at >= started_at",
            name="valid_timestamps",
        ),
        Index(
            "ix_evaluation_runs_workspace_created_at_desc",
            "workspace_id",
            text("created_at DESC"),
        ),
        Index(
            "ix_evaluation_runs_workspace_call",
            "workspace_id",
            "call_id",
        ),
        Index(
            "ix_evaluation_runs_workspace_status",
            "workspace_id",
            "status",
        ),
    )

    workspace_id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("workspaces.id", ondelete="RESTRICT"),
        nullable=False,
    )
    call_id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        nullable=False,
    )
    trigger_type: Mapped[str] = mapped_column(
        String(32),
        nullable=False,
        default=EvaluationRunTrigger.API.value,
        server_default=text(f"'{EvaluationRunTrigger.API.value}'"),
    )
    status: Mapped[str] = mapped_column(
        String(32),
        nullable=False,
        default=EvaluationRunStatus.PENDING.value,
        server_default=text(f"'{EvaluationRunStatus.PENDING.value}'"),
    )
    overall_outcome: Mapped[str | None] = mapped_column(String(32), nullable=True)
    engine_version: Mapped[str] = mapped_column(String(64), nullable=False)
    semantic_provider: Mapped[str | None] = mapped_column(String(64), nullable=True)
    semantic_model: Mapped[str | None] = mapped_column(String(128), nullable=True)
    semantic_metadata: Mapped[dict[str, Any]] = mapped_column(
        JSONB,
        nullable=False,
        default=dict,
        server_default=text("'{}'::jsonb"),
    )
    semantic_config: Mapped[dict[str, Any]] = mapped_column(
        JSONB,
        nullable=False,
        default=dict,
        server_default=text("'{}'::jsonb"),
    )
    policy_snapshot_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    total_policies: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        default=0,
        server_default=text("0"),
    )
    passed_count: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        default=0,
        server_default=text("0"),
    )
    violation_count: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        default=0,
        server_default=text("0"),
    )
    needs_review_count: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        default=0,
        server_default=text("0"),
    )
    not_applicable_count: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        default=0,
        server_default=text("0"),
    )
    error_count: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        default=0,
        server_default=text("0"),
    )
    started_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )
    completed_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )
    duration_ms: Mapped[int | None] = mapped_column(Integer, nullable=True)
    error_details: Mapped[dict[str, Any] | None] = mapped_column(JSONB, nullable=True)

    call: Mapped[Call] = relationship(
        back_populates="evaluation_runs",
        primaryjoin="and_(EvaluationRun.workspace_id == Call.workspace_id, EvaluationRun.call_id == Call.id)",
        foreign_keys="[EvaluationRun.workspace_id, EvaluationRun.call_id]",
    )
    policy_results: Mapped[list[EvaluationRunPolicy]] = relationship(
        back_populates="evaluation_run",
        primaryjoin="and_(EvaluationRun.workspace_id == EvaluationRunPolicy.workspace_id, EvaluationRun.id == EvaluationRunPolicy.evaluation_run_id)",
        foreign_keys="[EvaluationRunPolicy.workspace_id, EvaluationRunPolicy.evaluation_run_id]",
        overlaps="policy_version,evaluation_run_policies",
    )
    findings: Mapped[list[Finding]] = relationship(
        back_populates="evaluation_run",
        primaryjoin="and_(EvaluationRun.workspace_id == Finding.workspace_id, EvaluationRun.call_id == Finding.call_id, EvaluationRun.id == Finding.evaluation_run_id)",
        foreign_keys="[Finding.workspace_id, Finding.call_id, Finding.evaluation_run_id]",
        overlaps="evaluation_run_policy,findings",
    )


class EvaluationRunPolicy(UUIDPrimaryKeyMixin, CreatedAtMixin, Base):
    """Per-policy-version execution outcome within an evaluation run."""

    __tablename__ = "evaluation_run_policies"
    __table_args__ = (
        UniqueConstraint(
            "evaluation_run_id",
            "policy_version_id",
            name="uq_evaluation_run_policies_run_policy_version",
        ),
        UniqueConstraint(
            "workspace_id",
            "id",
            name="uq_evaluation_run_policies_workspace_id_id",
        ),
        UniqueConstraint(
            "workspace_id",
            "evaluation_run_id",
            "policy_version_id",
            "id",
            name="uq_eval_run_policies_ws_run_pv_id",
        ),
        ForeignKeyConstraint(
            ["workspace_id", "evaluation_run_id"],
            ["evaluation_runs.workspace_id", "evaluation_runs.id"],
            name="fk_eval_run_policies_workspace_run",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["workspace_id", "policy_version_id"],
            ["policy_versions.workspace_id", "policy_versions.id"],
            name="fk_eval_run_policies_workspace_policy_version",
            ondelete="RESTRICT",
        ),
        CheckConstraint(
            f"status IN ({sql_enum_values(EvaluationPolicyStatus)})",
            name="valid_status",
        ),
        CheckConstraint(
            f"outcome IS NULL OR outcome IN ({sql_enum_values(PolicyOutcome)})",
            name="valid_outcome",
        ),
        CheckConstraint(
            "score IS NULL OR (score >= 0.0 AND score <= 1.0)",
            name="valid_score",
        ),
        CheckConstraint(
            "started_at IS NULL OR completed_at IS NULL OR completed_at >= started_at",
            name="valid_timestamps",
        ),
        Index(
            "ix_evaluation_run_policies_run_pv",
            "evaluation_run_id",
            "policy_version_id",
        ),
        Index(
            "ix_evaluation_run_policies_workspace_pv",
            "workspace_id",
            "policy_version_id",
        ),
    )

    workspace_id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("workspaces.id", ondelete="RESTRICT"),
        nullable=False,
    )
    evaluation_run_id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        nullable=False,
    )
    policy_version_id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        nullable=False,
    )
    status: Mapped[str] = mapped_column(
        String(32),
        nullable=False,
        default=EvaluationPolicyStatus.PENDING.value,
        server_default=text(f"'{EvaluationPolicyStatus.PENDING.value}'"),
    )
    outcome: Mapped[str | None] = mapped_column(String(32), nullable=True)
    score: Mapped[float | None] = mapped_column(Float, nullable=True)
    evaluation_details: Mapped[dict[str, Any]] = mapped_column(
        JSONB,
        nullable=False,
        default=dict,
        server_default=text("'{}'::jsonb"),
    )
    error_details: Mapped[dict[str, Any] | None] = mapped_column(JSONB, nullable=True)
    started_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )
    completed_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )

    evaluation_run: Mapped[EvaluationRun] = relationship(
        back_populates="policy_results",
        primaryjoin="and_(EvaluationRunPolicy.workspace_id == EvaluationRun.workspace_id, EvaluationRunPolicy.evaluation_run_id == EvaluationRun.id)",
        foreign_keys="[EvaluationRunPolicy.workspace_id, EvaluationRunPolicy.evaluation_run_id]",
        overlaps="policy_version,evaluation_run_policies",
    )
    policy_version: Mapped[PolicyVersion] = relationship(
        back_populates="evaluation_run_policies",
        primaryjoin="and_(EvaluationRunPolicy.workspace_id == PolicyVersion.workspace_id, EvaluationRunPolicy.policy_version_id == PolicyVersion.id)",
        foreign_keys="[EvaluationRunPolicy.workspace_id, EvaluationRunPolicy.policy_version_id]",
        overlaps="evaluation_run,policy_results",
    )
    findings: Mapped[list[Finding]] = relationship(
        back_populates="evaluation_run_policy",
        primaryjoin="and_(EvaluationRunPolicy.workspace_id == Finding.workspace_id, EvaluationRunPolicy.evaluation_run_id == Finding.evaluation_run_id, EvaluationRunPolicy.policy_version_id == Finding.policy_version_id, EvaluationRunPolicy.id == Finding.evaluation_run_policy_id)",
        foreign_keys="[Finding.workspace_id, Finding.evaluation_run_id, Finding.policy_version_id, Finding.evaluation_run_policy_id]",
        overlaps="evaluation_run,findings",
    )
