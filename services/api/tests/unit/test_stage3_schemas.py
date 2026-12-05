"""Unit tests for Stage 3 Pydantic schemas and request metadata helpers."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from types import SimpleNamespace
from uuid import uuid4

import pytest
from pydantic import ValidationError

from app.core.exceptions import DomainValidationError
from app.core.workspace import MAX_REQUEST_ID_LENGTH, extract_request_metadata
from app.models.enums import CallDirection, CallStatus, EvaluationMode, Severity, SpeakerRole
from app.schemas.agent import AgentCreateRequest
from app.schemas.call import CallIngestRequest
from app.schemas.policy import PolicyCreateRequest
from app.schemas.transcript import TranscriptIngestRequest, TranscriptSegmentCreate


def test_agent_create_request_trims_and_validates() -> None:
    req = AgentCreateRequest(
        name="  Support Bot  ",
        external_agent_id="  ext-1  ",
        description="   ",
    )
    assert req.name == "Support Bot"
    assert req.external_agent_id == "ext-1"
    assert req.description is None

    with pytest.raises(ValidationError):
        AgentCreateRequest(name="   ")


def test_call_ingest_rejects_naive_timestamps_bad_duration_and_evaluated_status() -> None:
    agent_id = uuid4()
    now = datetime.now(UTC)

    # Naive timestamp rejected
    with pytest.raises(ValidationError):
        CallIngestRequest(
            agent_id=agent_id,
            started_at=datetime(2026, 12, 5, 9, 30, 0),
        )

    # ended_at earlier than started_at rejected
    with pytest.raises(ValidationError):
        CallIngestRequest(
            agent_id=agent_id,
            started_at=now,
            ended_at=now - timedelta(seconds=10),
        )

    # Negative duration rejected
    with pytest.raises(ValidationError):
        CallIngestRequest(
            agent_id=agent_id,
            started_at=now,
            duration_seconds=-5,
        )

    # Inconsistent duration beyond tolerance rejected
    with pytest.raises(ValidationError):
        CallIngestRequest(
            agent_id=agent_id,
            started_at=now,
            ended_at=now + timedelta(seconds=60),
            duration_seconds=10,
        )

    # Pre-evaluated status rejected
    with pytest.raises(ValidationError):
        CallIngestRequest(
            agent_id=agent_id,
            started_at=now,
            status=CallStatus.EVALUATED,
        )

    valid = CallIngestRequest(
        agent_id=agent_id,
        started_at=now,
        ended_at=now + timedelta(seconds=60),
        duration_seconds=60,
        direction=CallDirection.INBOUND,
    )
    assert valid.status == CallStatus.INGESTED


def test_transcript_segment_validation() -> None:
    with pytest.raises(ValidationError):
        TranscriptSegmentCreate(
            sequence_number=0,
            speaker=SpeakerRole.AGENT,
            text="Hello",
            start_offset_ms=0,
            end_offset_ms=100,
        )

    with pytest.raises(ValidationError):
        TranscriptSegmentCreate(
            sequence_number=1,
            speaker=SpeakerRole.AGENT,
            text="   ",
            start_offset_ms=0,
            end_offset_ms=100,
        )

    with pytest.raises(ValidationError):
        TranscriptSegmentCreate(
            sequence_number=1,
            speaker=SpeakerRole.AGENT,
            text="Hello",
            start_offset_ms=200,
            end_offset_ms=100,
        )

    with pytest.raises(ValidationError):
        TranscriptIngestRequest(
            segments=[
                TranscriptSegmentCreate(
                    sequence_number=1,
                    speaker=SpeakerRole.CUSTOMER,
                    text="One",
                    start_offset_ms=0,
                    end_offset_ms=100,
                ),
                TranscriptSegmentCreate(
                    sequence_number=1,
                    speaker=SpeakerRole.AGENT,
                    text="Two",
                    start_offset_ms=200,
                    end_offset_ms=300,
                ),
            ]
        )


def test_policy_create_infers_slug_severity_and_mode() -> None:
    req = PolicyCreateRequest(
        name="Customer Data Protection",
        category="privacy",
        initial_version={
            "rules": {
                "invariants": [
                    {
                        "id": "no_ssn",
                        "severity": "critical",
                        "type": "deterministic",
                    }
                ]
            },
            "change_summary": "Initial",
        },
    )
    assert req.policy_key == "customer-data-protection"
    assert req.initial_version.severity == Severity.CRITICAL
    assert req.initial_version.evaluation_mode == EvaluationMode.DETERMINISTIC


def test_policy_create_rejects_malformed_sibling_invariants() -> None:
    with pytest.raises(ValidationError, match="invalid"):
        PolicyCreateRequest(
            name="Mixed Invariants",
            category="privacy",
            initial_version={
                "rules": {
                    "invariants": [
                        {
                            "id": "valid_rule",
                            "severity": "critical",
                            "type": "deterministic",
                        },
                        {
                            "id": "broken_rule",
                            "severity": "bogus_severity",
                            "type": "deterministic",
                        },
                    ]
                }
            },
        )

    with pytest.raises(ValidationError, match="type"):
        PolicyCreateRequest(
            name="Bad Mode Sibling",
            category="privacy",
            initial_version={
                "severity": "high",
                "evaluation_mode": "deterministic",
                "rules": {
                    "invariants": [
                        {
                            "id": "valid_rule",
                            "severity": "high",
                            "type": "deterministic",
                        },
                        {
                            "id": "broken_mode",
                            "severity": "low",
                            "type": "llm_magic",
                        },
                    ]
                },
            },
        )

    with pytest.raises(ValidationError, match="object"):
        PolicyCreateRequest(
            name="Non Dict Invariant",
            category="privacy",
            initial_version={
                "severity": "low",
                "evaluation_mode": "deterministic",
                "rules": {"invariants": ["not-an-object"]},
            },
        )

    with pytest.raises(ValidationError, match="must not be empty"):
        PolicyCreateRequest(
            name="Empty Sibling Invariant",
            category="privacy",
            initial_version={
                "severity": "low",
                "evaluation_mode": "deterministic",
                "rules": {
                    "invariants": [
                        {"id": "valid_rule"},
                        {},
                    ]
                },
            },
        )


def test_extract_request_metadata_ignores_non_ip_client_host_and_bounds_request_id() -> None:
    fake_req = SimpleNamespace(
        headers={"X-Request-ID": "req-abc"},
        client=SimpleNamespace(host="testclient"),
    )
    req_id, ip = extract_request_metadata(fake_req)  # type: ignore[arg-type]
    assert req_id == "req-abc"
    assert ip is None

    fake_ip_req = SimpleNamespace(
        headers={},
        client=SimpleNamespace(host="127.0.0.1"),
    )
    req_id2, ip2 = extract_request_metadata(fake_ip_req)  # type: ignore[arg-type]
    assert req_id2 is None
    assert ip2 == "127.0.0.1"

    max_id = "r" * MAX_REQUEST_ID_LENGTH
    exact_req = SimpleNamespace(headers={"X-Request-ID": max_id}, client=None)
    req_id3, _ = extract_request_metadata(exact_req)  # type: ignore[arg-type]
    assert req_id3 == max_id

    oversized_req = SimpleNamespace(
        headers={"X-Request-ID": "r" * (MAX_REQUEST_ID_LENGTH + 1)},
        client=None,
    )
    with pytest.raises(DomainValidationError, match="128"):
        extract_request_metadata(oversized_req)  # type: ignore[arg-type]
