"""Application configuration loaded from environment variables and .env files."""

from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path
from typing import Annotated, Any, Literal

from pydantic import Field, field_validator, model_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict
from sqlalchemy.engine import make_url

VALID_ENVIRONMENTS = frozenset({"development", "staging", "production", "test"})
VALID_LOG_LEVELS = frozenset({"DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"})
VALID_LOG_FORMATS = frozenset({"json", "console"})


def _default_env_files() -> tuple[str, ...]:
    """Return candidate .env paths from repository root and service directory."""
    candidates: list[str] = []
    current_file = Path(__file__).resolve()
    if len(current_file.parents) > 4:
        candidates.append(str(current_file.parents[4] / ".env"))
    candidates.append(".env")
    return tuple(candidates)


class Settings(BaseSettings):
    """Centralized, validated settings for the VoiceGuard API."""

    model_config = SettingsConfigDict(
        env_file=_default_env_files(),
        env_file_encoding="utf-8",
        case_sensitive=True,
        extra="ignore",
    )

    APP_NAME: str = Field(default="VoiceGuard API")
    APP_VERSION: str = Field(default="0.1.0")
    APP_DESCRIPTION: str = Field(
        default="Continuous safety auditing and invariant verification API for autonomous voice agents."
    )
    APP_ENV: Literal["development", "staging", "production", "test"] = Field(
        default="development"
    )
    DEBUG: bool = Field(default=False)
    API_V1_PREFIX: str = Field(default="/api/v1")

    DATABASE_URL: str | None = Field(default=None)
    DB_POOL_SIZE: int = Field(default=10, ge=1, le=100)
    DB_MAX_OVERFLOW: int = Field(default=20, ge=0, le=200)
    DB_POOL_TIMEOUT: int = Field(default=30, ge=1, le=300)
    DB_POOL_PRE_PING: bool = Field(default=True)
    DB_ECHO: bool = Field(default=False)
    RUN_EVALUATION_WORKER: bool = Field(default=False)
    WORKER_POLL_INTERVAL_SECONDS: float = Field(default=1.0, gt=0, le=60)
    WORKER_MAX_ATTEMPTS: int = Field(default=3, ge=1, le=100)
    WORKER_LEASE_SECONDS: int = Field(default=120, ge=5, le=3600)
    WORKER_RETRY_BASE_SECONDS: int = Field(default=10, ge=1, le=3600)
    WORKER_RETRY_MAX_SECONDS: int = Field(default=3600, ge=1, le=86400)

    LOG_LEVEL: str = Field(default="INFO")
    LOG_FORMAT: Literal["json", "console"] | None = Field(default=None)

    CORS_ORIGINS: Annotated[list[str], NoDecode] = Field(
        default_factory=lambda: ["http://localhost:3000"]
    )

    @model_validator(mode="after")
    def _validate_worker_retry_limits(self) -> Settings:
        if self.WORKER_RETRY_MAX_SECONDS < self.WORKER_RETRY_BASE_SECONDS:
            raise ValueError(
                "WORKER_RETRY_MAX_SECONDS must be greater than or equal to "
                "WORKER_RETRY_BASE_SECONDS."
            )
        return self

    @field_validator("APP_ENV", mode="before")
    @classmethod
    def _validate_app_env(cls, value: Any) -> str:
        if not isinstance(value, str):
            raise ValueError("APP_ENV must be a string.")
        normalized = value.strip().lower()
        if normalized not in VALID_ENVIRONMENTS:
            allowed = ", ".join(sorted(VALID_ENVIRONMENTS))
            raise ValueError(f"APP_ENV must be one of: {allowed}.")
        return normalized

    @field_validator("API_V1_PREFIX", mode="before")
    @classmethod
    def _validate_api_prefix(cls, value: Any) -> str:
        if not isinstance(value, str):
            raise ValueError("API_V1_PREFIX must be a string.")
        normalized = value.strip()
        if not normalized.startswith("/"):
            raise ValueError("API_V1_PREFIX must start with '/'.")
        if len(normalized) > 1:
            normalized = normalized.rstrip("/")
        return normalized

    @field_validator("DATABASE_URL", mode="before")
    @classmethod
    def _validate_database_url(cls, value: Any) -> str | None:
        if value is None:
            return None
        if not isinstance(value, str):
            raise ValueError("DATABASE_URL must be a string.")
        normalized = value.strip()
        if not normalized:
            raise ValueError("DATABASE_URL cannot be empty when set.")
        # Render Postgres exposes a standard PostgreSQL connection string.
        # Normalize its scheme for SQLAlchemy's asyncpg driver while keeping
        # the driver choice explicit inside the application.
        if normalized.startswith("postgres://"):
            normalized = "postgresql+asyncpg://" + normalized.removeprefix("postgres://")
        elif normalized.startswith("postgresql://"):
            normalized = "postgresql+asyncpg://" + normalized.removeprefix("postgresql://")
        if not normalized.startswith("postgresql+asyncpg://"):
            raise ValueError(
                "DATABASE_URL must use a PostgreSQL URL supported by asyncpg."
            )
        # Hosted Postgres providers commonly publish libpq parameters.
        # asyncpg uses ssl rather than sslmode and does not accept
        # channel_binding as a connection argument.
        parsed = make_url(normalized)
        query = dict(parsed.query)
        if "sslmode" in query:
            query["ssl"] = query.pop("sslmode")
        query.pop("channel_binding", None)
        return parsed.set(query=query).render_as_string(hide_password=False)

    @field_validator("LOG_LEVEL", mode="before")
    @classmethod
    def _validate_log_level(cls, value: Any) -> str:
        if not isinstance(value, str):
            raise ValueError("LOG_LEVEL must be a string.")
        normalized = value.strip().upper()
        if normalized not in VALID_LOG_LEVELS:
            allowed = ", ".join(sorted(VALID_LOG_LEVELS))
            raise ValueError(f"LOG_LEVEL must be one of: {allowed}.")
        return normalized

    @field_validator("LOG_FORMAT", mode="before")
    @classmethod
    def _validate_log_format(cls, value: Any) -> str | None:
        if value is None:
            return None
        if not isinstance(value, str):
            raise ValueError("LOG_FORMAT must be a string.")
        normalized = value.strip().lower()
        if not normalized:
            return None
        if normalized not in VALID_LOG_FORMATS:
            allowed = ", ".join(sorted(VALID_LOG_FORMATS))
            raise ValueError(f"LOG_FORMAT must be one of: {allowed}.")
        return normalized

    @field_validator("CORS_ORIGINS", mode="before")
    @classmethod
    def _validate_cors_origins(cls, value: Any) -> list[str]:
        if isinstance(value, list):
            return [str(item).strip() for item in value if str(item).strip()]
        if isinstance(value, str):
            raw = value.strip()
            if not raw:
                return []
            if raw.startswith("["):
                parsed = json.loads(raw)
                if not isinstance(parsed, list):
                    raise ValueError("CORS_ORIGINS JSON value must be a list of origins.")
                return [str(item).strip() for item in parsed if str(item).strip()]
            return [origin.strip() for origin in raw.split(",") if origin.strip()]
        raise ValueError("CORS_ORIGINS must be a list or comma-separated string.")

    @property
    def effective_log_format(self) -> Literal["json", "console"]:
        """Resolve log format from explicit override or environment defaults."""
        if self.LOG_FORMAT is not None:
            return self.LOG_FORMAT
        return "json" if self.APP_ENV == "production" else "console"

    def get_database_url(self) -> str:
        """Return configured DATABASE_URL or raise if missing."""
        if not self.DATABASE_URL:
            raise ValueError("DATABASE_URL is not configured.")
        return self.DATABASE_URL


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Return cached application settings instance."""
    return Settings()
