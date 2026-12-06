"""Unit tests for environment-based configuration loading and validation."""

from __future__ import annotations

from pathlib import Path

import pytest
from pydantic import ValidationError

from app.core.config import Settings


def test_default_settings_without_env_file(monkeypatch: pytest.MonkeyPatch) -> None:
    """Settings should provide safe development defaults without requiring credentials."""
    for key in (
        "APP_NAME",
        "APP_ENV",
        "DEBUG",
        "API_V1_PREFIX",
        "DATABASE_URL",
        "DB_POOL_SIZE",
        "DB_MAX_OVERFLOW",
        "DB_POOL_TIMEOUT",
        "LOG_LEVEL",
        "LOG_FORMAT",
        "CORS_ORIGINS",
        "RUN_EVALUATION_WORKER",
        "WORKER_POLL_INTERVAL_SECONDS",
    ):
        monkeypatch.delenv(key, raising=False)

    settings = Settings(_env_file=None)

    assert settings.APP_NAME == "VoiceGuard API"
    assert settings.APP_ENV == "development"
    assert settings.DEBUG is False
    assert settings.API_V1_PREFIX == "/api/v1"
    assert settings.DATABASE_URL is None
    assert settings.DB_POOL_SIZE == 10
    assert settings.DB_MAX_OVERFLOW == 20
    assert settings.DB_POOL_TIMEOUT == 30
    assert settings.RUN_EVALUATION_WORKER is False
    assert settings.WORKER_POLL_INTERVAL_SECONDS == 1.0
    assert settings.LOG_LEVEL == "INFO"
    assert settings.effective_log_format == "console"
    assert settings.CORS_ORIGINS == ["http://localhost:3000"]


def test_settings_from_environment_variables(monkeypatch: pytest.MonkeyPatch) -> None:
    """Environment variables should override defaults and normalize values."""
    monkeypatch.setenv("APP_NAME", "VoiceGuard Test API")
    monkeypatch.setenv("APP_ENV", "PRODUCTION")
    monkeypatch.setenv("DEBUG", "false")
    monkeypatch.setenv("API_V1_PREFIX", "/api/v1/")
    monkeypatch.setenv(
        "DATABASE_URL",
        "postgresql+asyncpg://testuser:testpass@db.internal:5432/voiceguard_test",
    )
    monkeypatch.setenv("DB_POOL_SIZE", "5")
    monkeypatch.setenv("DB_MAX_OVERFLOW", "10")
    monkeypatch.setenv("DB_POOL_TIMEOUT", "15")
    monkeypatch.setenv("LOG_LEVEL", "debug")
    monkeypatch.setenv("CORS_ORIGINS", "http://localhost:3000, https://console.example.com")

    settings = Settings(_env_file=None)

    assert settings.APP_NAME == "VoiceGuard Test API"
    assert settings.APP_ENV == "production"
    assert settings.API_V1_PREFIX == "/api/v1"
    assert settings.DB_POOL_SIZE == 5
    assert settings.DB_MAX_OVERFLOW == 10
    assert settings.DB_POOL_TIMEOUT == 15
    assert settings.LOG_LEVEL == "DEBUG"
    assert settings.effective_log_format == "json"
    assert settings.CORS_ORIGINS == [
        "http://localhost:3000",
        "https://console.example.com",
    ]


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        (
            "postgres://user:pass@db.internal:5432/voiceguard",
            "postgresql+asyncpg://user:pass@db.internal:5432/voiceguard",
        ),
        (
            "postgresql://user:pass@db.internal:5432/voiceguard",
            "postgresql+asyncpg://user:pass@db.internal:5432/voiceguard",
        ),
    ],
)
def test_render_postgres_urls_are_normalized_for_asyncpg(
    value: str, expected: str
) -> None:
    settings = Settings(_env_file=None, DATABASE_URL=value)
    assert settings.DATABASE_URL == expected


def test_cors_origins_json_array_parsing(monkeypatch: pytest.MonkeyPatch) -> None:
    """CORS_ORIGINS should accept JSON-encoded lists as well as comma-separated strings."""
    monkeypatch.setenv(
        "CORS_ORIGINS", '["http://localhost:3000", "http://127.0.0.1:3000"]'
    )
    settings = Settings(_env_file=None)
    assert settings.CORS_ORIGINS == [
        "http://localhost:3000",
        "http://127.0.0.1:3000",
    ]


def test_env_file_loading(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Settings should load configuration from a .env file."""
    monkeypatch.delenv("APP_NAME", raising=False)
    monkeypatch.delenv("LOG_FORMAT", raising=False)
    env_file = tmp_path / ".env"
    env_file.write_text(
        "APP_NAME=VoiceGuard From File\n"
        "APP_ENV=staging\n"
        "LOG_FORMAT=json\n"
        "DB_POOL_SIZE=4\n",
        encoding="utf-8",
    )

    settings = Settings(_env_file=env_file)

    assert settings.APP_NAME == "VoiceGuard From File"
    assert settings.APP_ENV == "staging"
    assert settings.effective_log_format == "json"
    assert settings.DB_POOL_SIZE == 4


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("APP_ENV", "invalid_env"),
        ("LOG_LEVEL", "VERBOSE"),
        ("LOG_FORMAT", "xml"),
        ("API_V1_PREFIX", "api/v1"),
        ("DATABASE_URL", "postgresql+psycopg://user:pass@localhost:5432/db"),
        ("DATABASE_URL", "   "),
        ("DB_POOL_SIZE", 0),
        ("WORKER_MAX_ATTEMPTS", 0),
        ("WORKER_LEASE_SECONDS", 0),
    ],
)
def test_invalid_settings_raise_validation_error(
    field: str, value: object
) -> None:
    """Invalid configuration values should fail validation immediately."""
    with pytest.raises(ValidationError):
        Settings(_env_file=None, **{field: value})


def test_get_database_url_requires_value() -> None:
    """get_database_url should raise when DATABASE_URL is not configured."""
    settings = Settings(_env_file=None, DATABASE_URL=None)
    with pytest.raises(ValueError, match="DATABASE_URL"):
        settings.get_database_url()


def test_worker_retry_max_must_not_be_less_than_base() -> None:
    with pytest.raises(ValidationError, match="WORKER_RETRY_MAX_SECONDS"):
        Settings(
            _env_file=None,
            WORKER_RETRY_BASE_SECONDS=20,
            WORKER_RETRY_MAX_SECONDS=10,
        )


def test_neon_postgres_url_is_normalized_for_asyncpg() -> None:
    settings = Settings(
        _env_file=None,
        DATABASE_URL=(
            "postgresql://user:pass@ep-example.neon.tech/voiceguard"
            "?sslmode=require&channel_binding=require"
        ),
    )
    assert settings.DATABASE_URL == (
        "postgresql+asyncpg://user:pass@ep-example.neon.tech/voiceguard?ssl=require"
    )


def test_embedded_worker_settings_can_be_enabled() -> None:
    settings = Settings(
        _env_file=None,
        RUN_EVALUATION_WORKER=True,
        WORKER_POLL_INTERVAL_SECONDS=2.5,
    )
    assert settings.RUN_EVALUATION_WORKER is True
    assert settings.WORKER_POLL_INTERVAL_SECONDS == 2.5


def test_worker_poll_interval_must_be_positive() -> None:
    with pytest.raises(ValidationError, match="WORKER_POLL_INTERVAL_SECONDS"):
        Settings(_env_file=None, WORKER_POLL_INTERVAL_SECONDS=0)
