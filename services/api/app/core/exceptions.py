"""Centralized domain exceptions and FastAPI exception handlers."""

from __future__ import annotations

from typing import Any

from fastapi import FastAPI, Request, status
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

from app.core.logging import get_logger, sanitize_string
from app.schemas.common import ErrorDetail, ErrorResponse

logger = get_logger(__name__)


class AppException(Exception):
    """Base application exception mapped to a structured JSON error response."""

    def __init__(
        self,
        message: str,
        *,
        status_code: int = status.HTTP_500_INTERNAL_SERVER_ERROR,
        code: str = "application_error",
        details: Any | None = None,
    ) -> None:
        super().__init__(message)
        self.message = message
        self.status_code = status_code
        self.code = code
        self.details = details


class ConfigurationError(AppException):
    """Raised when required application configuration is invalid or missing."""

    def __init__(self, message: str, *, details: Any | None = None) -> None:
        super().__init__(
            message,
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            code="configuration_error",
            details=details,
        )


class DatabaseUnavailableError(AppException):
    """Raised when the database cannot be reached or is not initialized."""

    def __init__(
        self,
        message: str = "Database is unavailable.",
        *,
        details: Any | None = None,
    ) -> None:
        super().__init__(
            message,
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            code="database_unavailable",
            details=details,
        )


class WorkspaceContextRequiredError(AppException):
    """Raised when the X-Workspace-ID header is missing or empty."""

    def __init__(self) -> None:
        super().__init__(
            "X-Workspace-ID header is required.",
            status_code=status.HTTP_400_BAD_REQUEST,
            code="WORKSPACE_CONTEXT_REQUIRED",
        )


class InvalidWorkspaceIdError(AppException):
    """Raised when X-Workspace-ID is not a valid UUID."""

    def __init__(self) -> None:
        super().__init__(
            "X-Workspace-ID must be a valid UUID.",
            status_code=status.HTTP_400_BAD_REQUEST,
            code="INVALID_WORKSPACE_ID",
        )


class WorkspaceNotFoundError(AppException):
    """Raised when the referenced workspace does not exist."""

    def __init__(self) -> None:
        super().__init__(
            "The requested workspace was not found.",
            status_code=status.HTTP_404_NOT_FOUND,
            code="WORKSPACE_NOT_FOUND",
        )


class WorkspaceInactiveError(AppException):
    """Raised when the referenced workspace is not active."""

    def __init__(self) -> None:
        super().__init__(
            "The requested workspace is inactive.",
            status_code=status.HTTP_403_FORBIDDEN,
            code="WORKSPACE_INACTIVE",
        )


class DomainValidationError(AppException):
    """Raised when business or domain input invariants fail validation."""

    def __init__(
        self,
        message: str = "The request could not be processed.",
        *,
        details: Any | None = None,
    ) -> None:
        super().__init__(
            message,
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            code="VALIDATION_ERROR",
            details=details,
        )


class AgentNotFoundError(AppException):
    """Raised when an agent is missing or belongs to another workspace."""

    def __init__(self) -> None:
        super().__init__(
            "The requested agent was not found.",
            status_code=status.HTTP_404_NOT_FOUND,
            code="AGENT_NOT_FOUND",
        )


class AgentExternalIdConflictError(AppException):
    """Raised when external_agent_id already exists within the workspace."""

    def __init__(self) -> None:
        super().__init__(
            "An agent with this external_agent_id already exists in the workspace.",
            status_code=status.HTTP_409_CONFLICT,
            code="AGENT_EXTERNAL_ID_CONFLICT",
        )


class CallNotFoundError(AppException):
    """Raised when a call is missing or belongs to another workspace."""

    def __init__(self) -> None:
        super().__init__(
            "The requested call was not found.",
            status_code=status.HTTP_404_NOT_FOUND,
            code="CALL_NOT_FOUND",
        )


class IdempotencyKeyReusedError(AppException):
    """Raised when an Idempotency-Key is reused with a different payload."""

    def __init__(self) -> None:
        super().__init__(
            "The Idempotency-Key has already been used with a different request payload.",
            status_code=status.HTTP_409_CONFLICT,
            code="IDEMPOTENCY_KEY_REUSED",
        )


class ExternalCallIdConflictError(AppException):
    """Raised when external_call_id collides with materially different call data."""

    def __init__(self) -> None:
        super().__init__(
            "A call with this external_call_id already exists with different attributes.",
            status_code=status.HTTP_409_CONFLICT,
            code="EXTERNAL_CALL_ID_CONFLICT",
        )


