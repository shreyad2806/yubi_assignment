"""Unit tests for SQLAlchemy 2.x domain model registration and metadata."""

from __future__ import annotations

from sqlalchemy.orm import configure_mappers

import app.models  # noqa: F401
from app.db.base import Base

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


def test_all_14_domain_tables_registered_in_metadata() -> None:
    """Base.metadata must contain all 14 VoiceGuard domain tables."""
    configure_mappers()
    assert set(Base.metadata.tables.keys()) == EXPECTED_TABLES


def test_every_tenant_owned_table_carries_workspace_id() -> None:
    """Every workspace-scoped table must have a non-nullable workspace_id column."""
    tenant_tables = EXPECTED_TABLES - {"workspaces", "users"}
    for table_name in tenant_tables:
        table = Base.metadata.tables[table_name]
        assert "workspace_id" in table.c, f"{table_name} missing workspace_id"
        assert table.c.workspace_id.nullable is False, (
            f"{table_name}.workspace_id must be NOT NULL"
        )


def test_all_tables_have_uuid_primary_keys() -> None:
    """All 14 tables must use UUID primary keys named id."""
    for table_name in EXPECTED_TABLES:
        table = Base.metadata.tables[table_name]
        pk_cols = [col.name for col in table.primary_key.columns]
        assert pk_cols == ["id"], f"{table_name} primary key must be ['id']"
        assert table.c.id.type.__class__.__name__ == "UUID"


def test_evaluation_run_overall_outcome_excludes_not_applicable() -> None:
    """evaluation_runs.overall_outcome check constraint must exclude not_applicable."""
    table = Base.metadata.tables["evaluation_runs"]
    outcome_checks = [
        c for c in table.constraints if c.name == "ck_evaluation_runs_valid_overall_outcome"
    ]
    assert len(outcome_checks) == 1
    sql_text = str(outcome_checks[0].sqltext)
    assert "not_applicable" not in sql_text
    for expected in ("pass", "violation", "needs_review", "evaluation_error"):
        assert expected in sql_text
