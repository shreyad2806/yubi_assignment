"""End-to-end PostgreSQL integration tests for Stage 3 APIs, isolation, idempotency, and atomicity."""

from __future__ import annotations

import asyncio
import os
import uuid
from collections.abc import AsyncIterator
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from httpx import ASGITransport, AsyncClient
from sqlalchemy import event, func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine

from app.core.config import Settings
from app.core.exceptions import PolicyVersionConflictError
from app.main import create_app
from app.models import (
    Agent,
    AuditEvent,
    Call,
    EvaluationJob,
    EvaluationRun,
    Finding,
    Policy,
    PolicyVersion,
    TranscriptSegment,
    Workspace,
)
from app.repositories.audit import AuditRepository
from app.repositories.policy import PolicyRepository
from app.repositories.transcript import TranscriptRepository, TranscriptSegmentCreateData
from app.schemas.policy import PolicyVersionCreateInput
from app.services.policy import PolicyService


def _get_test_database_url() -> str:
    url = os.getenv("TEST_DATABASE_URL", "").strip()
    if not url:
        pytest.fail("TEST_DATABASE_URL must be set for Stage 3 integration tests.")
    return url


@pytest.fixture(scope="module", autouse=True)
def _migrate_test_db() -> None:
    api_dir = Path(__file__).resolve().parents[2]
    cfg = Config(str(api_dir / "alembic.ini"))
    cfg.set_main_option("script_location", str(api_dir / "migrations"))
    cfg.set_main_option("sqlalchemy.url", _get_test_database_url())
    command.upgrade(cfg, "head")


@pytest.fixture
async def api_env() -> AsyncIterator[dict[str, object]]:
    """Spin up FastAPI app lifespan + isolated test workspaces."""
    db_url = _get_test_database_url()
    settings = Settings(
        _env_file=None,
        APP_NAME="VoiceGuard API",
        APP_VERSION="0.1.0",
        APP_ENV="test",
        DEBUG=False,
        API_V1_PREFIX="/api/v1",
        DATABASE_URL=db_url,
        DB_POOL_SIZE=5,
        DB_MAX_OVERFLOW=5,
        DB_POOL_TIMEOUT=15,
        LOG_LEVEL="WARNING",
        LOG_FORMAT="json",
        CORS_ORIGINS=["http://localhost:3000"],
    )
    app = create_app(settings)

    engine = create_async_engine(db_url)
    async with engine.begin() as conn:
        ws_a_id = uuid.uuid4()
        ws_b_id = uuid.uuid4()
        ws_inactive_id = uuid.uuid4()
        await conn.execute(
            Workspace.__table__.insert(),
            [
                {
                    "id": ws_a_id,
                    "name": "Workspace A",
                    "slug": f"ws-a-{ws_a_id.hex[:8]}",
                    "status": "active",
                    "settings": {},
                },
                {
                    "id": ws_b_id,
                    "name": "Workspace B",
                    "slug": f"ws-b-{ws_b_id.hex[:8]}",
                    "status": "active",
                    "settings": {},
                },
                {
                    "id": ws_inactive_id,
                    "name": "Inactive Workspace",
                    "slug": f"ws-inact-{ws_inactive_id.hex[:8]}",
                    "status": "suspended",
                    "settings": {},
                },
            ],
        )

    async with app.router.lifespan_context(app):
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://testserver") as client:
            yield {
                "app": app,
                "client": client,
                "engine": engine,
                "ws_a": ws_a_id,
                "ws_b": ws_b_id,
                "ws_inactive": ws_inactive_id,
            }

    await engine.dispose()


def _headers(workspace_id: uuid.UUID, **extra: str) -> dict[str, str]:
    result = {"X-Workspace-ID": str(workspace_id)}
    result.update(extra)
    return result


async def test_workspace_context_validation(api_env: dict[str, object]) -> None:
    """Validate missing, malformed, nonexistent, and inactive workspace headers."""
    client: AsyncClient = api_env["client"]  # type: ignore[assignment]
    ws_inactive: uuid.UUID = api_env["ws_inactive"]  # type: ignore[assignment]

    r_missing = await client.get("/api/v1/agents")
    assert r_missing.status_code == 400
    assert r_missing.json()["error"]["code"] == "WORKSPACE_CONTEXT_REQUIRED"

    r_invalid = await client.get(
        "/api/v1/agents", headers={"X-Workspace-ID": "not-a-uuid"}
    )
    assert r_invalid.status_code == 400
    assert r_invalid.json()["error"]["code"] == "INVALID_WORKSPACE_ID"

    r_not_found = await client.get(
        "/api/v1/agents", headers={"X-Workspace-ID": str(uuid.uuid4())}
    )
    assert r_not_found.status_code == 404
    assert r_not_found.json()["error"]["code"] == "WORKSPACE_NOT_FOUND"

    r_inactive = await client.get(
        "/api/v1/agents", headers={"X-Workspace-ID": str(ws_inactive)}
    )
    assert r_inactive.status_code == 403
    assert r_inactive.json()["error"]["code"] == "WORKSPACE_INACTIVE"


async def test_agent_creation_conflicts_search_pagination_and_isolation(
    api_env: dict[str, object],
) -> None:
    """Agents enforce workspace header scoping, external ID uniqueness, and pagination."""
    client: AsyncClient = api_env["client"]  # type: ignore[assignment]
    ws_a: uuid.UUID = api_env["ws_a"]  # type: ignore[assignment]
    ws_b: uuid.UUID = api_env["ws_b"]  # type: ignore[assignment]

    # Body workspace_id must be ignored in favor of header
    r1 = await client.post(
        "/api/v1/agents",
        headers=_headers(ws_a),
        json={
            "workspace_id": str(ws_b),
            "name": "Support Agent Alpha",
            "external_agent_id": "support-v1",
            "description": "Primary support bot",
            "metadata": {"team": "support"},
        },
    )
    assert r1.status_code == 201
    data1 = r1.json()
    assert data1["workspace_id"] == str(ws_a)
    assert data1["external_agent_id"] == "support-v1"
    assert data1["metadata"] == {"team": "support"}

    # Duplicate external_agent_id in same workspace -> 409
    r_dup = await client.post(
        "/api/v1/agents",
        headers=_headers(ws_a),
        json={"name": "Duplicate", "external_agent_id": "support-v1"},
    )
    assert r_dup.status_code == 409
    assert r_dup.json()["error"]["code"] == "AGENT_EXTERNAL_ID_CONFLICT"

    # Same external_agent_id allowed in workspace B
    r_b = await client.post(
        "/api/v1/agents",
        headers=_headers(ws_b),
        json={"name": "Workspace B Agent", "external_agent_id": "support-v1"},
    )
    assert r_b.status_code == 201
    assert r_b.json()["workspace_id"] == str(ws_b)

    # Extra agent in ws_a for pagination & search
    r2 = await client.post(
        "/api/v1/agents",
        headers=_headers(ws_a),
        json={"name": "Billing Bot", "external_agent_id": "billing-v1"},
    )
    assert r2.status_code == 201

    r_list = await client.get(
        "/api/v1/agents?limit=1&offset=0", headers=_headers(ws_a)
    )
    assert r_list.status_code == 200
    body = r_list.json()
    assert len(body["items"]) == 1
    assert body["pagination"]["total"] == 2
    assert body["pagination"]["has_more"] is True

    r_search = await client.get(
        "/api/v1/agents?search=billing", headers=_headers(ws_a)
    )
    assert r_search.status_code == 200
    assert r_search.json()["pagination"]["total"] == 1
    assert r_search.json()["items"][0]["name"] == "Billing Bot"

    # Invalid blank name -> normalized VALIDATION_ERROR
    r_bad = await client.post(
        "/api/v1/agents",
        headers=_headers(ws_a),
        json={"name": "   "},
    )
    assert r_bad.status_code == 422
    assert r_bad.json()["error"]["code"] == "VALIDATION_ERROR"


