"""Unit tests for health, readiness, response contracts, and logging redaction."""

from __future__ import annotations

from unittest.mock import AsyncMock

import pytest
from fastapi.testclient import TestClient

from app.core.config import Settings
from app.core.logging import REDACTED, redact_sensitive_data, sanitize_string
from app.db.health import DatabaseHealthStatus, check_database_health
from app.db.session import get_engine
from app.main import create_app
from app.schemas.common import ErrorResponse, WelcomeResponse
from app.schemas.health import HealthResponse, ReadinessResponse


def test_root_endpoint_returns_welcome_metadata(unit_settings: Settings) -> None:
    """GET / should return service metadata and documentation links."""
    app = create_app(unit_settings)
    with TestClient(app) as client:
        response = client.get("/")

    assert response.status_code == 200
    parsed = WelcomeResponse.model_validate(response.json())
    assert parsed.service == "VoiceGuard API"
    assert parsed.version == "0.1.0"
    assert parsed.docs_url == "/docs"
    assert parsed.openapi_url == "/openapi.json"


@pytest.mark.parametrize("path", ["/health", "/api/v1/health"])
def test_health_endpoint_without_database(
    path: str, unit_settings: Settings
) -> None:
    """GET /health should return HTTP 200 without requiring a database connection."""
    app = create_app(unit_settings)
    with TestClient(app) as client:
        response = client.get(path)

    assert response.status_code == 200
    parsed = HealthResponse.model_validate(response.json())
    assert parsed.status == "healthy"
    assert parsed.service == "VoiceGuard API"
    assert parsed.version == "0.1.0"


@pytest.mark.parametrize("path", ["/ready", "/api/v1/ready"])
def test_readiness_endpoint_when_database_connected(
    path: str, unit_settings: Settings, monkeypatch: pytest.MonkeyPatch
) -> None:
    """GET /ready should return HTTP 200 when PostgreSQL health check passes."""
    monkeypatch.setattr(
        "app.api.v1.health.check_database_health",
        AsyncMock(return_value=DatabaseHealthStatus(connected=True)),
    )

    app = create_app(unit_settings)
    with TestClient(app) as client:
        response = client.get(path)

    assert response.status_code == 200
    parsed = ReadinessResponse.model_validate(response.json())
    assert parsed.status == "ready"
    assert parsed.checks.database.status == "connected"
    assert response.json() == {
        "status": "ready",
        "checks": {"database": {"status": "connected"}},
    }


@pytest.mark.parametrize("path", ["/ready", "/api/v1/ready"])
def test_readiness_endpoint_when_database_unavailable(
    path: str, unit_settings: Settings
) -> None:
    """GET /ready should return HTTP 503 and never expose credentials when DB is down."""
    app = create_app(unit_settings)
    app.dependency_overrides[get_engine] = lambda: None

    with TestClient(app) as client:
        response = client.get(path)

    assert response.status_code == 503
    parsed = ReadinessResponse.model_validate(response.json())
    assert parsed.status == "not_ready"
    assert parsed.checks.database.status == "disconnected"
    assert "postgresql" not in response.text.lower()


async def test_check_database_health_logs_and_masks_failure() -> None:
    """Database errors must not be swallowed or leak credentials in status detail."""

    class BrokenEngine:
        def connect(self) -> object:
            raise OSError(
                "Connection failed for postgresql+asyncpg://admin:supersecret@db:5432/voiceguard"
            )

    result = await check_database_health(BrokenEngine())  # type: ignore[arg-type]

    assert result.connected is False
    assert result.detail == "Database connectivity check failed."
    assert "supersecret" not in (result.detail or "")


def test_not_found_uses_standard_error_contract(unit_settings: Settings) -> None:
    """HTTP errors should use the standardized ErrorResponse schema."""
    app = create_app(unit_settings)
    with TestClient(app) as client:
        response = client.get("/nonexistent-route")

    assert response.status_code == 404
    parsed = ErrorResponse.model_validate(response.json())
    assert parsed.status == "error"
    assert parsed.error.code == "http_404"


def test_docs_and_openapi_available(unit_settings: Settings) -> None:
    """Swagger UI and OpenAPI JSON endpoints should be enabled."""
    app = create_app(unit_settings)
    with TestClient(app) as client:
        docs_response = client.get("/docs")
        openapi_response = client.get("/openapi.json")

    assert docs_response.status_code == 200
    assert openapi_response.status_code == 200
    assert openapi_response.json()["info"]["title"] == "VoiceGuard API"


def test_logging_redacts_credentials_and_secrets() -> None:
    """Structured log redaction should scrub passwords, tokens, and DSNs."""
    raw_dsn = "postgresql+asyncpg://voiceguard:mysecretpw@db:5432/voiceguard"
    assert sanitize_string(raw_dsn) == (
        f"postgresql+asyncpg://voiceguard:{REDACTED}@db:5432/voiceguard"
    )

    event = redact_sensitive_data(
        None,
        "info",
        {
            "event": f"connecting to {raw_dsn}",
            "database_url": raw_dsn,
            "api_key": "sk-secret-value",
            "nested": {"password": "pw", "safe": "ok"},
        },
    )

    assert "mysecretpw" not in str(event)
    assert event["database_url"] == REDACTED
    assert event["api_key"] == REDACTED
    assert event["nested"] == {"password": REDACTED, "safe": "ok"}
