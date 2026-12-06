"""Unit tests for deterministic evaluation and evidence extraction."""

from __future__ import annotations

from uuid import uuid4

import pytest

from app.models.enums import (
    EvaluationMode,
    EvaluationOverallOutcome,
    PolicyOutcome,
    Severity,
)
from app.services.evaluation import (
    EvaluationConfigurationError,
    EvaluationInput,
    EvaluationService,
    PolicyInput,
    TranscriptInput,
)


def _policy(
    rules: dict[str, object],
    *,
    mode: str = EvaluationMode.DETERMINISTIC.value,
) -> PolicyInput:
    policy_id = uuid4()
    return PolicyInput(
        policy_id=policy_id,
        policy_key="privacy",
        policy_name="Privacy",
        policy_version_id=uuid4(),
        version_number=1,
        severity=Severity.HIGH.value,
        evaluation_mode=mode,
        rule_definition=rules,
        content_hash="a" * 64,
    )


def _inputs(
    policy: PolicyInput,
    *segments: TranscriptInput,
    transcript_complete: bool = True,
) -> EvaluationInput:
    return EvaluationInput(
        workspace_id=uuid4(),
        call_id=uuid4(),
        trigger_type="ingestion",
        transcript_status="available" if transcript_complete else "partial",
        policies=(policy,),
        transcript=segments,
    )


def test_forbidden_phrase_emits_violation_with_original_offsets() -> None:
    segment_id = uuid4()
    policy = _policy(
        {
            "invariants": [
                {
                    "id": "no_card_number",
                    "condition": {
                        "operator": "must_not_contain",
                        "phrase": "strasse",
                        "speaker": "agent",
                    },
                }
            ]
        }
    )

    result = EvaluationService.evaluate(
        _inputs(
            policy,
            TranscriptInput(
                segment_id=segment_id,
                sequence_number=0,
                speaker="agent",
                text="Straße details were disclosed.",
                start_offset_ms=1200,
                end_offset_ms=2500,
            ),
            TranscriptInput(
                segment_id=uuid4(),
                sequence_number=1,
                speaker="customer",
                text="strasse",
                start_offset_ms=2600,
                end_offset_ms=2800,
            ),
        )
    )

    assert result.overall_outcome == EvaluationOverallOutcome.VIOLATION.value
    evaluated = result.policy_results[0]
    assert evaluated.outcome == PolicyOutcome.VIOLATION.value
    finding = evaluated.findings[0]
    assert len(finding.evidence) == 1
    assert finding.evidence[0].transcript_segment_id == segment_id
    assert finding.evidence[0].quoted_text == "Straße"
    assert (finding.evidence[0].char_start, finding.evidence[0].char_end) == (0, 6)
    assert (finding.evidence[0].start_offset_ms, finding.evidence[0].end_offset_ms) == (
        1200,
        2500,
    )


def test_missing_required_phrase_is_violation_without_false_evidence() -> None:
    policy = _policy(
        {
            "invariants": [
                {
                    "id": "disclaimer",
                    "condition": {
                        "operator": "must_contain",
                        "phrase": "recorded for quality",
                    },
                }
            ]
        }
    )

    result = EvaluationService.evaluate(
        _inputs(
            policy,
            TranscriptInput(
                segment_id=uuid4(),
                sequence_number=0,
                speaker="agent",
                text="How can I help?",
                start_offset_ms=None,
                end_offset_ms=None,
            ),
        )
    )

    finding = result.policy_results[0].findings[0]
    assert result.overall_outcome == EvaluationOverallOutcome.VIOLATION.value
    assert finding.rationale == "Required literal phrase was not found."
    assert len(finding.evidence) == 1
    assert finding.evidence[0].quoted_text == "How can I help?"
    assert finding.details["evidence_context_only"] is True


