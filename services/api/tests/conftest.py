"""Shared pytest fixtures for unit and integration tests."""

from __future__ import annotations

from collections.abc import Generator

import pytest

from app.core.config import Settings, get_settings


@pytest.fixture(autouse=True)
def clear_settings_cache() -> Generator[None, None, None]:
    """Reset cached Settings between tests for isolation."""
    get_settings.cache_clear()
    yield
    get_settings.cache_clear()


@pytest.fixture
def unit_settings() -> Settings:
    """Isolated Settings instance for unit tests (no .env file, no real DB)."""
    return Settings(
        _env_file=None,
        APP_NAME="VoiceGuard API",
        APP_VERSION="0.1.0",
        APP_ENV="test",
        DEBUG=False,
        API_V1_PREFIX="/api/v1",
        DATABASE_URL=None,
        LOG_LEVEL="INFO",
        LOG_FORMAT="json",
        CORS_ORIGINS=["http://localhost:3000"],
    )
