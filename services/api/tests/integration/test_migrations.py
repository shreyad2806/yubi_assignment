"""Integration tests for Alembic migrations against PostgreSQL."""

from __future__ import annotations

import os
from pathlib import Path

import pytest
from alembic import command
from alembic.autogenerate import compare_metadata
from alembic.config import Config
from alembic.migration import MigrationContext
from sqlalchemy import text
from sqlalchemy.ext.asyncio import create_async_engine

import app.models  # noqa: F401
from app.db.base import Base

EXPECTED_REVISION = "0aa184a15c02"
EXPECTED_TABLES = {
    "workspaces",
    "users",
    "workspace_memberships",
    "agents",
    "calls",
    "transcript_segments",
    "policies",
    "policy_versions",
    "evaluation_runs",
    "evaluation_run_policies",
    "findings",
    "evidence_spans",
    "evaluation_jobs",
    "audit_events",
}


def _alembic_config() -> Config:
    url = os.getenv("TEST_DATABASE_URL", "").strip()
    if not url:
        pytest.fail("TEST_DATABASE_URL must be set for migration tests.")
    api_dir = Path(__file__).resolve().parents[2]
    cfg = Config(str(api_dir / "alembic.ini"))
    cfg.set_main_option("script_location", str(api_dir / "migrations"))
    cfg.set_main_option("sqlalchemy.url", url)
    return cfg


async def _list_public_tables(database_url: str) -> set[str]:
    engine = create_async_engine(database_url)
    try:
        async with engine.connect() as conn:
            result = await conn.execute(
                text(
                    "SELECT tablename FROM pg_tables "
                    "WHERE schemaname = 'public' AND tablename != 'alembic_version'"
                )
            )
            return {row[0] for row in result.fetchall()}
    finally:
        await engine.dispose()


async def test_alembic_upgrade_downgrade_and_no_autogenerate_drift() -> None:
    """Fresh upgrade, downgrade to base, re-upgrade, and schema diff must all succeed cleanly."""
    cfg = _alembic_config()
    database_url = cfg.get_main_option("sqlalchemy.url")
    assert database_url is not None

    # Ensure clean base first, then upgrade to head.
    command.downgrade(cfg, "base")
    assert await _list_public_tables(database_url) == set()

    command.upgrade(cfg, "head")
    assert await _list_public_tables(database_url) == EXPECTED_TABLES

    # Verify alembic_version points to expected revision.
    engine = create_async_engine(database_url)
    try:
        async with engine.connect() as conn:
            rev = (
                await conn.execute(text("SELECT version_num FROM alembic_version"))
            ).scalar_one()
            assert rev == EXPECTED_REVISION

            # Verify partial queue index and partial unique indexes exist.
            idx_rows = (
                await conn.execute(
                    text(
                        "SELECT indexname, indexdef FROM pg_indexes WHERE schemaname = 'public'"
                    )
                )
            ).fetchall()
            index_map = {row[0]: row[1] for row in idx_rows}
            assert "ix_evaluation_jobs_pending_queue" in index_map
            assert "WHERE" in index_map["ix_evaluation_jobs_pending_queue"]
            assert "uq_calls_workspace_idempotency_key" in index_map
            assert "uq_calls_workspace_external_call_id" in index_map
            assert "uq_agents_workspace_external_agent_id" in index_map

            # Verify Alembic autogenerate detects no unintended schema differences.
            def _compare(sync_conn):
                mc = MigrationContext.configure(
                    sync_conn,
                    opts={"compare_type": True, "compare_server_default": True},
                )
                return compare_metadata(mc, Base.metadata)

            diffs = await conn.run_sync(_compare)
            assert diffs == [], f"Unexpected Alembic schema differences: {diffs}"
    finally:
        await engine.dispose()

    # Verify downgrade reverses cleanly and re-upgrade restores all 14 tables.
    command.downgrade(cfg, "base")
    assert await _list_public_tables(database_url) == set()

    command.upgrade(cfg, "head")
    assert await _list_public_tables(database_url) == EXPECTED_TABLES
