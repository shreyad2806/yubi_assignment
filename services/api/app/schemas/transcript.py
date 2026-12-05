"""Pydantic v2 request and response schemas for call transcript segments."""

from __future__ import annotations

from datetime import datetime
from typing import Any
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from app.models.enums import SpeakerRole
from app.schemas.common import PaginatedResponse


class TranscriptSegmentCreate(BaseModel):
    """Single transcript segment to persist in order for a call."""

    sequence_number: int = Field(..., ge=1)
    speaker: SpeakerRole
    speaker_label: str | None = Field(default=None, max_length=128)
    text: str = Field(..., min_length=1)
    start_offset_ms: int = Field(..., ge=0)
    end_offset_ms: int = Field(..., ge=0)
    confidence: float | None = Field(default=None, ge=0.0, le=1.0)
    metadata: dict[str, Any] = Field(default_factory=dict)

    @field_validator("text", mode="before")
    @classmethod
    def _validate_non_empty_text(cls, value: Any) -> str:
        if not isinstance(value, str):
            raise ValueError("text must be a string.")
        stripped = value.strip()
        if not stripped:
            raise ValueError("text cannot be empty or whitespace.")
        return stripped

    @field_validator("speaker_label", mode="before")
    @classmethod
    def _normalize_speaker_label(cls, value: Any) -> str | None:
        if value is None:
            return None
        if not isinstance(value, str):
            raise ValueError("speaker_label must be a string.")
        stripped = value.strip()
        return stripped if stripped else None

    @model_validator(mode="after")
    def _validate_offsets(self) -> TranscriptSegmentCreate:
        if self.end_offset_ms < self.start_offset_ms:
            raise ValueError("end_offset_ms must be greater than or equal to start_offset_ms.")
        return self


class TranscriptIngestRequest(BaseModel):
    """Batch of ordered transcript segments to append to a call."""

    segments: list[TranscriptSegmentCreate] = Field(..., min_length=1)

    @model_validator(mode="after")
    def _validate_unique_sequences(self) -> TranscriptIngestRequest:
        seen: set[int] = set()
        duplicates: list[int] = []
        for segment in self.segments:
            if segment.sequence_number in seen:
                duplicates.append(segment.sequence_number)
            seen.add(segment.sequence_number)
        if duplicates:
            raise ValueError(
                f"Duplicate sequence_number values in request: {sorted(set(duplicates))}."
            )
        return self


class TranscriptSegmentResponse(BaseModel):
    """Persisted transcript segment representation."""

    model_config = ConfigDict(from_attributes=True, populate_by_name=True)

    id: UUID
    sequence_number: int
    speaker: str
    speaker_label: str | None
    text: str
    start_offset_ms: int | None
    end_offset_ms: int | None
    confidence: float | None
    metadata: dict[str, Any] = Field(validation_alias="segment_metadata")
    created_at: datetime


class TranscriptAppendResponse(BaseModel):
    """Response returned when transcript segments are appended."""

    call_id: UUID
    created_count: int = Field(..., ge=1)
    segments: list[TranscriptSegmentResponse]


class TranscriptListResponse(PaginatedResponse[TranscriptSegmentResponse]):
    """Paginated transcript segment listing scoped to a call."""

    call_id: UUID
