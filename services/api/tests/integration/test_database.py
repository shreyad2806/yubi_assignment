"""Integration tests for async PostgreSQL connectivity, sessions, lifespan, and Alembic."""

from __future__ import annotations

import os
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from httpx import ASGITransport, AsyncClient
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings
from app.db.health import check_database_health
from app.db.session import (
    close_db,
    create_db_engine,
    get_db_session,
    get_engine,
    init_db,
)
from app.main import create_app


def _get_test_database_url() -> str:
    url = os.getenv("TEST_DATABASE_URL", "").strip()
    if not url:
        pytest.fail(
            "TEST_DATABASE_URL environment variable must be set to an isolated PostgreSQL "
            "test database (e.g. postgresql+asyncpg://user:pass@localhost:5432/voiceguard_test)."
        )
    return url


@pytest.fixture
def integration_settings() -> Settings:
    """Create isolated Settings bound to the dedicated test database."""
    return Settings(
        _env_file=None,
        APP_NAME="VoiceGuard API",
        APP_VERSION="0.1.0",
        APP_ENV="test",
        DEBUG=False,
        API_V1_PREFIX="/api/v1",
        DATABASE_URL=_get_test_database_url(),
        DB_POOL_SIZE=2,
        DB_MAX_OVERFLOW=2,
        DB_POOL_TIMEOUT=10,
        LOG_LEVEL="INFO",
        LOG_FORMAT="json",
        CORS_ORIGINS=["http://localhost:3000"],
    )


async def test_database_connectivity_select_one(
    integration_settings: Settings,
) -> None:
    """Async SQLAlchemy engine should connect to PostgreSQL and execute SELECT 1."""
    engine = create_db_engine(integration_settings)
    try:
        health = await check_database_health(engine)
        assert health.connected is True
        assert health.detail is None

        async with engine.connect() as conn:
            result = await conn.execute(text("SELECT 1"))
            assert result.scalar_one() == 1
    finally:
        await engine.dispose()


async def test_async_session_creation_and_cleanup(
    integration_settings: Settings,
) -> None:
    """get_db_session should yield a usable AsyncSession and close it afterward."""
    init_db(integration_settings)
    try:
        session_gen = get_db_session()
        session = await anext(session_gen)
        assert isinstance(session, AsyncSession)

        result = await session.execute(text("SELECT 1"))
        assert result.scalar_one() == 1

        with pytest.raises(StopAsyncIteration):
            await anext(session_gen)

        assert session.in_transaction() is False
    finally:
        await close_db()


async def test_application_lifespan_and_readiness_endpoint(
    integration_settings: Settings,
) -> None:
    """Application startup should initialize DB, /ready should return 200, shutdown should dispose."""
    app = create_app(integration_settings)

    assert get_engine() is None

    async with app.router.lifespan_context(app):
        assert get_engine() is not None
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://testserver") as client:
            health_resp = await client.get("/health")
            ready_resp = await client.get("/ready")
            v1_ready_resp = await client.get("/api/v1/ready")

        assert health_resp.status_code == 200
        assert ready_resp.status_code == 200
        assert ready_resp.json() == {
            "status": "ready",
            "checks": {"database": {"status": "connected"}},
        }
        assert v1_ready_resp.status_code == 200

    assert get_engine() is None


def test_alembic_upgrade_head_succeeds(
    integration_settings: Settings,
) -> None:
    """Alembic upgrade head should execute cleanly even with no domain tables yet."""
    api_dir = Path(__file__).resolve().parents[2]
    alembic_cfg = Config(str(api_dir / "alembic.ini"))
    alembic_cfg.set_main_option("script_location", str(api_dir / "migrations"))
    alembic_cfg.set_main_option(
        "sqlalchemy.url", integration_settings.get_database_url()
    )

    command.upgrade(alembic_cfg, "head")
    command.current(alembic_cfg)
