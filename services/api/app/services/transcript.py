"""Business logic for transcript segment appending and retrieval."""

from __future__ import annotations

from uuid import UUID

from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import (
    CallNotFoundError,
    DomainValidationError,
    TranscriptSequenceConflictError,
)
from app.core.logging import get_logger
from app.models.enums import TranscriptStatus
from app.models.transcript import TranscriptSegment
from app.repositories.audit import AuditRepository
from app.repositories.base import extract_constraint_name
from app.repositories.call import CallRepository
from app.repositories.transcript import TranscriptRepository, TranscriptSegmentCreateData
from app.schemas.transcript import TranscriptIngestRequest, TranscriptSegmentCreate

logger = get_logger(__name__)

SEGMENT_DURATION_TOLERANCE_MS = 2000


def validate_segments_against_duration(
    segments: list[TranscriptSegmentCreate],
    *,
    duration_seconds: int | None,
) -> list[TranscriptSegmentCreateData]:
    """Validate segment end offsets against call duration and build repository DTOs."""
    if duration_seconds is not None:
        max_allowed_ms = duration_seconds * 1000 + SEGMENT_DURATION_TOLERANCE_MS
        for seg in segments:
            if seg.end_offset_ms > max_allowed_ms:
                raise DomainValidationError(
                    "Transcript segment end_offset_ms exceeds call duration.",
                    details={
                        "sequence_number": seg.sequence_number,
                        "end_offset_ms": seg.end_offset_ms,
                        "max_allowed_ms": max_allowed_ms,
                    },
                )

    return [
        TranscriptSegmentCreateData(
            sequence_number=seg.sequence_number,
            speaker=seg.speaker.value,
            speaker_label=seg.speaker_label,
            text=seg.text,
            start_offset_ms=seg.start_offset_ms,
            end_offset_ms=seg.end_offset_ms,
            confidence=seg.confidence,
            metadata=seg.metadata,
        )
        for seg in segments
    ]


class TranscriptService:
    """Coordinates transcript validation, atomic append, and audit logging."""

    @staticmethod
    async def append_segments(
        session: AsyncSession,
        *,
        workspace_id: UUID,
        call_id: UUID,
        request: TranscriptIngestRequest,
        request_id: str | None = None,
        ip_address: str | None = None,
    ) -> list[TranscriptSegment]:
        """Append ordered transcript segments atomically without overwriting existing ones."""
        call = await CallRepository.get_by_id(
            session,
            workspace_id=workspace_id,
            call_id=call_id,
        )
        if call is None:
            raise CallNotFoundError()

        segment_inputs = validate_segments_against_duration(
            request.segments,
            duration_seconds=call.duration_seconds,
        )

        requested_seqs = [seg.sequence_number for seg in request.segments]
        conflicts = await TranscriptRepository.existing_sequence_numbers(
            session,
            workspace_id=workspace_id,
            call_id=call_id,
            sequence_numbers=requested_seqs,
        )
        if conflicts:
            raise TranscriptSequenceConflictError(
                conflicting_sequences=sorted(conflicts)
            )

        try:
            created = await TranscriptRepository.create_many(
                session,
                workspace_id=workspace_id,
                call_id=call_id,
                segments=segment_inputs,
            )
            if call.transcript_status in {
                TranscriptStatus.PENDING.value,
                TranscriptStatus.MISSING.value,
            }:
                call.transcript_status = TranscriptStatus.AVAILABLE.value
                await session.flush()

            await AuditRepository.create(
                session,
                workspace_id=workspace_id,
                action="transcript.appended",
                entity_type="call",
                entity_id=call.id,
                call_id=call.id,
                agent_id=call.agent_id,
                request_id=request_id,
                ip_address=ip_address,
                metadata={
                    "added_segments": len(created),
                    "min_sequence": created[0].sequence_number,
                    "max_sequence": created[-1].sequence_number,
                },
            )
            await session.commit()
        except IntegrityError as exc:
            await session.rollback()
            if extract_constraint_name(exc) == "uq_transcript_segments_call_seq":
                raise TranscriptSequenceConflictError() from exc
            raise
        except Exception:
            await session.rollback()
            raise

        logger.info(
            "transcript_appended",
            workspace_id=str(workspace_id),
            call_id=str(call_id),
            added_segments=len(created),
        )
        return created

    @staticmethod
    async def list_transcript(
        session: AsyncSession,
        *,
        workspace_id: UUID,
        call_id: UUID,
        limit: int,
        offset: int,
    ) -> tuple[list[TranscriptSegment], int]:
        """List transcript segments for a workspace-owned call in ascending sequence order."""
        call = await CallRepository.get_by_id(
            session,
            workspace_id=workspace_id,
            call_id=call_id,
        )
        if call is None:
            raise CallNotFoundError()

        return await TranscriptRepository.list_by_call(
            session,
            workspace_id=workspace_id,
            call_id=call_id,
            limit=limit,
            offset=offset,
        )
