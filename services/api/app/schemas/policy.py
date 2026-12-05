"""Pydantic v2 request and response schemas for policies and immutable versions."""

from __future__ import annotations

import re
from datetime import datetime
from typing import Any
from uuid import UUID

from pydantic import (
    AliasChoices,
    BaseModel,
    ConfigDict,
    Field,
    field_validator,
    model_validator,
)

from app.models.enums import EvaluationMode, Severity
from app.schemas.common import PaginatedResponse

_SEVERITY_RANK: dict[str, int] = {
    Severity.LOW.value: 1,
    Severity.MEDIUM.value: 2,
    Severity.HIGH.value: 3,
    Severity.CRITICAL.value: 4,
}


def slugify_policy_key(name: str) -> str:
    """Derive a stable policy_key slug from a human-readable policy name."""
    slug = re.sub(r"[^a-z0-9]+", "-", name.strip().lower()).strip("-")
    return slug[:128]


def _infer_from_rules(
    rules: dict[str, Any],
) -> tuple[Severity | None, EvaluationMode | None]:
    if "invariants" not in rules:
        return None, None

    invariants = rules["invariants"]
    if not isinstance(invariants, list):
        raise ValueError("rules.invariants must be a list.")
    if not invariants:
        return None, None

    severities: list[Severity] = []
    modes: set[str] = set()
    valid_modes = {
        EvaluationMode.DETERMINISTIC.value,
        EvaluationMode.SEMANTIC.value,
        EvaluationMode.HYBRID.value,
    }
    for idx, item in enumerate(invariants):
        if not isinstance(item, dict):
            raise ValueError(f"rules.invariants[{idx}] must be an object.")
        if not item:
            raise ValueError(f"rules.invariants[{idx}] must not be empty.")

        if "severity" in item and item["severity"] is not None:
            raw_sev = item["severity"]
            if not isinstance(raw_sev, str):
                raise ValueError(f"rules.invariants[{idx}].severity must be a string.")
            try:
                severities.append(Severity(raw_sev.strip().lower()))
            except ValueError as exc:
                raise ValueError(
                    f"rules.invariants[{idx}].severity '{raw_sev}' is invalid."
                ) from exc

        raw_mode = item.get("type") if "type" in item else item.get("evaluation_mode")
        if raw_mode is not None:
            if not isinstance(raw_mode, str):
                raise ValueError(f"rules.invariants[{idx}].type must be a string.")
            normalized_mode = raw_mode.strip().lower()
            if normalized_mode not in valid_modes:
                raise ValueError(
                    f"rules.invariants[{idx}].type '{raw_mode}' is invalid."
                )
            modes.add(normalized_mode)

    inferred_severity = (
        max(severities, key=lambda s: _SEVERITY_RANK[s.value]) if severities else None
    )
    inferred_mode: EvaluationMode | None = None
    if len(modes) == 1:
        inferred_mode = EvaluationMode(next(iter(modes)))
    elif len(modes) > 1:
        inferred_mode = EvaluationMode.HYBRID

    return inferred_severity, inferred_mode


class PolicyVersionCreateInput(BaseModel):
    """Input payload for publishing an immutable policy version."""

    rules: dict[str, Any] = Field(
        ...,
        validation_alias=AliasChoices("rules", "rule_definition"),
    )
    severity: Severity | None = None
    evaluation_mode: EvaluationMode | None = None
    version_label: str | None = Field(default=None, max_length=64)
    change_summary: str | None = Field(default=None, max_length=1000)
    rationale: str | None = Field(default=None, max_length=2000)

    @field_validator("version_label", "change_summary", "rationale", mode="before")
    @classmethod
    def _normalize_optional_text(cls, value: Any) -> str | None:
        if value is None:
            return None
        if not isinstance(value, str):
            raise ValueError("Value must be a string.")
        stripped = value.strip()
        return stripped if stripped else None

    @model_validator(mode="after")
    def _resolve_severity_and_mode(self) -> PolicyVersionCreateInput:
        inferred_sev, inferred_mode = _infer_from_rules(self.rules)
        if self.severity is None:
            self.severity = inferred_sev
        if self.evaluation_mode is None:
            self.evaluation_mode = inferred_mode

        if self.severity is None:
            raise ValueError(
                "severity is required (either top-level or on at least one rule invariant)."
            )
        if self.evaluation_mode is None:
            raise ValueError(
                "evaluation_mode is required (either top-level or via invariant type)."
            )
        return self


class PolicyCreateRequest(BaseModel):
    """Request payload to create a policy and its immutable version 1."""

    name: str = Field(..., min_length=1, max_length=200)
    policy_key: str | None = Field(default=None, max_length=128)
    category: str = Field(..., min_length=1, max_length=64)
    description: str | None = Field(default=None, max_length=2000)
    initial_version: PolicyVersionCreateInput

    @field_validator("name", "category", mode="before")
    @classmethod
    def _validate_required_trimmed(cls, value: Any) -> str:
        if not isinstance(value, str):
            raise ValueError("Value must be a string.")
        stripped = value.strip()
        if not stripped:
            raise ValueError("Value cannot be blank.")
        return stripped

    @field_validator("policy_key", "description", mode="before")
    @classmethod
    def _normalize_optional_text(cls, value: Any) -> str | None:
        if value is None:
            return None
        if not isinstance(value, str):
            raise ValueError("Value must be a string.")
        stripped = value.strip()
        return stripped if stripped else None

    @model_validator(mode="after")
    def _ensure_policy_key(self) -> PolicyCreateRequest:
        if not self.policy_key:
            derived = slugify_policy_key(self.name)
            if not derived:
                raise ValueError("policy_key could not be derived from name.")
            self.policy_key = derived
        return self


class PolicyArchiveRequest(BaseModel):
    """Optional request payload when archiving a policy."""

    reason: str | None = Field(default=None, max_length=1000)

    @field_validator("reason", mode="before")
    @classmethod
    def _normalize_reason(cls, value: Any) -> str | None:
        if value is None:
            return None
        if not isinstance(value, str):
            raise ValueError("reason must be a string.")
        stripped = value.strip()
        return stripped if stripped else None


class PolicyVersionResponse(BaseModel):
    """Immutable policy version representation."""

    model_config = ConfigDict(from_attributes=True, populate_by_name=True)

    id: UUID
    policy_id: UUID
    version_number: int
    version_label: str | None
    severity: str
    evaluation_mode: str
    rules: dict[str, Any] = Field(validation_alias="rule_definition")
    change_summary: str | None
    rationale: str | None
    content_hash: str
    is_published: bool
    created_at: datetime


class PolicyResponse(BaseModel):
    """Policy detail representation including current version summary."""

    model_config = ConfigDict(from_attributes=True)

    id: UUID
    workspace_id: UUID
    policy_key: str
    name: str
    description: str | None
    category: str
    status: str
    current_version: PolicyVersionResponse | None
    created_at: datetime
    updated_at: datetime


class PolicySummary(BaseModel):
    """Policy summary representation for paginated list responses."""

    model_config = ConfigDict(from_attributes=True)

    id: UUID
    policy_key: str
    name: str
    description: str | None
    category: str
    status: str
    current_version_number: int | None
    created_at: datetime
    updated_at: datetime


class PolicyVersionListResponse(PaginatedResponse[PolicyVersionResponse]):
    """Paginated immutable policy version history."""

    policy_id: UUID
