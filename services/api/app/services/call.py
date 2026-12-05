"""Business logic for atomic, idempotent call ingestion and retrieval."""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from datetime import UTC, datetime
from uuid import UUID

from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import (
    AgentNotFoundError,
    AppException,
    CallNotFoundError,
    DomainValidationError,
    ExternalCallIdConflictError,
    IdempotencyKeyReusedError,
)
from app.core.logging import get_logger
from app.models.call import Call
from app.models.enums import CallStatus, TranscriptStatus
from app.repositories.agent import AgentRepository
from app.repositories.audit import AuditRepository
from app.repositories.base import extract_constraint_name
from app.repositories.call import CallCreateData, CallRepository
from app.repositories.evaluation_job import EvaluationJobRepository
from app.repositories.transcript import TranscriptRepository, TranscriptSegmentCreateData
from app.schemas.call import CallIngestRequest

logger = get_logger(__name__)

SEGMENT_DURATION_TOLERANCE_MS = 2000


@dataclass(frozen=True, slots=True)
class CallIngestResult:
    """Result returned by CallIngestionService.ingest_call."""

    call: Call
    is_replay: bool
    transcript_segments_created: int
    evaluation_job_id: UUID


def _compute_call_fingerprint(request: CallIngestRequest) -> str:
    """Compute a deterministic SHA-256 digest of the canonical call ingestion payload."""
    segments_payload = None
    if request.transcript is not None:
        ordered = sorted(request.transcript.segments, key=lambda s: s.sequence_number)
        segments_payload = [
            {
                "sequence_number": seg.sequence_number,
                "speaker": seg.speaker.value,
                "speaker_label": seg.speaker_label,
                "text": seg.text,
                "start_offset_ms": seg.start_offset_ms,
                "end_offset_ms": seg.end_offset_ms,
                "confidence": seg.confidence,
                "metadata": seg.metadata,
            }
            for seg in ordered
        ]

    canonical = {
        "agent_id": str(request.agent_id),
        "external_call_id": request.external_call_id,
        "started_at": request.started_at.astimezone(UTC).isoformat(),
        "ended_at": request.ended_at.astimezone(UTC).isoformat()
        if request.ended_at is not None
        else None,
        "duration_seconds": request.duration_seconds,
        "direction": request.direction.value,
        "channel": request.channel,
        "status": request.status.value,
        "customer_ref": request.customer_ref,
        "metadata": request.metadata,
        "transcript": segments_payload,
    }
    encoded = json.dumps(
        canonical,
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False,
    ).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


def _validate_segments_against_duration(
    request: CallIngestRequest,
) -> list[TranscriptSegmentCreateData]:
    if request.transcript is None:
        return []

    if request.duration_seconds is not None:
        max_allowed_ms = request.duration_seconds * 1000 + SEGMENT_DURATION_TOLERANCE_MS
        for seg in request.transcript.segments:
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
        for seg in request.transcript.segments
    ]


async def _resolve_existing_call_replay(
    session: AsyncSession,
    *,
    workspace_id: UUID,
    existing_call: Call,
    fingerprint: str,
    conflict_error: AppException,
) -> CallIngestResult:
    if existing_call.request_fingerprint != fingerprint:
        raise conflict_error

    segment_count = await TranscriptRepository.count_by_call(
        session,
        workspace_id=workspace_id,
        call_id=existing_call.id,
    )
    job = await EvaluationJobRepository.get_latest_for_call(
        session,
        workspace_id=workspace_id,
        call_id=existing_call.id,
    )
    if job is None:
        raise RuntimeError(
            f"Existing call {existing_call.id} is missing its queued evaluation job."
        )

    logger.info(
        "call_ingestion_replayed",
        workspace_id=str(workspace_id),
        call_id=str(existing_call.id),
        evaluation_job_id=str(job.id),
    )
    return CallIngestResult(
        call=existing_call,
        is_replay=True,
        transcript_segments_created=segment_count,
        evaluation_job_id=job.id,
    )