async def test_call_ingestion_idempotency_concurrency_and_retrieval(
    api_env: dict[str, object],
) -> None:
    """Verify atomic call + transcript + job + audit ingestion, idempotency, and retrieval."""
    client: AsyncClient = api_env["client"]  # type: ignore[assignment]
    engine = api_env["engine"]
    ws_a: uuid.UUID = api_env["ws_a"]  # type: ignore[assignment]
    ws_b: uuid.UUID = api_env["ws_b"]  # type: ignore[assignment]

    agent_a = (
        await client.post(
            "/api/v1/agents",
            headers=_headers(ws_a),
            json={"name": "Calls Agent A"},
        )
    ).json()
    agent_b = (
        await client.post(
            "/api/v1/agents",
            headers=_headers(ws_b),
            json={"name": "Calls Agent B"},
        )
    ).json()

    start_ts = datetime(2026, 12, 5, 9, 30, 0, tzinfo=UTC)
    end_ts = start_ts + timedelta(seconds=10)

    # Cross-workspace agent rejected with 404
    r_cross_agent = await client.post(
        "/api/v1/calls",
        headers=_headers(ws_a),
        json={
            "agent_id": agent_b["id"],
            "started_at": start_ts.isoformat(),
            "direction": "inbound",
        },
    )
    assert r_cross_agent.status_code == 404
    assert r_cross_agent.json()["error"]["code"] == "AGENT_NOT_FOUND"

    # Invalid transcript beyond call duration rolls back ENTIRE ingestion
    r_bad_tx = await client.post(
        "/api/v1/calls",
        headers=_headers(ws_a),
        json={
            "agent_id": agent_a["id"],
            "external_call_id": "should-rollback-call",
            "started_at": start_ts.isoformat(),
            "ended_at": end_ts.isoformat(),
            "duration_seconds": 10,
            "direction": "inbound",
            "transcript": {
                "segments": [
                    {
                        "sequence_number": 1,
                        "speaker": "customer",
                        "text": "Too late segment",
                        "start_offset_ms": 0,
                        "end_offset_ms": 50000,
                    }
                ]
            },
        },
    )
    assert r_bad_tx.status_code == 422

    async with AsyncSession(engine) as session:
        rolled_back = (
            await session.execute(
                select(Call).where(Call.external_call_id == "should-rollback-call")
            )
        ).scalar_one_or_none()
        assert rolled_back is None

    # Valid call without transcript
    r_no_tx = await client.post(
        "/api/v1/calls",
        headers=_headers(ws_a),
        json={
            "agent_id": agent_a["id"],
            "external_call_id": "call-no-tx",
            "started_at": (start_ts - timedelta(hours=1)).isoformat(),
            "direction": "outbound",
            "channel": "voice",
            "customer_ref": "cust-99",
        },
    )
    assert r_no_tx.status_code == 201
    no_tx_body = r_no_tx.json()
    assert no_tx_body["call"]["status"] == "ingested"
    assert no_tx_body["call"]["transcript_status"] == "pending"
    assert no_tx_body["ingestion"]["status"] == "accepted"
    assert no_tx_body["ingestion"]["transcript_segments_created"] == 0
    assert no_tx_body["ingestion"]["evaluation_status"] == "queued"

    # Valid call WITH transcript + Idempotency-Key
    call_payload = {
        "agent_id": agent_a["id"],
        "external_call_id": "provider-call-123",
        "started_at": start_ts.isoformat(),
        "ended_at": end_ts.isoformat(),
        "duration_seconds": 10,
        "direction": "inbound",
        "channel": "voice",
        "customer_ref": "cust-1001",
        "metadata": {"source": "synthetic"},
        "transcript": {
            "segments": [
                {
                    "sequence_number": 1,
                    "speaker": "customer",
                    "text": "I need help with my account.",
                    "start_offset_ms": 0,
                    "end_offset_ms": 2400,
                    "metadata": {},
                },
                {
                    "sequence_number": 2,
                    "speaker": "agent",
                    "text": "I can help you with that.",
                    "start_offset_ms": 2500,
                    "end_offset_ms": 4300,
                    "metadata": {},
                },
            ]
        },
    }
    r_call = await client.post(
        "/api/v1/calls",
        headers=_headers(ws_a, **{"Idempotency-Key": "idem-key-1"}),
        json=call_payload,
    )
    assert r_call.status_code == 201
    created_body = r_call.json()
    call_id = created_body["call"]["id"]
    job_id = created_body["ingestion"]["evaluation_job_id"]
    assert created_body["call"]["status"] == "ingested"
    assert created_body["call"]["transcript_status"] == "available"
    assert created_body["ingestion"]["transcript_segments_created"] == 2
    assert created_body["ingestion"]["evaluation_status"] == "queued"

    # Idempotent replay with same Idempotency-Key & payload -> 200 OK, no duplicates
    r_replay = await client.post(
        "/api/v1/calls",
        headers=_headers(ws_a, **{"Idempotency-Key": "idem-key-1"}),
        json=call_payload,
    )
    assert r_replay.status_code == 200
    replay_body = r_replay.json()
    assert replay_body["call"]["id"] == call_id
    assert replay_body["ingestion"]["status"] == "replayed"
    assert replay_body["ingestion"]["evaluation_job_id"] == job_id
    assert replay_body["ingestion"]["transcript_segments_created"] == 2

    # Replay via external_call_id alone -> 200 OK
    r_ext_replay = await client.post(
        "/api/v1/calls",
        headers=_headers(ws_a),
        json=call_payload,
    )
    assert r_ext_replay.status_code == 200
    assert r_ext_replay.json()["call"]["id"] == call_id

    # Reusing same Idempotency-Key with different payload -> 409
    different_payload = dict(call_payload, customer_ref="cust-modified")
    r_idem_conflict = await client.post(
        "/api/v1/calls",
        headers=_headers(ws_a, **{"Idempotency-Key": "idem-key-1"}),
        json=different_payload,
    )
    assert r_idem_conflict.status_code == 409
    assert r_idem_conflict.json()["error"]["code"] == "IDEMPOTENCY_KEY_REUSED"

    # Reusing same external_call_id with different payload -> 409
    r_ext_conflict = await client.post(
        "/api/v1/calls",
        headers=_headers(ws_a),
        json=different_payload,
    )
    assert r_ext_conflict.status_code == 409
    assert r_ext_conflict.json()["error"]["code"] == "EXTERNAL_CALL_ID_CONFLICT"

    # Concurrent duplicate ingestion race protection
    concurrent_payload = {
        "agent_id": agent_a["id"],
        "external_call_id": "concurrent-call-1",
        "started_at": start_ts.isoformat(),
        "direction": "web",
    }
    res1, res2 = await asyncio.gather(
        client.post(
            "/api/v1/calls",
            headers=_headers(ws_a, **{"Idempotency-Key": "concurrent-key"}),
            json=concurrent_payload,
        ),
        client.post(
            "/api/v1/calls",
            headers=_headers(ws_a, **{"Idempotency-Key": "concurrent-key"}),
            json=concurrent_payload,
        ),
    )
    assert sorted([res1.status_code, res2.status_code]) == [200, 201]
    assert res1.json()["call"]["id"] == res2.json()["call"]["id"]

    # Verify DB state: NO EvaluationRuns, NO Findings, exactly 1 job & 1 audit per ingested call
    async with AsyncSession(engine) as session:
        runs_count = (
            await session.execute(
                select(func.count()).select_from(EvaluationRun).where(
                    EvaluationRun.workspace_id == ws_a
                )
            )
        ).scalar_one()
        findings_count = (
            await session.execute(
                select(func.count()).select_from(Finding).where(
                    Finding.workspace_id == ws_a
                )
            )
        ).scalar_one()
        seg_count = (
            await session.execute(
                select(func.count()).select_from(TranscriptSegment).where(
                    TranscriptSegment.call_id == uuid.UUID(call_id)
                )
            )
        ).scalar_one()
        job_count = (
            await session.execute(
                select(func.count()).select_from(EvaluationJob).where(
                    EvaluationJob.call_id == uuid.UUID(call_id)
                )
            )
        ).scalar_one()
        audit_rows = (
            await session.execute(
                select(AuditEvent).where(
                    AuditEvent.workspace_id == ws_a,
                    AuditEvent.call_id == uuid.UUID(call_id),
                    AuditEvent.action == "call.ingested",
                )
            )
        ).scalars().all()

        assert runs_count == 0
        assert findings_count == 0
        assert seg_count == 2
        assert job_count == 1
        assert len(audit_rows) == 1
        assert audit_rows[0].actor_user_id is None
        assert "I need help with my account." not in str(audit_rows[0].details)

    # List calls + filters + ordering + detail + cross-tenant 404
    r_list = await client.get(
        f"/api/v1/calls?direction=inbound&search=cust-1001",
        headers=_headers(ws_a),
    )
    assert r_list.status_code == 200
    assert r_list.json()["pagination"]["total"] == 1
    assert r_list.json()["items"][0]["id"] == call_id

    r_bad_range = await client.get(
        "/api/v1/calls",
        params={"started_from": end_ts.isoformat(), "started_to": start_ts.isoformat()},
        headers=_headers(ws_a),
    )
    assert r_bad_range.status_code == 422
    assert "started_from" in r_bad_range.json()["error"]["message"]

    r_detail = await client.get(f"/api/v1/calls/{call_id}", headers=_headers(ws_a))
    assert r_detail.status_code == 200
    assert "transcript" not in r_detail.json()

    r_cross_detail = await client.get(
        f"/api/v1/calls/{call_id}", headers=_headers(ws_b)
    )
    assert r_cross_detail.status_code == 404
    assert r_cross_detail.json()["error"]["code"] == "CALL_NOT_FOUND"


