"""Pydantic v2 request and response schemas for voice agents."""

from __future__ import annotations

from datetime import datetime
from typing import Any
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.models.enums import AgentStatus


def _strip_optional(value: str | None) -> str | None:
    if value is None:
        return None
    stripped = value.strip()
    return stripped if stripped else None


class AgentCreateRequest(BaseModel):
    """Request payload to register a voice agent in the active workspace."""

    name: str = Field(..., min_length=1, max_length=200)
    external_agent_id: str | None = Field(default=None, max_length=255)
    description: str | None = Field(default=None, max_length=2000)
    environment: str = Field(default="production", min_length=1, max_length=64)
    status: AgentStatus = Field(default=AgentStatus.ACTIVE)
    metadata: dict[str, Any] = Field(default_factory=dict)

    @field_validator("name", "environment", mode="before")
    @classmethod
    def _validate_non_empty_trimmed(cls, value: Any) -> str:
        if not isinstance(value, str):
            raise ValueError("Value must be a string.")
        stripped = value.strip()
        if not stripped:
            raise ValueError("Value cannot be blank.")
        return stripped

    @field_validator("external_agent_id", "description", mode="before")
    @classmethod
    def _normalize_optional_text(cls, value: Any) -> str | None:
        if value is None:
            return None
        if not isinstance(value, str):
            raise ValueError("Value must be a string.")
        return _strip_optional(value)


class AgentResponse(BaseModel):
    """Full voice agent representation."""

    model_config = ConfigDict(from_attributes=True, populate_by_name=True)

    id: UUID
    workspace_id: UUID
    name: str
    external_agent_id: str | None
    description: str | None
    environment: str
    status: str
    metadata: dict[str, Any] = Field(validation_alias="agent_metadata")
    created_at: datetime
    updated_at: datetime


class AgentSummary(BaseModel):
    """Summary voice agent representation for paginated list responses."""

    model_config = ConfigDict(from_attributes=True)

    id: UUID
    workspace_id: UUID
    name: str
    external_agent_id: str | None
    environment: str
    status: str
    created_at: datetime
    updated_at: datetime
