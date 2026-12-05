"""Call ORM model."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import TYPE_CHECKING, Any

from sqlalchemy import (
    CheckConstraint,
    DateTime,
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
from app.models.base import TimestampMixin, UUIDPrimaryKeyMixin
from app.models.enums import (
    CallDirection,
    CallStatus,
    TranscriptStatus,
    sql_enum_values,
)

if TYPE_CHECKING:
    from app.models.agent import Agent
    from app.models.evaluation import EvaluationRun
    from app.models.job import EvaluationJob
    from app.models.transcript import TranscriptSegment
    from app.models.workspace import Workspace


class Call(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Voice-agent interaction record scoped to one workspace and one agent."""

    __tablename__ = "calls"
    __table_args__ = (
        UniqueConstraint("workspace_id", "id", name="uq_calls_workspace_id_id"),
        ForeignKeyConstraint(
            ["workspace_id", "agent_id"],
            ["agents.workspace_id", "agents.id"],
            name="fk_calls_workspace_agent",
            ondelete="RESTRICT",
        ),
        CheckConstraint(
            f"direction IN ({sql_enum_values(CallDirection)})",
            name="valid_direction",
        ),
        CheckConstraint(
            f"status IN ({sql_enum_values(CallStatus)})",
            name="valid_status",
        ),
        CheckConstraint(
            f"transcript_status IN ({sql_enum_values(TranscriptStatus)})",
            name="valid_transcript_status",
        ),
        CheckConstraint(
            "duration_seconds IS NULL OR duration_seconds >= 0",
            name="non_negative_duration",
        ),
        CheckConstraint(
            "ended_at IS NULL OR ended_at >= started_at",
            name="valid_timestamps",
        ),
        Index(
            "uq_calls_workspace_external_call_id",
            "workspace_id",
            "external_call_id",
            unique=True,
            postgresql_where=text("external_call_id IS NOT NULL"),
        ),
        Index(
            "uq_calls_workspace_idempotency_key",
            "workspace_id",
            "idempotency_key",
            unique=True,
            postgresql_where=text("idempotency_key IS NOT NULL"),
        ),
        Index(
            "ix_calls_workspace_started_at_desc",
            "workspace_id",
            text("started_at DESC"),
        ),
        Index(
            "ix_calls_workspace_agent_started_at_desc",
            "workspace_id",
            "agent_id",
            text("started_at DESC"),
        ),
        Index("ix_calls_workspace_status", "workspace_id", "status"),
    )

    workspace_id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("workspaces.id", ondelete="RESTRICT"),
        nullable=False,
    )
    agent_id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        nullable=False,
    )
    external_call_id: Mapped[str | None] = mapped_column(String(255), nullable=True)
    idempotency_key: Mapped[str | None] = mapped_column(String(255), nullable=True)
    request_fingerprint: Mapped[str | None] = mapped_column(String(64), nullable=True)
    direction: Mapped[str] = mapped_column(
        String(32),
        nullable=False,
        default=CallDirection.INBOUND.value,
        server_default=text(f"'{CallDirection.INBOUND.value}'"),
    )
    status: Mapped[str] = mapped_column(
        String(32),
        nullable=False,
        default=CallStatus.INGESTED.value,
        server_default=text(f"'{CallStatus.INGESTED.value}'"),
    )
    transcript_status: Mapped[str] = mapped_column(
        String(32),
        nullable=False,
        default=TranscriptStatus.PENDING.value,
        server_default=text(f"'{TranscriptStatus.PENDING.value}'"),
    )
    channel: Mapped[str | None] = mapped_column(String(64), nullable=True)
    customer_ref: Mapped[str | None] = mapped_column(String(255), nullable=True)
    started_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
    )
    ended_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )
    duration_seconds: Mapped[int | None] = mapped_column(Integer, nullable=True)
    raw_payload: Mapped[dict[str, Any]] = mapped_column(
        JSONB,
        nullable=False,
        default=dict,
        server_default=text("'{}'::jsonb"),
    )
    call_metadata: Mapped[dict[str, Any]] = mapped_column(
        "metadata",
        JSONB,
        nullable=False,
        default=dict,
        server_default=text("'{}'::jsonb"),
    )

    workspace: Mapped[Workspace] = relationship(
        back_populates="calls",
        foreign_keys=[workspace_id],
        overlaps="agent,calls",
    )
    agent: Mapped[Agent] = relationship(
        back_populates="calls",
        primaryjoin="and_(Call.workspace_id == Agent.workspace_id, Call.agent_id == Agent.id)",
        foreign_keys="[Call.workspace_id, Call.agent_id]",
        overlaps="workspace,calls",
    )
    transcript_segments: Mapped[list[TranscriptSegment]] = relationship(
        back_populates="call",
        primaryjoin="and_(Call.workspace_id == TranscriptSegment.workspace_id, Call.id == TranscriptSegment.call_id)",
        foreign_keys="[TranscriptSegment.workspace_id, TranscriptSegment.call_id]",
    )
    evaluation_runs: Mapped[list[EvaluationRun]] = relationship(
        back_populates="call",
        primaryjoin="and_(Call.workspace_id == EvaluationRun.workspace_id, Call.id == EvaluationRun.call_id)",
        foreign_keys="[EvaluationRun.workspace_id, EvaluationRun.call_id]",
    )
    evaluation_jobs: Mapped[list[EvaluationJob]] = relationship(
        back_populates="call",
        primaryjoin="and_(Call.workspace_id == EvaluationJob.workspace_id, Call.id == EvaluationJob.call_id)",
        foreign_keys="[EvaluationJob.workspace_id, EvaluationJob.call_id]",
    )