async def test_transcript_append_retrieval_and_isolation(
    api_env: dict[str, object],
) -> None:
    """Verify atomic transcript append, duplicate sequence rejection, ordering, and isolation."""
    client: AsyncClient = api_env["client"]  # type: ignore[assignment]
    engine = api_env["engine"]
    ws_a: uuid.UUID = api_env["ws_a"]  # type: ignore[assignment]
    ws_b: uuid.UUID = api_env["ws_b"]  # type: ignore[assignment]

    agent_a = (
        await client.post(
            "/api/v1/agents",
            headers=_headers(ws_a),
            json={"name": "Transcript Agent"},
        )
    ).json()

    start_ts = datetime(2026, 12, 5, 10, 0, 0, tzinfo=UTC)
    call = (
        await client.post(
            "/api/v1/calls",
            headers=_headers(ws_a),
            json={
                "agent_id": agent_a["id"],
                "started_at": start_ts.isoformat(),
                "ended_at": (start_ts + timedelta(seconds=20)).isoformat(),
                "duration_seconds": 20,
                "direction": "inbound",
            },
        )
    ).json()["call"]
    call_id = call["id"]

    # Append segments out of sequence order in payload; retrieval must order ASC
    r_append = await client.post(
        f"/api/v1/calls/{call_id}/transcript",
        headers=_headers(ws_a),
        json={
            "segments": [
                {
                    "sequence_number": 2,
                    "speaker": "agent",
                    "text": "How can I assist?",
                    "start_offset_ms": 2000,
                    "end_offset_ms": 4000,
                },
                {
                    "sequence_number": 1,
                    "speaker": "customer",
                    "text": "Hi there.",
                    "start_offset_ms": 0,
                    "end_offset_ms": 1500,
                },
            ]
        },
    )
    assert r_append.status_code == 201
    assert r_append.json()["created_count"] == 2

    # Overlapping sequence_number -> 409 TRANSCRIPT_SEQUENCE_CONFLICT, nothing added
    r_dup_seq = await client.post(
        f"/api/v1/calls/{call_id}/transcript",
        headers=_headers(ws_a),
        json={
            "segments": [
                {
                    "sequence_number": 2,
                    "speaker": "agent",
                    "text": "Overwrite attempt",
                    "start_offset_ms": 4500,
                    "end_offset_ms": 5000,
                },
                {
                    "sequence_number": 3,
                    "speaker": "customer",
                    "text": "Should roll back",
                    "start_offset_ms": 5100,
                    "end_offset_ms": 6000,
                },
            ]
        },
    )
    assert r_dup_seq.status_code == 409
    assert r_dup_seq.json()["error"]["code"] == "TRANSCRIPT_SEQUENCE_CONFLICT"

    # Segment beyond call duration -> 422
    r_beyond = await client.post(
        f"/api/v1/calls/{call_id}/transcript",
        headers=_headers(ws_a),
        json={
            "segments": [
                {
                    "sequence_number": 3,
                    "speaker": "customer",
                    "text": "Past end",
                    "start_offset_ms": 21000,
                    "end_offset_ms": 25000,
                }
            ]
        },
    )
    assert r_beyond.status_code == 422

    # Retrieve paginated ascending transcript
    r_get = await client.get(
        f"/api/v1/calls/{call_id}/transcript?limit=1&offset=0",
        headers=_headers(ws_a),
    )
    assert r_get.status_code == 200
    assert r_get.json()["pagination"]["total"] == 2
    assert r_get.json()["items"][0]["sequence_number"] == 1

    # Cross-workspace retrieval returns 404
    r_cross = await client.get(
        f"/api/v1/calls/{call_id}/transcript",
        headers=_headers(ws_b),
    )
    assert r_cross.status_code == 404

    # Only 1 transcript.appended audit event exists, without transcript text
    async with AsyncSession(engine) as session:
        events = (
            await session.execute(
                select(AuditEvent).where(
                    AuditEvent.call_id == uuid.UUID(call_id),
                    AuditEvent.action == "transcript.appended",
                )
            )
        ).scalars().all()
        assert len(events) == 1
        assert "Hi there." not in str(events[0].details)


