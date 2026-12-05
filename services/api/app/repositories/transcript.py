"""Workspace-scoped repository for transcript segments."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.transcript import TranscriptSegment
from app.repositories.base import execute_paginated


@dataclass(frozen=True, slots=True)
class TranscriptSegmentCreateData:
    """Validated values for creating a transcript segment."""

    sequence_number: int
    speaker: str
    text: str
    start_offset_ms: int
    end_offset_ms: int
    speaker_label: str | None = None
    confidence: float | None = None
    metadata: dict[str, Any] = field(default_factory=dict)


class TranscriptRepository:
    """Data access methods for the transcript_segments table."""

    @staticmethod
    async def create_many(
        session: AsyncSession,
        *,
        workspace_id: UUID,
        call_id: UUID,
        segments: list[TranscriptSegmentCreateData],
    ) -> list[TranscriptSegment]:
        ordered = sorted(segments, key=lambda item: item.sequence_number)
        rows = [
            TranscriptSegment(
                workspace_id=workspace_id,
                call_id=call_id,
                sequence_number=seg.sequence_number,
                speaker=seg.speaker,
                speaker_label=seg.speaker_label,
                text=seg.text,
                start_offset_ms=seg.start_offset_ms,
                end_offset_ms=seg.end_offset_ms,
                confidence=seg.confidence,
                segment_metadata=seg.metadata,
            )
            for seg in ordered
        ]
        session.add_all(rows)
        await session.flush()
        for row in rows:
            await session.refresh(row)
        return rows

    @staticmethod
    async def list_by_call(
        session: AsyncSession,
        *,
        workspace_id: UUID,
        call_id: UUID,
        limit: int,
        offset: int,
    ) -> tuple[list[TranscriptSegment], int]:
        stmt = (
            select(TranscriptSegment)
            .where(
                TranscriptSegment.workspace_id == workspace_id,
                TranscriptSegment.call_id == call_id,
            )
            .order_by(TranscriptSegment.sequence_number.asc(), TranscriptSegment.id.asc())
        )
        return await execute_paginated(session, stmt, limit=limit, offset=offset)

    @staticmethod
    async def count_by_call(
        session: AsyncSession,
        *,
        workspace_id: UUID,
        call_id: UUID,
    ) -> int:
        stmt = select(func.count()).where(
            TranscriptSegment.workspace_id == workspace_id,
            TranscriptSegment.call_id == call_id,
        )
        return int((await session.execute(stmt)).scalar_one())

    @staticmethod
    async def existing_sequence_numbers(
        session: AsyncSession,
        *,
        workspace_id: UUID,
        call_id: UUID,
        sequence_numbers: list[int],
    ) -> set[int]:
        if not sequence_numbers:
            return set()
        stmt = select(TranscriptSegment.sequence_number).where(
            TranscriptSegment.workspace_id == workspace_id,
            TranscriptSegment.call_id == call_id,
            TranscriptSegment.sequence_number.in_(sequence_numbers),
        )
        return set((await session.execute(stmt)).scalars().all())