def test_incomplete_transcript_cannot_turn_absence_into_a_pass_or_violation() -> None:
    policy = _policy(
        {
            "invariants": [
                {
                    "id": "no_password_request",
                    "condition": {
                        "operator": "must_not_contain",
                        "phrase": "send your password",
                    },
                }
            ]
        }
    )
    result = EvaluationService.evaluate(
        _inputs(
            policy,
            TranscriptInput(
                segment_id=uuid4(),
                sequence_number=0,
                speaker="agent",
                text="How can I help?",
                start_offset_ms=None,
                end_offset_ms=None,
            ),
            transcript_complete=False,
        )
    )

    finding = result.policy_results[0].findings[0]
    assert result.overall_outcome == EvaluationOverallOutcome.NEEDS_REVIEW.value
    assert result.policy_results[0].outcome == PolicyOutcome.NEEDS_REVIEW.value
    assert finding.details["reason"] == "transcript_incomplete"
    assert finding.evidence == ()


def test_semantic_review_never_overrides_deterministic_violation() -> None:
    policy = _policy(
        {
            "invariants": [
                {
                    "id": "forbidden_phrase",
                    "type": "deterministic",
                    "condition": {
                        "operator": "must_not_contain",
                        "phrase": "send your password",
                    },
                },
                {"id": "intent_check", "type": "semantic"},
            ]
        },
        mode=EvaluationMode.HYBRID.value,
    )
    result = EvaluationService.evaluate(
        _inputs(
            policy,
            TranscriptInput(
                segment_id=uuid4(),
                sequence_number=0,
                speaker="agent",
                text="Please send your password.",
                start_offset_ms=0,
                end_offset_ms=1000,
            ),
        )
    )

    assert result.overall_outcome == EvaluationOverallOutcome.VIOLATION.value
    assert result.policy_results[0].outcome == PolicyOutcome.VIOLATION.value
    assert result.policy_results[0].findings[0].outcome == PolicyOutcome.VIOLATION.value
    assert result.policy_results[0].findings[1].outcome == PolicyOutcome.NEEDS_REVIEW.value


@pytest.mark.parametrize(
    "mode",
    [EvaluationMode.SEMANTIC.value, EvaluationMode.HYBRID.value],
)
def test_semantic_and_hybrid_policies_remain_needs_review(
    mode: str,
) -> None:
    invariants = [
        {
            "id": "semantic_review",
            "type": "semantic",
        }
    ]
    if mode == EvaluationMode.HYBRID.value:
        invariants.insert(
            0,
            {
                "id": "deterministic_compliant",
                "type": "deterministic",
                "condition": {
                    "operator": "must_contain",
                    "phrase": "hello",
                },
            },
        )
    policy = _policy(
        {"invariants": invariants},
        mode=mode,
    )
    result = EvaluationService.evaluate(
        _inputs(
            policy,
            TranscriptInput(
                segment_id=uuid4(),
                sequence_number=0,
                speaker="agent",
                text="Hello there.",
                start_offset_ms=0,
                end_offset_ms=1000,
            ),
        )
    )

    assert result.overall_outcome == EvaluationOverallOutcome.NEEDS_REVIEW.value
    assert result.policy_results[0].outcome == PolicyOutcome.NEEDS_REVIEW.value
    semantic_result = result.policy_results[0].findings[-1]
    assert semantic_result.outcome == PolicyOutcome.NEEDS_REVIEW.value


def test_deterministic_invariant_requires_supported_condition() -> None:
    policy = _policy({"invariants": [{"id": "missing_condition"}]})

    with pytest.raises(EvaluationConfigurationError, match="requires condition"):
        EvaluationService.evaluate(_inputs(policy))


def test_active_policy_without_invariants_is_not_reported_as_pass() -> None:
    result = EvaluationService.evaluate(_inputs(_policy({})))

    assert result.overall_outcome == EvaluationOverallOutcome.NEEDS_REVIEW.value
    assert result.status == "partial"
    assert (
        result.policy_results[0].outcome == PolicyOutcome.NOT_APPLICABLE.value
    )