async def test_policy_lifecycle_immutable_versions_and_concurrency(
    api_env: dict[str, object],
) -> None:
    """Verify policy creation, version publishing, immutability, concurrency, and lifecycle."""
    client: AsyncClient = api_env["client"]  # type: ignore[assignment]
    engine = api_env["engine"]
    ws_a: uuid.UUID = api_env["ws_a"]  # type: ignore[assignment]
    ws_b: uuid.UUID = api_env["ws_b"]  # type: ignore[assignment]

    r_create = await client.post(
        "/api/v1/policies",
        headers=_headers(ws_a),
        json={
            "name": "Customer Data Protection",
            "description": "Protect sensitive customer data.",
            "category": "privacy",
            "initial_version": {
                "rules": {
                    "invariants": [
                        {
                            "id": "no_unapproved_disclosure",
                            "severity": "critical",
                            "type": "deterministic",
                            "enabled": True,
                        }
                    ]
                },
                "change_summary": "Initial policy version",
            },
        },
    )
    assert r_create.status_code == 201
    p_data = r_create.json()
    policy_id = p_data["id"]
    assert p_data["status"] == "draft"
    assert p_data["current_version"]["version_number"] == 1
    v1_id = p_data["current_version"]["id"]
    v1_rules = p_data["current_version"]["rules"]

    # List & filter policies
    r_list = await client.get(
        "/api/v1/policies?category=privacy&search=Protection",
        headers=_headers(ws_a),
    )
    assert r_list.status_code == 200
    assert r_list.json()["pagination"]["total"] == 1
    assert r_list.json()["items"][0]["current_version_number"] == 1

    # Cross-workspace access -> 404
    assert (
        await client.get(f"/api/v1/policies/{policy_id}", headers=_headers(ws_b))
    ).status_code == 404
    assert (
        await client.get(
            f"/api/v1/policies/{policy_id}/versions", headers=_headers(ws_b)
        )
    ).status_code == 404

    # Publish version 2
    r_v2 = await client.post(
        f"/api/v1/policies/{policy_id}/versions",
        headers=_headers(ws_a),
        json={
            "rules": {
                "invariants": [
                    {
                        "id": "no_unapproved_disclosure",
                        "severity": "critical",
                        "type": "deterministic",
                    },
                    {
                        "id": "required_disclaimer",
                        "severity": "high",
                        "type": "semantic",
                    },
                ]
            },
            "change_summary": "Added disclaimer invariant",
        },
    )
    assert r_v2.status_code == 201
    assert r_v2.json()["version_number"] == 2
    assert r_v2.json()["evaluation_mode"] == "hybrid"

    # Concurrent publishing creates distinct sequential version numbers (3 & 4)
    r_c1, r_c2 = await asyncio.gather(
        client.post(
            f"/api/v1/policies/{policy_id}/versions",
            headers=_headers(ws_a),
            json={
                "severity": "high",
                "evaluation_mode": "deterministic",
                "rules": {"invariants": [{"id": "rule_c1"}]},
                "change_summary": "Concurrent A",
            },
        ),
        client.post(
            f"/api/v1/policies/{policy_id}/versions",
            headers=_headers(ws_a),
            json={
                "severity": "medium",
                "evaluation_mode": "semantic",
                "rules": {"invariants": [{"id": "rule_c2"}]},
                "change_summary": "Concurrent B",
            },
        ),
    )
    assert r_c1.status_code == 201
    assert r_c2.status_code == 201
    assert sorted([r_c1.json()["version_number"], r_c2.json()["version_number"]]) == [
        3,
        4,
    ]

    # Version 1 remained completely immutable
    r_versions = await client.get(
        f"/api/v1/policies/{policy_id}/versions", headers=_headers(ws_a)
    )
    assert r_versions.status_code == 200
    items = r_versions.json()["items"]
    assert [v["version_number"] for v in items] == [4, 3, 2, 1]
    assert items[-1]["id"] == v1_id
    assert items[-1]["rules"] == v1_rules

    # No PUT/PATCH/DELETE endpoint exists on versions
    assert (
        await client.patch(
            f"/api/v1/policies/{policy_id}/versions",
            headers=_headers(ws_a),
            json={},
        )
    ).status_code == 405

    # Activate -> Archive -> Invalid transitions
    r_act = await client.post(
        f"/api/v1/policies/{policy_id}/activate",
        headers=_headers(ws_a),
        json={},
    )
    assert r_act.status_code == 200
    assert r_act.json()["status"] == "active"

    r_act_again = await client.post(
        f"/api/v1/policies/{policy_id}/activate",
        headers=_headers(ws_a),
        json={},
    )
    assert r_act_again.status_code == 409
    assert r_act_again.json()["error"]["code"] == "INVALID_POLICY_TRANSITION"

    r_arch = await client.post(
        f"/api/v1/policies/{policy_id}/archive",
        headers=_headers(ws_a),
        json={"reason": "Superseded"},
    )
    assert r_arch.status_code == 200
    assert r_arch.json()["status"] == "archived"

    # Archived policy cannot be activated or published to
    r_react = await client.post(
        f"/api/v1/policies/{policy_id}/activate",
        headers=_headers(ws_a),
        json={},
    )
    assert r_react.status_code == 409
    assert r_react.json()["error"]["code"] == "INVALID_POLICY_TRANSITION"

    # Versions remain intact after archiving
    async with AsyncSession(engine) as session:
        pv_count = (
            await session.execute(
                select(func.count()).select_from(PolicyVersion).where(
                    PolicyVersion.policy_id == uuid.UUID(policy_id)
                )
            )
        ).scalar_one()
        assert pv_count == 4


