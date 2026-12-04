"""TranscriptSegment ORM model."""

from __future__ import annotations

import uuid
from typing import TYPE_CHECKING, Any

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Float,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
    text as sa_text,
)
from sqlalchemy.dialects.postgresql import JSONB, UUID as PG_UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base
from app.models.base import CreatedAtMixin, UUIDPrimaryKeyMixin
from app.models.enums import SpeakerRole, sql_enum_values

if TYPE_CHECKING:
    from app.models.call import Call
    from app.models.finding import EvidenceSpan


class TranscriptSegment(UUIDPrimaryKeyMixin, CreatedAtMixin, Base):
    """Ordered utterance within a voice-agent call transcript."""

    __tablename__ = "transcript_segments"
    __table_args__ = (
        UniqueConstraint(
            "call_id",
            "sequence_number",
            name="uq_transcript_segments_call_seq",
        ),
        UniqueConstraint(
            "workspace_id",
            "id",
            name="uq_transcript_segments_workspace_id_id",
        ),
        UniqueConstraint(
            "workspace_id",
            "call_id",
            "id",
            name="uq_transcript_segments_workspace_call_id",
        ),
        ForeignKeyConstraint(
            ["workspace_id", "call_id"],
            ["calls.workspace_id", "calls.id"],
            name="fk_transcript_segments_workspace_call",
            ondelete="RESTRICT",
        ),
        CheckConstraint("sequence_number >= 0", name="non_negative_sequence_number"),
        CheckConstraint(
            f"speaker IN ({sql_enum_values(SpeakerRole)})",
            name="valid_speaker",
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
            name="valid_offset_order",
        ),
        CheckConstraint(
            "confidence IS NULL OR (confidence >= 0.0 AND confidence <= 1.0)",
            name="valid_confidence",
        ),
        Index("ix_transcript_segments_call_seq", "call_id", "sequence_number"),
        Index("ix_transcript_segments_workspace_call", "workspace_id", "call_id"),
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
    sequence_number: Mapped[int] = mapped_column(Integer, nullable=False)
    speaker: Mapped[str] = mapped_column(String(64), nullable=False)
    speaker_label: Mapped[str | None] = mapped_column(String(128), nullable=True)
    text: Mapped[str] = mapped_column(Text, nullable=False)
    start_offset_ms: Mapped[int | None] = mapped_column(Integer, nullable=True)
    end_offset_ms: Mapped[int | None] = mapped_column(Integer, nullable=True)
    confidence: Mapped[float | None] = mapped_column(Float, nullable=True)
    is_redacted: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        default=False,
        server_default=sa_text("false"),
    )
    segment_metadata: Mapped[dict[str, Any]] = mapped_column(
        "metadata",
        JSONB,
        nullable=False,
        default=dict,
        server_default=sa_text("'{}'::jsonb"),
    )

    call: Mapped[Call] = relationship(
        back_populates="transcript_segments",
        primaryjoin="and_(TranscriptSegment.workspace_id == Call.workspace_id, TranscriptSegment.call_id == Call.id)",
        foreign_keys="[TranscriptSegment.workspace_id, TranscriptSegment.call_id]",
    )
    evidence_spans: Mapped[list[EvidenceSpan]] = relationship(
        back_populates="transcript_segment",
        primaryjoin="and_(TranscriptSegment.workspace_id == EvidenceSpan.workspace_id, TranscriptSegment.call_id == EvidenceSpan.call_id, TranscriptSegment.id == EvidenceSpan.transcript_segment_id)",
        foreign_keys="[EvidenceSpan.workspace_id, EvidenceSpan.call_id, EvidenceSpan.transcript_segment_id]",
        overlaps="finding,evidence_spans",
    )
