"""Domain vocabulary enums aligned with PostgreSQL check constraints."""

from __future__ import annotations

from enum import StrEnum


class WorkspaceStatus(StrEnum):
    ACTIVE = "active"
    SUSPENDED = "suspended"
    ARCHIVED = "archived"


class UserStatus(StrEnum):
    ACTIVE = "active"
    INVITED = "invited"
    DISABLED = "disabled"


class MembershipRole(StrEnum):
    OWNER = "owner"
    ADMIN = "admin"
    ANALYST = "analyst"
    VIEWER = "viewer"


class MembershipStatus(StrEnum):
    ACTIVE = "active"
    INVITED = "invited"
    SUSPENDED = "suspended"


class AgentStatus(StrEnum):
    ACTIVE = "active"
    INACTIVE = "inactive"
    ARCHIVED = "archived"


class CallDirection(StrEnum):
    INBOUND = "inbound"
    OUTBOUND = "outbound"
    WEB = "web"


class CallStatus(StrEnum):
    INGESTED = "ingested"
    EVALUATING = "evaluating"
    EVALUATED = "evaluated"
    FAILED = "failed"
    ARCHIVED = "archived"


class TranscriptStatus(StrEnum):
    PENDING = "pending"
    AVAILABLE = "available"
    MISSING = "missing"
    PARTIAL = "partial"


class SpeakerRole(StrEnum):
    AGENT = "agent"
    CUSTOMER = "customer"
    SYSTEM = "system"
    UNKNOWN = "unknown"


class PolicyStatus(StrEnum):
    DRAFT = "draft"
    ACTIVE = "active"
    DISABLED = "disabled"
    ARCHIVED = "archived"


class Severity(StrEnum):
    CRITICAL = "critical"
    HIGH = "high"
    MEDIUM = "medium"
    LOW = "low"


class EvaluationMode(StrEnum):
    DETERMINISTIC = "deterministic"
    SEMANTIC = "semantic"
    HYBRID = "hybrid"


class EvaluationRunTrigger(StrEnum):
    API = "api"
    MANUAL = "manual"
    BATCH = "batch"
    SCHEDULED = "scheduled"
    REPLAY = "replay"


class EvaluationRunStatus(StrEnum):
    PENDING = "pending"
    RUNNING = "running"
    COMPLETED = "completed"
    PARTIAL = "partial"
    FAILED = "failed"
    CANCELLED = "cancelled"


class EvaluationOverallOutcome(StrEnum):
    PASS = "pass"
    VIOLATION = "violation"
    NEEDS_REVIEW = "needs_review"
    EVALUATION_ERROR = "evaluation_error"


class EvaluationPolicyStatus(StrEnum):
    PENDING = "pending"
    RUNNING = "running"
    COMPLETED = "completed"
    FAILED = "failed"
    SKIPPED = "skipped"


class PolicyOutcome(StrEnum):
    PASS = "pass"
    VIOLATION = "violation"
    NEEDS_REVIEW = "needs_review"
    NOT_APPLICABLE = "not_applicable"
    EVALUATION_ERROR = "evaluation_error"


class FindingSource(StrEnum):
    DETERMINISTIC = "deterministic"
    SEMANTIC = "semantic"
    HUMAN = "human"


class FindingStatus(StrEnum):
    OPEN = "open"
    ACKNOWLEDGED = "acknowledged"
    RESOLVED = "resolved"
    DISMISSED = "dismissed"
    FALSE_POSITIVE = "false_positive"


class EvidenceType(StrEnum):
    SUPPORTING = "supporting"
    CONTRADICTING = "contradicting"
    CONTEXT = "context"


class EvaluationJobStatus(StrEnum):
    PENDING = "pending"
    PROCESSING = "processing"
    COMPLETED = "completed"
    FAILED = "failed"
    CANCELLED = "cancelled"


def sql_enum_values(enum_cls: type[StrEnum]) -> str:
    """Format StrEnum values as a SQL IN (...) literal list."""
    return ", ".join(f"'{member.value}'" for member in enum_cls)
