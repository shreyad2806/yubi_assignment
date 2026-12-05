"""Pydantic v2 request and response schemas for call ingestion and retrieval."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any, Literal
from uuid import UUID

from pydantic import (
    AliasChoices,
    AwareDatetime,
    BaseModel,
    ConfigDict,
    Field,
    field_validator,
    model_validator,
)

from app.models.enums import CallDirection, CallStatus
from app.schemas.transcript import TranscriptIngestRequest

DURATION_TOLERANCE_SECONDS = 2.0


class CallIngestRequest(BaseModel):
    """Request payload for idempotent call and optional transcript ingestion."""

    agent_id: UUID
    external_call_id: str | None = Field(default=None, max_length=255)
    started_at: AwareDatetime
    ended_at: AwareDatetime | None = None
    duration_seconds: int | None = Field(default=None, ge=0)
    direction: CallDirection = Field(default=CallDirection.INBOUND)
    channel: str | None = Field(default=None, max_length=64)
    status: CallStatus = Field(default=CallStatus.INGESTED)
    customer_ref: str | None = Field(
        default=None,
        max_length=255,
        validation_alias=AliasChoices("customer_ref", "customer_reference"),
    )
    metadata: dict[str, Any] = Field(default_factory=dict)
    transcript: TranscriptIngestRequest | None = None

    @field_validator("external_call_id", "channel", "customer_ref", mode="before")
    @classmethod
    def _normalize_optional_string(cls, value: Any) -> str | None:
        if value is None:
            return None
        if not isinstance(value, str):
            raise ValueError("Value must be a string.")
        stripped = value.strip()
        return stripped if stripped else None

    @field_validator("status")
    @classmethod
    def _disallow_evaluated_status_on_ingestion(cls, value: CallStatus) -> CallStatus:
        if value != CallStatus.INGESTED:
            raise ValueError(
                "Newly ingested calls must use status 'ingested' and cannot be pre-marked as evaluated."
            )
        return value

    @model_validator(mode="after")
    def _validate_timestamps_and_duration(self) -> CallIngestRequest:
        self.started_at = self.started_at.astimezone(UTC)
        if self.ended_at is not None:
            self.ended_at = self.ended_at.astimezone(UTC)
            if self.ended_at < self.started_at:
                raise ValueError("ended_at must be greater than or equal to started_at.")
            if self.duration_seconds is not None:
                elapsed_seconds = (self.ended_at - self.started_at).total_seconds()
                if abs(elapsed_seconds - self.duration_seconds) > DURATION_TOLERANCE_SECONDS:
                    raise ValueError(
                        "duration_seconds is inconsistent with started_at and ended_at "
                        f"(allowed tolerance: {int(DURATION_TOLERANCE_SECONDS)}s)."
                    )
        return self


class CallResponse(BaseModel):
    """Full call detail representation."""

    model_config = ConfigDict(from_attributes=True, populate_by_name=True)

    id: UUID
    workspace_id: UUID
    agent_id: UUID
    external_call_id: str | None
    started_at: datetime
    ended_at: datetime | None
    duration_seconds: int | None
    direction: str
    channel: str | None
    status: str
    transcript_status: str
    customer_ref: str | None
    metadata: dict[str, Any] = Field(validation_alias="call_metadata")
    created_at: datetime
    updated_at: datetime


class CallSummary(BaseModel):
    """Call summary representation for paginated list responses."""

    model_config = ConfigDict(from_attributes=True)

    id: UUID
    agent_id: UUID
    external_call_id: str | None
    started_at: datetime
    ended_at: datetime | None
    duration_seconds: int | None
    direction: str
    channel: str | None
    status: str
    transcript_status: str
    customer_ref: str | None
    created_at: datetime


class CallIngestionMeta(BaseModel):
    """Ingestion outcome metadata without fabricating evaluation verdicts."""

    status: Literal["accepted", "replayed"]
    transcript_segments_created: int = Field(
        ...,
        ge=0,
        description="Transcript segment count created by the original ingestion request.",
    )
    current_transcript_segments: int = Field(
        ...,
        ge=0,
        description="Current total transcript segment count for the call.",
    )
    evaluation_job_id: UUID
    evaluation_status: Literal["queued"] = "queued"


class CallIngestResponse(BaseModel):
    """Response returned by POST /api/v1/calls."""

    call: CallResponse
    ingestion: CallIngestionMeta