class CallIngestionService:
    """Coordinates atomic call ingestion, transcript persistence, audit, and job queuing."""

    @staticmethod
    async def ingest_call(
        session: AsyncSession,
        *,
        workspace_id: UUID,
        request: CallIngestRequest,
        idempotency_key: str | None = None,
        request_id: str | None = None,
        ip_address: str | None = None,
    ) -> CallIngestResult:
        """Ingest a call atomically without running evaluation or creating findings."""
        normalized_key = (
            idempotency_key.strip()
            if idempotency_key is not None and idempotency_key.strip()
            else None
        )
        if normalized_key is not None and len(normalized_key) > 255:
            raise DomainValidationError(
                "Idempotency-Key header cannot exceed 255 characters."
            )

        agent = await AgentRepository.get_by_id(
            session,
            workspace_id=workspace_id,
            agent_id=request.agent_id,
        )
        if agent is None:
            raise AgentNotFoundError()

        segment_inputs = _validate_segments_against_duration(request)
        fingerprint = _compute_call_fingerprint(request)

        if normalized_key is not None:
            existing_by_key = await CallRepository.get_by_idempotency_key(
                session,
                workspace_id=workspace_id,
                idempotency_key=normalized_key,
            )
            if existing_by_key is not None:
                return await _resolve_existing_call_replay(
                    session,
                    workspace_id=workspace_id,
                    existing_call=existing_by_key,
                    fingerprint=fingerprint,
                    conflict_error=IdempotencyKeyReusedError(),
                )

        if request.external_call_id is not None:
            existing_by_ext = await CallRepository.get_by_external_id(
                session,
                workspace_id=workspace_id,
                external_call_id=request.external_call_id,
            )
            if existing_by_ext is not None:
                return await _resolve_existing_call_replay(
                    session,
                    workspace_id=workspace_id,
                    existing_call=existing_by_ext,
                    fingerprint=fingerprint,
                    conflict_error=ExternalCallIdConflictError(),
                )

        transcript_status = (
            TranscriptStatus.AVAILABLE.value
            if segment_inputs
            else TranscriptStatus.PENDING.value
        )
        call_values = CallCreateData(
            agent_id=request.agent_id,
            external_call_id=request.external_call_id,
            idempotency_key=normalized_key,
            request_fingerprint=fingerprint,
            started_at=request.started_at,
            ended_at=request.ended_at,
            duration_seconds=request.duration_seconds,
            direction=request.direction.value,
            channel=request.channel,
            customer_ref=request.customer_ref,
            status=CallStatus.INGESTED.value,
            transcript_status=transcript_status,
            metadata=request.metadata,
        )

        try:
            call = await CallRepository.create(
                session,
                workspace_id=workspace_id,
                values=call_values,
            )
            segments_created = 0
            if segment_inputs:
                created_segments = await TranscriptRepository.create_many(
                    session,
                    workspace_id=workspace_id,
                    call_id=call.id,
                    segments=segment_inputs,
                )
                segments_created = len(created_segments)

            job = await EvaluationJobRepository.create_for_call(
                session,
                workspace_id=workspace_id,
                call_id=call.id,
                payload={"trigger": "ingestion"},
            )
            await AuditRepository.create(
                session,
                workspace_id=workspace_id,
                action="call.ingested",
                entity_type="call",
                entity_id=call.id,
                call_id=call.id,
                agent_id=call.agent_id,
                request_id=request_id,
                ip_address=ip_address,
                metadata={
                    "external_call_id": call.external_call_id,
                    "direction": call.direction,
                    "channel": call.channel,
                    "transcript_status": call.transcript_status,
                    "transcript_segments_created": segments_created,
                    "evaluation_job_id": str(job.id),
                },
            )
            await session.commit()
        except IntegrityError as exc:
            await session.rollback()
            constraint = extract_constraint_name(exc)
            if constraint == "uq_calls_workspace_idempotency_key" and normalized_key is not None:
                existing_by_key = await CallRepository.get_by_idempotency_key(
                    session,
                    workspace_id=workspace_id,
                    idempotency_key=normalized_key,
                )
                if existing_by_key is not None:
                    return await _resolve_existing_call_replay(
                        session,
                        workspace_id=workspace_id,
                        existing_call=existing_by_key,
                        fingerprint=fingerprint,
                        conflict_error=IdempotencyKeyReusedError(),
                    )
            if (
                constraint == "uq_calls_workspace_external_call_id"
                and request.external_call_id is not None
            ):
                existing_by_ext = await CallRepository.get_by_external_id(
                    session,
                    workspace_id=workspace_id,
                    external_call_id=request.external_call_id,
                )
                if existing_by_ext is not None:
                    return await _resolve_existing_call_replay(
                        session,
                        workspace_id=workspace_id,
                        existing_call=existing_by_ext,
                        fingerprint=fingerprint,
                        conflict_error=ExternalCallIdConflictError(),
                    )
            raise
        except Exception:
            await session.rollback()
            raise

        logger.info(
            "call_ingested",
            workspace_id=str(workspace_id),
            call_id=str(call.id),
            agent_id=str(call.agent_id),
            segments_created=segments_created,
            evaluation_job_id=str(job.id),
        )
        return CallIngestResult(
            call=call,
            is_replay=False,
            transcript_segments_created=segments_created,
            evaluation_job_id=job.id,
        )

    @staticmethod
    async def list_calls(
        session: AsyncSession,
        *,
        workspace_id: UUID,
        limit: int,
        offset: int,
        agent_id: UUID | None = None,
        status: str | None = None,
        direction: str | None = None,
        started_from: datetime | None = None,
        started_to: datetime | None = None,
        search: str | None = None,
    ) -> tuple[list[Call], int]:
        """List calls within the active workspace with validated date range."""
        if (
            started_from is not None
            and started_to is not None
            and started_from > started_to
        ):
            raise DomainValidationError(
                "started_from must be earlier than or equal to started_to."
            )
        return await CallRepository.list(
            session,
            workspace_id=workspace_id,
            limit=limit,
            offset=offset,
            agent_id=agent_id,
            status=status,
            direction=direction,
            started_from=started_from,
            started_to=started_to,
            search=search,
        )

    @staticmethod
    async def get_call(
        session: AsyncSession,
        *,
        workspace_id: UUID,
        call_id: UUID,
    ) -> Call:
        """Retrieve a call scoped to the active workspace."""
        call = await CallRepository.get_by_id(
            session,
            workspace_id=workspace_id,
            call_id=call_id,
        )
        if call is None:
            raise CallNotFoundError()
        return call
