"""EvaluationJob ORM model for queued evaluation work."""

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
    Text,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB, UUID as PG_UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base
from app.models.base import TimestampMixin, UUIDPrimaryKeyMixin, utc_now
from app.models.enums import EvaluationJobStatus, sql_enum_values

if TYPE_CHECKING:
    from app.models.call import Call
    from app.models.evaluation import EvaluationRun


class EvaluationJob(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """PostgreSQL-backed evaluation job queue record."""

    __tablename__ = "evaluation_jobs"
    __table_args__ = (
        ForeignKeyConstraint(
            ["workspace_id", "call_id"],
            ["calls.workspace_id", "calls.id"],
            name="fk_evaluation_jobs_workspace_call",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["workspace_id", "call_id", "evaluation_run_id"],
            [
                "evaluation_runs.workspace_id",
                "evaluation_runs.call_id",
                "evaluation_runs.id",
            ],
            name="fk_evaluation_jobs_workspace_call_run",
            ondelete="RESTRICT",
        ),
        CheckConstraint(
            f"status IN ({sql_enum_values(EvaluationJobStatus)})",
            name="valid_status",
        ),
        CheckConstraint("attempts >= 0", name="non_negative_attempts"),
        CheckConstraint("max_attempts >= 1", name="positive_max_attempts"),
        CheckConstraint("attempts <= max_attempts", name="attempts_within_max"),
        Index(
            "uq_evaluation_jobs_active_call",
            "workspace_id",
            "call_id",
            unique=True,
            postgresql_where=text("status IN ('pending', 'processing')"),
        ),
        Index(
            "ix_evaluation_jobs_pending_queue",
            text("priority DESC"),
            "available_at",
            postgresql_where=text("status = 'pending'"),
        ),
        Index("ix_evaluation_jobs_workspace_call", "workspace_id", "call_id"),
        Index("ix_evaluation_jobs_workspace_status", "workspace_id", "status"),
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
    evaluation_run_id: Mapped[uuid.UUID | None] = mapped_column(
        PG_UUID(as_uuid=True),
        nullable=True,
    )
    status: Mapped[str] = mapped_column(
        String(32),
        nullable=False,
        default=EvaluationJobStatus.PENDING.value,
        server_default=text(f"'{EvaluationJobStatus.PENDING.value}'"),
    )
    priority: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        default=100,
        server_default=text("100"),
    )
    attempts: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        default=0,
        server_default=text("0"),
    )
    max_attempts: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        default=3,
        server_default=text("3"),
    )
    available_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=utc_now,
        server_default=func.now(),
    )
    locked_by: Mapped[str | None] = mapped_column(String(255), nullable=True)
    locked_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )
    last_error: Mapped[str | None] = mapped_column(Text, nullable=True)
    payload: Mapped[dict[str, Any]] = mapped_column(
        JSONB,
        nullable=False,
        default=dict,
        server_default=text("'{}'::jsonb"),
    )

    call: Mapped[Call] = relationship(
        back_populates="evaluation_jobs",
        primaryjoin="and_(EvaluationJob.workspace_id == Call.workspace_id, EvaluationJob.call_id == Call.id)",
        foreign_keys="[EvaluationJob.workspace_id, EvaluationJob.call_id]",
    )
    evaluation_run: Mapped[EvaluationRun | None] = relationship(
        primaryjoin="and_(EvaluationJob.workspace_id == EvaluationRun.workspace_id, EvaluationJob.call_id == EvaluationRun.call_id, EvaluationJob.evaluation_run_id == EvaluationRun.id)",
        foreign_keys="[EvaluationJob.workspace_id, EvaluationJob.call_id, EvaluationJob.evaluation_run_id]",
        overlaps="call,evaluation_jobs",
    )