async def test_audit_failure_rolls_back_business_transaction(
    api_env: dict[str, object], monkeypatch: pytest.MonkeyPatch
) -> None:
    """If audit persistence fails, the entire business operation must roll back."""
    app = api_env["app"]
    client: AsyncClient = api_env["client"]  # type: ignore[assignment]
    engine = api_env["engine"]
    ws_a: uuid.UUID = api_env["ws_a"]  # type: ignore[assignment]

    agent = (
        await client.post(
            "/api/v1/agents",
            headers=_headers(ws_a),
            json={"name": "Rollback Guard Agent"},
        )
    ).json()

    async def _boom(*args, **kwargs):
        raise RuntimeError("Simulated audit write failure")

    monkeypatch.setattr(AuditRepository, "create", _boom)

    no_raise_transport = ASGITransport(app=app, raise_app_exceptions=False)  # type: ignore[arg-type]
    async with AsyncClient(
        transport=no_raise_transport, base_url="http://testserver"
    ) as err_client:
        r_fail = await err_client.post(
            "/api/v1/calls",
            headers=_headers(ws_a),
            json={
                "agent_id": agent["id"],
                "external_call_id": "call-audit-failure",
                "started_at": datetime.now(UTC).isoformat(),
                "direction": "inbound",
            },
        )
    assert r_fail.status_code == 500
    assert r_fail.json()["error"]["code"] == "internal_server_error"

    async with AsyncSession(engine) as session:
        call_row = (
            await session.execute(
                select(Call).where(Call.external_call_id == "call-audit-failure")
            )
        ).scalar_one_or_none()
        assert call_row is None


async def test_request_id_bounds_and_audit_persistence(
    api_env: dict[str, object],
) -> None:
    """Verify missing, normal, exact-128, and >128 X-Request-ID header behavior."""
    client: AsyncClient = api_env["client"]  # type: ignore[assignment]
    engine = api_env["engine"]
    ws_a: uuid.UUID = api_env["ws_a"]  # type: ignore[assignment]

    r_missing = await client.post(
        "/api/v1/agents",
        headers=_headers(ws_a),
        json={"name": "ReqId Missing"},
    )
    assert r_missing.status_code == 201

    r_normal = await client.post(
        "/api/v1/agents",
        headers=_headers(ws_a, **{"X-Request-ID": "req-normal-123"}),
        json={"name": "ReqId Normal"},
    )
    assert r_normal.status_code == 201

    exact_128 = "a" * 128
    r_exact = await client.post(
        "/api/v1/agents",
        headers=_headers(ws_a, **{"X-Request-ID": exact_128}),
        json={"name": "ReqId Exact 128"},
    )
    assert r_exact.status_code == 201

    oversized_129 = "b" * 129
    r_over = await client.post(
        "/api/v1/agents",
        headers=_headers(ws_a, **{"X-Request-ID": oversized_129}),
        json={"name": "ReqId Too Long"},
    )
    assert r_over.status_code == 422
    assert r_over.json()["error"]["code"] == "VALIDATION_ERROR"

    async with AsyncSession(engine) as session:
        events = (
            await session.execute(
                select(AuditEvent).where(
                    AuditEvent.workspace_id == ws_a,
                    AuditEvent.action == "agent.created",
                )
            )
        ).scalars().all()
        by_name = {ev.details.get("name"): ev for ev in events}
        assert by_name["ReqId Missing"].request_id is None
        assert by_name["ReqId Normal"].request_id == "req-normal-123"
        assert by_name["ReqId Exact 128"].request_id == exact_128
        assert "ReqId Too Long" not in by_name


async def test_transcript_create_many_no_n_plus_one_selects(
    api_env: dict[str, object],
) -> None:
    """TranscriptRepository.create_many must populate id/created_at without per-row SELECT refresh."""
    client: AsyncClient = api_env["client"]  # type: ignore[assignment]
    engine = api_env["engine"]
    ws_a: uuid.UUID = api_env["ws_a"]  # type: ignore[assignment]

    agent = (
        await client.post(
            "/api/v1/agents",
            headers=_headers(ws_a),
            json={"name": "Bulk Transcript Agent"},
        )
    ).json()
    call_id = uuid.UUID(
        (
            await client.post(
                "/api/v1/calls",
                headers=_headers(ws_a),
                json={
                    "agent_id": agent["id"],
                    "started_at": datetime.now(UTC).isoformat(),
                    "direction": "inbound",
                },
            )
        ).json()["call"]["id"]
    )

    executed_sql: list[str] = []

    def _capture_sql(conn, cursor, statement, parameters, context, executemany):
        executed_sql.append(statement.lstrip().upper())

    event.listen(engine.sync_engine, "before_cursor_execute", _capture_sql)
    try:
        async with AsyncSession(engine, expire_on_commit=False) as session:
            segments = [
                TranscriptSegmentCreateData(
                    sequence_number=idx,
                    speaker="agent" if idx % 2 == 0 else "customer",
                    text=f"Turn {idx}",
                    start_offset_ms=idx * 100,
                    end_offset_ms=idx * 100 + 50,
                )
                for idx in range(1, 11)
            ]
            created = await TranscriptRepository.create_many(
                session,
                workspace_id=ws_a,
                call_id=call_id,
                segments=segments,
            )
            await session.commit()
    finally:
        event.remove(engine.sync_engine, "before_cursor_execute", _capture_sql)

    assert len(created) == 10
    assert all(isinstance(row.id, uuid.UUID) for row in created)
    assert all(row.created_at.tzinfo is not None for row in created)
    select_statements = [stmt for stmt in executed_sql if stmt.startswith("SELECT")]
    assert select_statements == []