class TranscriptSequenceConflictError(AppException):
    """Raised when appending transcript segments collides with existing sequence numbers."""

    def __init__(self, *, conflicting_sequences: list[int] | None = None) -> None:
        details = (
            {"conflicting_sequence_numbers": conflicting_sequences}
            if conflicting_sequences
            else None
        )
        super().__init__(
            "One or more transcript sequence numbers already exist for this call.",
            status_code=status.HTTP_409_CONFLICT,
            code="TRANSCRIPT_SEQUENCE_CONFLICT",
            details=details,
        )


class PolicyNotFoundError(AppException):
    """Raised when a policy is missing or belongs to another workspace."""

    def __init__(self) -> None:
        super().__init__(
            "The requested policy was not found.",
            status_code=status.HTTP_404_NOT_FOUND,
            code="POLICY_NOT_FOUND",
        )


class PolicyKeyConflictError(AppException):
    """Raised when policy_key already exists within the workspace."""

    def __init__(self) -> None:
        super().__init__(
            "A policy with this policy_key already exists in the workspace.",
            status_code=status.HTTP_409_CONFLICT,
            code="POLICY_KEY_CONFLICT",
        )


class PolicyVersionConflictError(AppException):
    """Raised when concurrent policy version publishing collides on version number."""

    def __init__(self) -> None:
        super().__init__(
            "A conflicting policy version number was published concurrently.",
            status_code=status.HTTP_409_CONFLICT,
            code="POLICY_VERSION_CONFLICT",
        )


class InvalidPolicyTransitionError(AppException):
    """Raised when a policy lifecycle transition is invalid."""

    def __init__(self, message: str) -> None:
        super().__init__(
            message,
            status_code=status.HTTP_409_CONFLICT,
            code="INVALID_POLICY_TRANSITION",
        )


def _build_error_response(
    *,
    status_code: int,
    code: str,
    message: str,
    details: Any | None = None,
) -> JSONResponse:
    payload = ErrorResponse(
        error=ErrorDetail(
            code=code,
            message=sanitize_string(message),
            details=details,
        )
    )
    return JSONResponse(
        status_code=status_code,
        content=payload.model_dump(),
    )


def _sanitize_validation_errors(errors: Any) -> list[dict[str, Any]]:
    sanitized: list[dict[str, Any]] = []
    for err in errors:
        loc = [str(part) for part in err.get("loc", ())]
        sanitized.append(
            {
                "loc": loc,
                "message": sanitize_string(str(err.get("msg", "Invalid value."))),
                "type": str(err.get("type", "value_error")),
            }
        )
    return sanitized


def register_exception_handlers(app: FastAPI) -> None:
    """Register centralized exception handlers on the FastAPI application."""

    @app.exception_handler(AppException)
    async def handle_app_exception(
        request: Request, exc: AppException
    ) -> JSONResponse:
        logger.warning(
            "application_exception",
            path=request.url.path,
            method=request.method,
            status_code=exc.status_code,
            code=exc.code,
            error=sanitize_string(exc.message),
        )
        return _build_error_response(
            status_code=exc.status_code,
            code=exc.code,
            message=exc.message,
            details=exc.details,
        )

    @app.exception_handler(RequestValidationError)
    async def handle_validation_exception(
        request: Request, exc: RequestValidationError
    ) -> JSONResponse:
        sanitized_details = _sanitize_validation_errors(exc.errors())
        logger.info(
            "request_validation_failed",
            path=request.url.path,
            method=request.method,
            error_count=len(sanitized_details),
        )
        return _build_error_response(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            code="VALIDATION_ERROR",
            message="The request could not be processed.",
            details={"errors": sanitized_details},
        )

    @app.exception_handler(StarletteHTTPException)
    async def handle_http_exception(
        request: Request, exc: StarletteHTTPException
    ) -> JSONResponse:
        logger.info(
            "http_exception",
            path=request.url.path,
            method=request.method,
            status_code=exc.status_code,
        )
        message = exc.detail if isinstance(exc.detail, str) else "HTTP request failed."
        return _build_error_response(
            status_code=exc.status_code,
            code=f"http_{exc.status_code}",
            message=message,
        )

    @app.exception_handler(Exception)
    async def handle_unexpected_exception(
        request: Request, exc: Exception
    ) -> JSONResponse:
        logger.exception(
            "unhandled_exception",
            path=request.url.path,
            method=request.method,
            error_type=type(exc).__name__,
            exc_info=exc,
        )
        return _build_error_response(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            code="internal_server_error",
            message="An unexpected internal error occurred.",
        )
