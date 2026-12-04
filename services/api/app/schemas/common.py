"""Shared API response and error schemas."""

from __future__ import annotations

from typing import Any, Generic, Literal, TypeVar

from pydantic import BaseModel, ConfigDict, Field

T = TypeVar("T")


class ErrorDetail(BaseModel):
    """Structured error payload returned for failed requests."""

    code: str = Field(..., description="Machine-readable error code.")
    message: str = Field(..., description="Human-readable error description.")
    details: Any | None = Field(
        default=None,
        description="Optional structured context about the error.",
    )


class ErrorResponse(BaseModel):
    """Standardized error envelope."""

    status: Literal["error"] = "error"
    error: ErrorDetail


class APIResponse(BaseModel, Generic[T]):
    """Standardized success response envelope."""

    model_config = ConfigDict(from_attributes=True)

    status: Literal["ok"] = "ok"
    data: T


class WelcomeResponse(BaseModel):
    """Root API metadata response."""

    service: str
    version: str
    status: str
    environment: str
    docs_url: str
    openapi_url: str