async def test_agent_and_call_filters_pagination_ordering_and_replay_counts(
    api_env: dict[str, object],
) -> None:
    """Verify agent status/pagination, call filters/ordering, concurrent external_call_id, and replay counts."""
    client: AsyncClient = api_env["client"]  # type: ignore[assignment]
    engine = api_env["engine"]
    ws_a: uuid.UUID = api_env["ws_a"]  # type: ignore[assignment]

    # Agents: status filtering & pagination
    a1 = (
        await client.post(
            "/api/v1/agents",
            headers=_headers(ws_a),
            json={"name": "Active Agent 1", "status": "active"},
        )
    ).json()
    a2 = (
        await client.post(
            "/api/v1/agents",
            headers=_headers(ws_a),
            json={"name": "Inactive Agent", "status": "inactive"},
        )
    ).json()
    a3 = (
        await client.post(
            "/api/v1/agents",
            headers=_headers(ws_a),
            json={"name": "Active Agent 2", "status": "active"},
        )
    ).json()

    r_agents_active = await client.get(
        "/api/v1/agents?status=active&limit=1&offset=1", headers=_headers(ws_a)
    )
    assert r_agents_active.status_code == 200
    assert r_agents_active.json()["pagination"]["total"] == 2
    assert r_agents_active.json()["pagination"]["has_more"] is False
    assert r_agents_active.json()["items"][0]["id"] == a1["id"]

    r_agents_inactive = await client.get(
        "/api/v1/agents?status=inactive", headers=_headers(ws_a)
    )
    assert r_agents_inactive.status_code == 200
    assert r_agents_inactive.json()["pagination"]["total"] == 1
    assert r_agents_inactive.json()["items"][0]["id"] == a2["id"]

    # Calls: ingest multiple calls including identical started_at tie-breaker
    t0 = datetime(2026, 12, 5, 8, 0, 0, tzinfo=UTC)
    t1 = datetime(2026, 12, 5, 9, 0, 0, tzinfo=UTC)
    t2 = datetime(2026, 12, 5, 10, 0, 0, tzinfo=UTC)

    c_old = (
        await client.post(
            "/api/v1/calls",
            headers=_headers(ws_a),
            json={"agent_id": a1["id"], "started_at": t0.isoformat(), "direction": "inbound"},
        )
    ).json()["call"]
    c_tie1 = (
        await client.post(
            "/api/v1/calls",
            headers=_headers(ws_a),
            json={"agent_id": a1["id"], "started_at": t1.isoformat(), "direction": "inbound"},
        )
    ).json()["call"]
    c_tie2 = (
        await client.post(
            "/api/v1/calls",
            headers=_headers(ws_a),
            json={"agent_id": a1["id"], "started_at": t1.isoformat(), "direction": "inbound"},
        )
    ).json()["call"]
    c_new = (
        await client.post(
            "/api/v1/calls",
            headers=_headers(ws_a, **{"Idempotency-Key": "replay-count-key"}),
            json={
                "agent_id": a3["id"],
                "external_call_id": "replay-count-ext",
                "started_at": t2.isoformat(),
                "direction": "outbound",
            },
        )
    )
    assert c_new.status_code == 201
    c_new_body = c_new.json()
    assert c_new_body["ingestion"]["transcript_segments_created"] == 0
    assert c_new_body["ingestion"]["current_transcript_segments"] == 0
    c_new_id = c_new_body["call"]["id"]

    # Append 2 segments later, then replay original POST /calls
    r_app = await client.post(
        f"/api/v1/calls/{c_new_id}/transcript",
        headers=_headers(ws_a),
        json={
            "segments": [
                {
                    "sequence_number": 1,
                    "speaker": "customer",
                    "text": "First",
                    "start_offset_ms": 0,
                    "end_offset_ms": 500,
                },
                {
                    "sequence_number": 2,
                    "speaker": "agent",
                    "text": "Second",
                    "start_offset_ms": 600,
                    "end_offset_ms": 1200,
                },
            ]
        },
    )
    assert r_app.status_code == 201

    r_replay_after_append = await client.post(
        "/api/v1/calls",
        headers=_headers(ws_a, **{"Idempotency-Key": "replay-count-key"}),
        json={
            "agent_id": a3["id"],
            "external_call_id": "replay-count-ext",
            "started_at": t2.isoformat(),
            "direction": "outbound",
        },
    )
    assert r_replay_after_append.status_code == 200
    assert r_replay_after_append.json()["ingestion"]["transcript_segments_created"] == 0
    assert r_replay_after_append.json()["ingestion"]["current_transcript_segments"] == 2

    # Concurrent duplicate external_call_id WITHOUT Idempotency-Key
    ext_only_payload = {
        "agent_id": a3["id"],
        "external_call_id": "concurrent-ext-only",
        "started_at": (t0 - timedelta(minutes=5)).isoformat(),
        "direction": "web",
    }
    ext_r1, ext_r2 = await asyncio.gather(
        client.post("/api/v1/calls", headers=_headers(ws_a), json=ext_only_payload),
        client.post("/api/v1/calls", headers=_headers(ws_a), json=ext_only_payload),
    )
    assert sorted([ext_r1.status_code, ext_r2.status_code]) == [200, 201]
    assert ext_r1.json()["call"]["id"] == ext_r2.json()["call"]["id"]

    # Call filters: agent_id, status, valid date range, pagination, ordering (started_at DESC, id DESC)
    r_by_agent = await client.get(
        f"/api/v1/calls?agent_id={a1['id']}&status=ingested&limit=2&offset=0",
        headers=_headers(ws_a),
    )
    assert r_by_agent.status_code == 200
    p1 = r_by_agent.json()
    assert p1["pagination"]["total"] == 3
    assert p1["pagination"]["has_more"] is True
    expected_tie_order = sorted([c_tie1["id"], c_tie2["id"]], reverse=True)
    assert [item["id"] for item in p1["items"]] == expected_tie_order

    r_by_agent_p2 = await client.get(
        f"/api/v1/calls?agent_id={a1['id']}&limit=2&offset=2",
        headers=_headers(ws_a),
    )
    assert r_by_agent_p2.status_code == 200
    assert r_by_agent_p2.json()["pagination"]["has_more"] is False
    assert [item["id"] for item in r_by_agent_p2.json()["items"]] == [c_old["id"]]

    r_date_range = await client.get(
        "/api/v1/calls",
        params={"started_from": t1.isoformat(), "started_to": t2.isoformat()},
        headers=_headers(ws_a),
    )
    assert r_date_range.status_code == 200
    assert r_date_range.json()["pagination"]["total"] == 3

    r_status_eval = await client.get(
        "/api/v1/calls?status=evaluated", headers=_headers(ws_a)
    )
    assert r_status_eval.status_code == 200
    assert r_status_eval.json()["pagination"]["total"] == 0

    async with AsyncSession(engine) as session:
        ext_call_id_uuid = uuid.UUID(ext_r1.json()["call"]["id"])
        job_cnt = (
            await session.execute(
                select(func.count()).select_from(EvaluationJob).where(
                    EvaluationJob.call_id == ext_call_id_uuid
                )
            )
        ).scalar_one()
        assert job_cnt == 1


