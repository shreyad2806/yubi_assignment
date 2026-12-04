"""Async SQLAlchemy engine, session factory, and lifecycle management."""

from __future__ import annotations

from collections.abc import AsyncGenerator

from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)

from app.core.config import Settings
from app.core.exceptions import ConfigurationError, DatabaseUnavailableError
from app.core.logging import get_logger

logger = get_logger(__name__)

_engine: AsyncEngine | None = None
_session_factory: async_sessionmaker[AsyncSession] | None = None


def create_db_engine(settings: Settings) -> AsyncEngine:
    """Create an async SQLAlchemy engine from application settings."""
    try:
        database_url = settings.get_database_url()
    except ValueError as exc:
        raise ConfigurationError(str(exc)) from exc

    return create_async_engine(
        database_url,
        pool_size=settings.DB_POOL_SIZE,
        max_overflow=settings.DB_MAX_OVERFLOW,
        pool_timeout=settings.DB_POOL_TIMEOUT,
        pool_pre_ping=settings.DB_POOL_PRE_PING,
        echo=settings.DB_ECHO,
    )


def create_session_factory(engine: AsyncEngine) -> async_sessionmaker[AsyncSession]:
    """Create an async session factory bound to the given engine."""
    return async_sessionmaker(
        bind=engine,
        class_=AsyncSession,
        expire_on_commit=False,
        autoflush=False,
    )


def init_db(settings: Settings) -> AsyncEngine | None:
    """Initialize global async engine and session factory during app startup."""
    global _engine, _session_factory

    if not settings.DATABASE_URL:
        logger.warning("database_url_not_configured")
        _engine = None
        _session_factory = None
        return None

    _engine = create_db_engine(settings)
    _session_factory = create_session_factory(_engine)
    logger.info(
        "database_engine_initialized",
        pool_size=settings.DB_POOL_SIZE,
        max_overflow=settings.DB_MAX_OVERFLOW,
        pool_timeout=settings.DB_POOL_TIMEOUT,
        pool_pre_ping=settings.DB_POOL_PRE_PING,
    )
    return _engine


async def close_db() -> None:
    """Dispose the global async database engine during app shutdown."""
    global _engine, _session_factory

    if _engine is not None:
        await _engine.dispose()
        logger.info("database_engine_disposed")

    _engine = None
    _session_factory = None


def get_engine() -> AsyncEngine | None:
    """Return the initialized async engine, or None if not initialized."""
    return _engine


def get_session_factory() -> async_sessionmaker[AsyncSession] | None:
    """Return the initialized async session factory, or None if not initialized."""
    return _session_factory


async def get_db_session() -> AsyncGenerator[AsyncSession, None]:
    """FastAPI dependency yielding an async SQLAlchemy session and closing it afterward."""
    if _session_factory is None:
        raise DatabaseUnavailableError("Database session factory is not initialized.")

    async with _session_factory() as session:
        try:
            yield session
        except Exception:
            await session.rollback()
            raise
        finally:
            await session.close()
