"""Finding and EvidenceSpan ORM models."""

from __future__ import annotations

import uuid
from typing import TYPE_CHECKING, Any

from sqlalchemy import (
    CheckConstraint,
    Float,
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
    EvidenceType,
    FindingSource,
    FindingStatus,
    PolicyOutcome,
    Severity,
    sql_enum_values,
)

if TYPE_CHECKING:
    from app.models.evaluation import EvaluationRun, EvaluationRunPolicy
    from app.models.policy import PolicyVersion
    from app.models.transcript import TranscriptSegment


class Finding(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Auditable policy finding emitted for an evaluation run and policy result."""

    __tablename__ = "findings"
    __table_args__ = (
        UniqueConstraint(
            "workspace_id",
            "id",
            name="uq_findings_workspace_id_id",
        ),
        UniqueConstraint(
            "workspace_id",
            "call_id",
            "id",
            name="uq_findings_workspace_call_id",
        ),
        ForeignKeyConstraint(
            ["workspace_id", "call_id", "evaluation_run_id"],
            [
                "evaluation_runs.workspace_id",
                "evaluation_runs.call_id",
                "evaluation_runs.id",
            ],
            name="fk_findings_workspace_call_run",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            [
                "workspace_id",
                "evaluation_run_id",
                "policy_version_id",
                "evaluation_run_policy_id",
            ],
            [
                "evaluation_run_policies.workspace_id",
                "evaluation_run_policies.evaluation_run_id",
                "evaluation_run_policies.policy_version_id",
                "evaluation_run_policies.id",
            ],
            name="fk_findings_eval_run_policy",
            ondelete="RESTRICT",
        ),
        CheckConstraint(
            f"severity IN ({sql_enum_values(Severity)})",
            name="valid_severity",
        ),
        CheckConstraint(
            f"outcome IN ({sql_enum_values(PolicyOutcome)})",
            name="valid_outcome",
        ),
        CheckConstraint(
            f"source IN ({sql_enum_values(FindingSource)})",
            name="valid_source",
        ),
        CheckConstraint(
            f"status IN ({sql_enum_values(FindingStatus)})",
            name="valid_status",
        ),
        CheckConstraint(
            "confidence IS NULL OR (confidence >= 0.0 AND confidence <= 1.0)",
            name="valid_confidence",
        ),
        Index(
            "ix_findings_workspace_created_at_desc",
            "workspace_id",
            text("created_at DESC"),
        ),
        Index(
            "ix_findings_workspace_severity_status",
            "workspace_id",
            "severity",
            "status",
        ),
        Index("ix_findings_evaluation_run_id", "evaluation_run_id"),
        Index("ix_findings_workspace_call_id", "workspace_id", "call_id"),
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
    evaluation_run_id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        nullable=False,
    )
    evaluation_run_policy_id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        nullable=False,
    )
    policy_version_id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        nullable=False,
    )
    rule_key: Mapped[str] = mapped_column(String(128), nullable=False)
    severity: Mapped[str] = mapped_column(String(32), nullable=False)
    outcome: Mapped[str] = mapped_column(String(32), nullable=False)
    confidence: Mapped[float | None] = mapped_column(Float, nullable=True)
    source: Mapped[str] = mapped_column(String(32), nullable=False)
    status: Mapped[str] = mapped_column(
        String(32),
        nullable=False,
        default=FindingStatus.OPEN.value,
        server_default=text(f"'{FindingStatus.OPEN.value}'"),
    )
    title: Mapped[str] = mapped_column(String(255), nullable=False)
    rationale: Mapped[str] = mapped_column(Text, nullable=False)
    details: Mapped[dict[str, Any]] = mapped_column(
        JSONB,
        nullable=False,
        default=dict,
        server_default=text("'{}'::jsonb"),
    )

    evaluation_run: Mapped[EvaluationRun] = relationship(
        back_populates="findings",
        primaryjoin="and_(Finding.workspace_id == EvaluationRun.workspace_id, Finding.call_id == EvaluationRun.call_id, Finding.evaluation_run_id == EvaluationRun.id)",
        foreign_keys="[Finding.workspace_id, Finding.call_id, Finding.evaluation_run_id]",
        overlaps="evaluation_run_policy,findings",
    )
    evaluation_run_policy: Mapped[EvaluationRunPolicy] = relationship(
        back_populates="findings",
        primaryjoin="and_(Finding.workspace_id == EvaluationRunPolicy.workspace_id, Finding.evaluation_run_id == EvaluationRunPolicy.evaluation_run_id, Finding.policy_version_id == EvaluationRunPolicy.policy_version_id, Finding.evaluation_run_policy_id == EvaluationRunPolicy.id)",
        foreign_keys="[Finding.workspace_id, Finding.evaluation_run_id, Finding.policy_version_id, Finding.evaluation_run_policy_id]",
        overlaps="evaluation_run,findings",
    )
    policy_version: Mapped[PolicyVersion] = relationship(
        primaryjoin="and_(Finding.workspace_id == PolicyVersion.workspace_id, Finding.policy_version_id == PolicyVersion.id)",
        foreign_keys="[Finding.workspace_id, Finding.policy_version_id]",
        viewonly=True,
    )
    evidence_spans: Mapped[list[EvidenceSpan]] = relationship(
        back_populates="finding",
        primaryjoin="and_(Finding.workspace_id == EvidenceSpan.workspace_id, Finding.call_id == EvidenceSpan.call_id, Finding.id == EvidenceSpan.finding_id)",
        foreign_keys="[EvidenceSpan.workspace_id, EvidenceSpan.call_id, EvidenceSpan.finding_id]",
        overlaps="transcript_segment,evidence_spans",
    )


class EvidenceSpan(UUIDPrimaryKeyMixin, CreatedAtMixin, Base):
    """Transcript segment span supporting, contradicting, or contextualizing a finding."""

    __tablename__ = "evidence_spans"
    __table_args__ = (
        ForeignKeyConstraint(
            ["workspace_id", "call_id", "finding_id"],
            ["findings.workspace_id", "findings.call_id", "findings.id"],
            name="fk_evidence_spans_workspace_call_finding",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["workspace_id", "call_id", "transcript_segment_id"],
            [
                "transcript_segments.workspace_id",
                "transcript_segments.call_id",
                "transcript_segments.id",
            ],
            name="fk_evidence_spans_workspace_call_segment",
            ondelete="RESTRICT",
        ),
        CheckConstraint(
            f"evidence_type IN ({sql_enum_values(EvidenceType)})",
            name="valid_evidence_type",
        ),
        CheckConstraint(
            "char_start IS NULL OR char_start >= 0",
            name="non_negative_char_start",
        ),
        CheckConstraint(
            "char_end IS NULL OR char_end >= 0",
            name="non_negative_char_end",
        ),
        CheckConstraint(
            "char_start IS NULL OR char_end IS NULL OR char_end >= char_start",
            name="valid_char_range",
        ),
        CheckConstraint(
            "start_offset_ms IS NULL OR start_offset_ms >= 0",
            name="non_negative_start_offset",
        ),
        CheckConstraint(
            "end_offset_ms IS NULL OR end_offset_ms >= 0",
            name="non_negative_end_offset",
        ),
        CheckConstraint(
            "start_offset_ms IS NULL OR end_offset_ms IS NULL OR end_offset_ms >= start_offset_ms",
            name="valid_time_range",
        ),
        Index("ix_evidence_spans_finding_id", "finding_id"),
        Index("ix_evidence_spans_transcript_segment_id", "transcript_segment_id"),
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
    finding_id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        nullable=False,
    )
    transcript_segment_id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        nullable=False,
    )
    char_start: Mapped[int | None] = mapped_column(Integer, nullable=True)
    char_end: Mapped[int | None] = mapped_column(Integer, nullable=True)
    start_offset_ms: Mapped[int | None] = mapped_column(Integer, nullable=True)
    end_offset_ms: Mapped[int | None] = mapped_column(Integer, nullable=True)
    quoted_text: Mapped[str] = mapped_column(Text, nullable=False)
    evidence_type: Mapped[str] = mapped_column(
        String(32),
        nullable=False,
        default=EvidenceType.SUPPORTING.value,
        server_default=text(f"'{EvidenceType.SUPPORTING.value}'"),
    )
    explanation: Mapped[str | None] = mapped_column(Text, nullable=True)
    span_metadata: Mapped[dict[str, Any]] = mapped_column(
        "metadata",
        JSONB,
        nullable=False,
        default=dict,
        server_default=text("'{}'::jsonb"),
    )

    finding: Mapped[Finding] = relationship(
        back_populates="evidence_spans",
        primaryjoin="and_(EvidenceSpan.workspace_id == Finding.workspace_id, EvidenceSpan.call_id == Finding.call_id, EvidenceSpan.finding_id == Finding.id)",
        foreign_keys="[EvidenceSpan.workspace_id, EvidenceSpan.call_id, EvidenceSpan.finding_id]",
        overlaps="transcript_segment,evidence_spans",
    )
    transcript_segment: Mapped[TranscriptSegment] = relationship(
        back_populates="evidence_spans",
        primaryjoin="and_(EvidenceSpan.workspace_id == TranscriptSegment.workspace_id, EvidenceSpan.call_id == TranscriptSegment.call_id, EvidenceSpan.transcript_segment_id == TranscriptSegment.id)",
        foreign_keys="[EvidenceSpan.workspace_id, EvidenceSpan.call_id, EvidenceSpan.transcript_segment_id]",
        overlaps="finding,evidence_spans",
    )