async def test_transcript_http_edge_cases_and_pagination(
    api_env: dict[str, object],
) -> None:
    """Verify HTTP-level transcript validation, 404 isolation on POST/GET, and second page."""
    client: AsyncClient = api_env["client"]  # type: ignore[assignment]
    ws_a: uuid.UUID = api_env["ws_a"]  # type: ignore[assignment]
    ws_b: uuid.UUID = api_env["ws_b"]  # type: ignore[assignment]

    agent = (
        await client.post(
            "/api/v1/agents", headers=_headers(ws_a), json={"name": "Tx Edge Agent"}
        )
    ).json()
    call_id = (
        await client.post(
            "/api/v1/calls",
            headers=_headers(ws_a),
            json={
                "agent_id": agent["id"],
                "started_at": datetime.now(UTC).isoformat(),
                "direction": "inbound",
            },
        )
    ).json()["call"]["id"]

    # Empty segments
    assert (
        await client.post(
            f"/api/v1/calls/{call_id}/transcript",
            headers=_headers(ws_a),
            json={"segments": []},
        )
    ).status_code == 422

    # Negative offset
    assert (
        await client.post(
            f"/api/v1/calls/{call_id}/transcript",
            headers=_headers(ws_a),
            json={
                "segments": [
                    {
                        "sequence_number": 1,
                        "speaker": "agent",
                        "text": "Neg",
                        "start_offset_ms": -1,
                        "end_offset_ms": 100,
                    }
                ]
            },
        )
    ).status_code == 422

    # Inverted offset
    assert (
        await client.post(
            f"/api/v1/calls/{call_id}/transcript",
            headers=_headers(ws_a),
            json={
                "segments": [
                    {
                        "sequence_number": 1,
                        "speaker": "agent",
                        "text": "Inv",
                        "start_offset_ms": 500,
                        "end_offset_ms": 100,
                    }
                ]
            },
        )
    ).status_code == 422

    # Invalid speaker
    assert (
        await client.post(
            f"/api/v1/calls/{call_id}/transcript",
            headers=_headers(ws_a),
            json={
                "segments": [
                    {
                        "sequence_number": 1,
                        "speaker": "moderator",
                        "text": "Bad speaker",
                        "start_offset_ms": 0,
                        "end_offset_ms": 100,
                    }
                ]
            },
        )
    ).status_code == 422

    # Unknown call ID and cross-workspace call ID -> 404 on both POST and GET
    unknown_id = str(uuid.uuid4())
    valid_seg_body = {
        "segments": [
            {
                "sequence_number": 1,
                "speaker": "customer",
                "text": "Seg 1",
                "start_offset_ms": 0,
                "end_offset_ms": 100,
            },
            {
                "sequence_number": 2,
                "speaker": "agent",
                "text": "Seg 2",
                "start_offset_ms": 200,
                "end_offset_ms": 300,
            },
        ]
    }
    assert (
        await client.post(
            f"/api/v1/calls/{unknown_id}/transcript",
            headers=_headers(ws_a),
            json=valid_seg_body,
        )
    ).status_code == 404
    assert (
        await client.get(
            f"/api/v1/calls/{unknown_id}/transcript",
            headers=_headers(ws_a),
        )
    ).status_code == 404
    assert (
        await client.post(
            f"/api/v1/calls/{call_id}/transcript",
            headers=_headers(ws_b),
            json=valid_seg_body,
        )
    ).status_code == 404

    # Append 2 segments and verify page 2
    assert (
        await client.post(
            f"/api/v1/calls/{call_id}/transcript",
            headers=_headers(ws_a),
            json=valid_seg_body,
        )
    ).status_code == 201

    r_page2 = await client.get(
        f"/api/v1/calls/{call_id}/transcript?limit=1&offset=1",
        headers=_headers(ws_a),
    )
    assert r_page2.status_code == 200
    assert r_page2.json()["pagination"] == {
        "limit": 1,
        "offset": 1,
        "total": 2,
        "has_more": False,
    }
    assert r_page2.json()["items"][0]["sequence_number"] == 2


async def test_policy_edge_cases_pagination_version_conflict_and_audit_trail(
    api_env: dict[str, object], monkeypatch: pytest.MonkeyPatch
) -> None:
    """Verify policy conflicts, filters, pagination, archived errors, IntegrityError mapping, and audit trail."""
    client: AsyncClient = api_env["client"]  # type: ignore[assignment]
    engine = api_env["engine"]
    ws_a: uuid.UUID = api_env["ws_a"]  # type: ignore[assignment]

    r_malformed_invariant = await client.post(
        "/api/v1/policies",
        headers=_headers(ws_a),
        json={
            "name": "Malformed Invariant Policy",
            "category": "privacy",
            "initial_version": {
                "severity": "high",
                "evaluation_mode": "deterministic",
                "rules": {"invariants": [{"id": "valid"}, {}]},
            },
        },
    )
    assert r_malformed_invariant.status_code == 422
    assert r_malformed_invariant.json()["error"]["code"] == "VALIDATION_ERROR"

    p1 = (
        await client.post(
            "/api/v1/policies",
            headers=_headers(ws_a),
            json={
                "name": "Policy Alpha",
                "policy_key": "shared-key",
                "category": "privacy",
                "initial_version": {
                    "severity": "high",
                    "evaluation_mode": "deterministic",
                    "rules": {"invariants": [{"id": "r1"}]},
                },
            },
        )
    ).json()

    # Duplicate policy_key -> 409 POLICY_KEY_CONFLICT
    r_dup_key = await client.post(
        "/api/v1/policies",
        headers=_headers(ws_a),
        json={
            "name": "Policy Alpha Copy",
            "policy_key": "shared-key",
            "category": "privacy",
            "initial_version": {
                "severity": "low",
                "evaluation_mode": "deterministic",
                "rules": {"invariants": [{"id": "r2"}]},
            },
        },
    )
    assert r_dup_key.status_code == 409
    assert r_dup_key.json()["error"]["code"] == "POLICY_KEY_CONFLICT"

    p2 = (
        await client.post(
            "/api/v1/policies",
            headers=_headers(ws_a),
            json={
                "name": "Policy Beta",
                "policy_key": "beta-key",
                "category": "conduct",
                "initial_version": {
                    "severity": "medium",
                    "evaluation_mode": "semantic",
                    "rules": {"invariants": [{"id": "r3"}]},
                },
            },
        )
    ).json()

    # Detail 200
    r_detail = await client.get(
        f"/api/v1/policies/{p1['id']}", headers=_headers(ws_a)
    )
    assert r_detail.status_code == 200
    assert r_detail.json()["current_version"]["version_number"] == 1

    # Activate p1 -> filter by status & pagination
    assert (
        await client.post(
            f"/api/v1/policies/{p1['id']}/activate",
            headers=_headers(ws_a),
            json={},
        )
    ).status_code == 200

    r_active_only = await client.get(
        "/api/v1/policies?status=active", headers=_headers(ws_a)
    )
    assert r_active_only.status_code == 200
    assert r_active_only.json()["pagination"]["total"] == 1
    assert r_active_only.json()["items"][0]["id"] == p1["id"]

    r_page1 = await client.get(
        "/api/v1/policies?limit=1&offset=0", headers=_headers(ws_a)
    )
    assert r_page1.status_code == 200
    assert r_page1.json()["pagination"]["total"] == 2
    assert r_page1.json()["pagination"]["has_more"] is True

    # Publish 2 more versions on p1 and paginate version history
    for v_idx in (2, 3):
        assert (
            await client.post(
                f"/api/v1/policies/{p1['id']}/versions",
                headers=_headers(ws_a),
                json={
                    "severity": "high",
                    "evaluation_mode": "deterministic",
                    "rules": {"invariants": [{"id": f"r{v_idx}"}]},
                    "change_summary": f"v{v_idx}",
                },
            )
        ).status_code == 201

    r_ver_p2 = await client.get(
        f"/api/v1/policies/{p1['id']}/versions?limit=2&offset=2",
        headers=_headers(ws_a),
    )
    assert r_ver_p2.status_code == 200
    assert r_ver_p2.json()["pagination"] == {
        "limit": 2,
        "offset": 2,
        "total": 3,
        "has_more": False,
    }
    assert [v["version_number"] for v in r_ver_p2.json()["items"]] == [1]

    # Archive p1 -> double archive -> publish version to archived -> 409
    assert (
        await client.post(
            f"/api/v1/policies/{p1['id']}/archive",
            headers=_headers(ws_a),
            json={"reason": "Done"},
        )
    ).status_code == 200

    r_arch_again = await client.post(
        f"/api/v1/policies/{p1['id']}/archive",
        headers=_headers(ws_a),
        json={},
    )
    assert r_arch_again.status_code == 409
    assert r_arch_again.json()["error"]["code"] == "INVALID_POLICY_TRANSITION"

    r_pub_archived = await client.post(
        f"/api/v1/policies/{p1['id']}/versions",
        headers=_headers(ws_a),
        json={
            "severity": "low",
            "evaluation_mode": "deterministic",
            "rules": {"invariants": [{"id": "blocked"}]},
        },
    )
    assert r_pub_archived.status_code == 409
    assert r_pub_archived.json()["error"]["code"] == "INVALID_POLICY_TRANSITION"

    # Explicit IntegrityError mapping in PolicyService.publish_version
    class _FakeUniqueErr(Exception):
        constraint_name = "uq_policy_versions_policy_version_num"

    async def _fake_publish(*args, **kwargs):
        raise IntegrityError("stmt", {}, _FakeUniqueErr())

    monkeypatch.setattr(PolicyRepository, "publish_version", _fake_publish)
    async with AsyncSession(engine) as session:
        with pytest.raises(PolicyVersionConflictError):
            await PolicyService.publish_version(
                session,
                workspace_id=ws_a,
                policy_id=uuid.UUID(p2["id"]),
                request=PolicyVersionCreateInput(
                    severity="low",
                    evaluation_mode="deterministic",
                    rules={"invariants": [{"id": "x"}]},
                ),
            )
        assert session.in_transaction() is False

    # Verify audit_events persistence for agent.created and all 4 policy actions
    assert (
        await client.post(
            "/api/v1/agents", headers=_headers(ws_a), json={"name": "Audit Check Agent"}
        )
    ).status_code == 201

    async with AsyncSession(engine) as session:
        actions = set(
            (
                await session.execute(
                    select(AuditEvent.action).where(AuditEvent.workspace_id == ws_a)
                )
            )
            .scalars()
            .all()
        )
        assert {
            "agent.created",
            "policy.created",
            "policy.version_published",
            "policy.activated",
            "policy.archived",
        }.issubset(actions)


async def test_evaluator_csv_import_validation_and_workspace_isolation(
    api_env: dict[str, object],
) -> None:
    """CSV imports reject malformed/duplicate data and never cross workspace boundaries."""
    client: AsyncClient = api_env["client"]  # type: ignore[assignment]
    ws_a: uuid.UUID = api_env["ws_a"]  # type: ignore[assignment]
    ws_b: uuid.UUID = api_env["ws_b"]  # type: ignore[assignment]

    agent_response = await client.post(
        "/api/v1/agents", headers=_headers(ws_a),
        json={"name": "Quickstart Agent", "external_agent_id": "quickstart-agent"},
    )
    assert agent_response.status_code == 201
    agent_id = agent_response.json()["id"]

    header = "external_call_id,started_at,direction,duration_seconds,speaker,text,start_offset_ms,end_offset_ms\n"
    valid_row = 'quickstart-call-1,2026-12-01T10:00:00Z,inbound,30,agent,"I am an AI assistant.",0,1000\n'

    malformed = await client.post(
        f"/api/v1/demo-imports?agent_id={agent_id}",
        headers={**_headers(ws_a), "Content-Type": "text/csv"},
        content="external_call_id,text\na,b\n",
    )
    assert malformed.status_code == 422

    duplicate = await client.post(
        f"/api/v1/demo-imports?agent_id={agent_id}",
        headers={**_headers(ws_a), "Content-Type": "text/csv"},
        content=header + valid_row + valid_row.replace("quickstart-call-1", "quickstart-call-1"),
    )
    assert duplicate.status_code == 422
    assert "duplicate external_call_id" in duplicate.text

    foreign_agent_response = await client.post(
        "/api/v1/agents", headers=_headers(ws_b),
        json={"name": "Foreign Workspace Agent", "external_agent_id": "foreign-quickstart-agent"},
    )
    assert foreign_agent_response.status_code == 201
    foreign_agent_id = foreign_agent_response.json()["id"]
    invalid_agent = await client.post(
        f"/api/v1/demo-imports?agent_id={foreign_agent_id}",
        headers={**_headers(ws_a), "Content-Type": "text/csv"},
        content=header + valid_row,
    )
    assert invalid_agent.status_code == 404

    imported = await client.post(
        f"/api/v1/demo-imports?agent_id={agent_id}",
        headers={**_headers(ws_a), "Content-Type": "text/csv"},
        content=header + valid_row,
    )
    assert imported.status_code == 200
    assert imported.json()["created_count"] == 1
    assert imported.json()["replayed_count"] == 0
    call_id = imported.json()["calls"][0]["call_id"]

    # Re-uploading the exact same CSV must replay the existing call, not add a
    # second call or enqueue another evaluation.
    repeated = await client.post(
        f"/api/v1/demo-imports?agent_id={agent_id}",
        headers={**_headers(ws_a), "Content-Type": "text/csv"},
        content=header + valid_row,
    )
    assert repeated.status_code == 200
    assert repeated.json()["created_count"] == 0
    assert repeated.json()["replayed_count"] == 1
    assert repeated.json()["calls"][0]["call_id"] == call_id
    assert repeated.json()["calls"][0]["replayed"] is True

    visible_in_owner = await client.get(
        f"/api/v1/calls/{call_id}", headers=_headers(ws_a)
    )
    hidden_from_other = await client.get(
        f"/api/v1/calls/{call_id}", headers=_headers(ws_b)
    )
    assert visible_in_owner.status_code == 200
    assert hidden_from_other.status_code == 404
