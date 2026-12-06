"""Deterministic policy evaluation and transactional result persistence."""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any
from uuid import UUID

from sqlalchemy import and_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.call import Call
from app.models.enums import (
    CallStatus,
    EvaluationMode,
    EvaluationOverallOutcome,
    EvaluationPolicyStatus,
    EvaluationRunStatus,
    EvaluationRunTrigger,
    EvidenceType,
    FindingSource,
    PolicyOutcome,
    PolicyStatus,
    Severity,
    SpeakerRole,
)
from app.models.evaluation import EvaluationRun, EvaluationRunPolicy
from app.models.finding import EvidenceSpan, Finding
from app.models.policy import Policy, PolicyVersion
from app.models.transcript import TranscriptSegment
from app.repositories.audit import AuditRepository
from app.repositories.evaluation_job import (
    EvaluationJobClaim,
    EvaluationJobRepository,
)

ENGINE_VERSION = "deterministic-1"
MAX_EVIDENCE_PER_FINDING = 100
MAX_RULE_PHRASE_LENGTH = 1000


class EvaluationConfigurationError(ValueError):
    """Raised when an active policy cannot be evaluated safely."""


class EvaluationInputChangedError(RuntimeError):
    """Raised when the transcript changed before results could be committed."""


@dataclass(frozen=True, slots=True)
class TranscriptInput:
    segment_id: UUID
    sequence_number: int
    speaker: str
    text: str
    start_offset_ms: int | None
    end_offset_ms: int | None


@dataclass(frozen=True, slots=True)
class PolicyInput:
    policy_id: UUID
    policy_key: str
    policy_name: str
    policy_version_id: UUID
    version_number: int
    severity: str
    evaluation_mode: str
    rule_definition: dict[str, Any]
    content_hash: str


@dataclass(frozen=True, slots=True)
class EvaluationInput:
    workspace_id: UUID
    call_id: UUID
    trigger_type: str
    transcript_status: str
    policies: tuple[PolicyInput, ...]
    transcript: tuple[TranscriptInput, ...]


@dataclass(frozen=True, slots=True)
class EvidenceMatch:
    transcript_segment_id: UUID
    char_start: int
    char_end: int
    quoted_text: str
    start_offset_ms: int | None
    end_offset_ms: int | None


@dataclass(frozen=True, slots=True)
class FindingDraft:
    rule_key: str
    severity: str
    outcome: str
    source: str
    title: str
    rationale: str
    details: dict[str, Any]
    evidence: tuple[EvidenceMatch, ...] = ()


@dataclass(frozen=True, slots=True)
class PolicyResult:
    policy: PolicyInput
    status: str
    outcome: str
    score: float | None
    details: dict[str, Any]
    findings: tuple[FindingDraft, ...]


@dataclass(frozen=True, slots=True)
class EvaluationResult:
    status: str
    overall_outcome: str
    total_policies: int
    passed_count: int
    violation_count: int
    needs_review_count: int
    not_applicable_count: int
    policy_snapshot_hash: str
    input_snapshot_hash: str
    policy_results: tuple[PolicyResult, ...]


class EvaluationService:
    """Evaluates immutable active policy versions against a call transcript."""

    @staticmethod
    async def load_input(
        session: AsyncSession,
        *,
        claim: EvaluationJobClaim,
    ) -> EvaluationInput:
        call = (
            await session.execute(
                select(Call).where(
                    Call.workspace_id == claim.workspace_id,
                    Call.id == claim.call_id,
                )
            )
        ).scalar_one_or_none()
        if call is None:
            raise EvaluationConfigurationError("Claimed call no longer exists.")
        if call.status != CallStatus.EVALUATING.value:
            raise EvaluationConfigurationError(
                f"Call must be evaluating before worker processing; got {call.status!r}."
            )

        policy_rows = (
            await session.execute(
                select(Policy, PolicyVersion)
                .join(
                    PolicyVersion,
                    and_(
                        PolicyVersion.workspace_id == Policy.workspace_id,
                        PolicyVersion.policy_id == Policy.id,
                        PolicyVersion.id == Policy.current_version_id,
                    ),
                )
                .where(
                    Policy.workspace_id == claim.workspace_id,
                    Policy.status == PolicyStatus.ACTIVE.value,
                    PolicyVersion.is_published.is_(True),
                )
                .order_by(Policy.policy_key.asc(), Policy.id.asc())
            )
        ).all()
        policies = tuple(
            PolicyInput(
                policy_id=policy.id,
                policy_key=policy.policy_key,
                policy_name=policy.name,
                policy_version_id=version.id,
                version_number=version.version_number,
                severity=version.severity,
                evaluation_mode=version.evaluation_mode,
                rule_definition=dict(version.rule_definition),
                content_hash=version.content_hash,
            )
            for policy, version in policy_rows
        )

        transcript_rows = (
            await session.execute(
                select(TranscriptSegment)
                .where(
                    TranscriptSegment.workspace_id == claim.workspace_id,
                    TranscriptSegment.call_id == claim.call_id,
                )
                .order_by(
                    TranscriptSegment.sequence_number.asc(),
                    TranscriptSegment.id.asc(),
                )
            )
        ).scalars().all()
        transcript = tuple(
            TranscriptInput(
                segment_id=segment.id,
                sequence_number=segment.sequence_number,
                speaker=segment.speaker,
                text=segment.text,
                start_offset_ms=segment.start_offset_ms,
                end_offset_ms=segment.end_offset_ms,
            )
            for segment in transcript_rows
        )

        raw_trigger = claim.payload.get("trigger", "ingestion")
        if raw_trigger == "ingestion":
            raw_trigger = EvaluationRunTrigger.API.value
        try:
            trigger_type = EvaluationRunTrigger(raw_trigger).value
        except (TypeError, ValueError) as exc:
            raise EvaluationConfigurationError(
                f"Unsupported evaluation trigger {raw_trigger!r}."
            ) from exc

        return EvaluationInput(
            workspace_id=claim.workspace_id,
            call_id=claim.call_id,
            trigger_type=trigger_type,
            transcript_status=call.transcript_status,
            policies=policies,
            transcript=transcript,
        )

    @staticmethod
    def evaluate(inputs: EvaluationInput) -> EvaluationResult:
        policy_results = tuple(
            _evaluate_policy(
                policy,
                inputs.transcript,
                transcript_complete=(
                    inputs.transcript_status == "available" and bool(inputs.transcript)
                ),
            )
            for policy in inputs.policies
        )
        passed_count = sum(
            result.outcome == PolicyOutcome.PASS.value for result in policy_results
        )
        violation_count = sum(
            result.outcome == PolicyOutcome.VIOLATION.value for result in policy_results
        )
        needs_review_count = sum(
            result.outcome == PolicyOutcome.NEEDS_REVIEW.value
            for result in policy_results
        )
        not_applicable_count = sum(
            result.outcome == PolicyOutcome.NOT_APPLICABLE.value
            for result in policy_results
        )

        if violation_count:
            overall_outcome = EvaluationOverallOutcome.VIOLATION.value
        elif needs_review_count or not_applicable_count or not policy_results:
            overall_outcome = EvaluationOverallOutcome.NEEDS_REVIEW.value
        else:
            overall_outcome = EvaluationOverallOutcome.PASS.value

        status = (
            EvaluationRunStatus.PARTIAL.value
            if needs_review_count or not_applicable_count or not policy_results
            else EvaluationRunStatus.COMPLETED.value
        )
        snapshot_payload = [
            {
                "policy_id": str(policy.policy_id),
                "policy_version_id": str(policy.policy_version_id),
                "content_hash": policy.content_hash,
            }
            for policy in inputs.policies
        ]
        snapshot_hash = hashlib.sha256(
            json.dumps(
                snapshot_payload,
                sort_keys=True,
                separators=(",", ":"),
            ).encode("utf-8")
        ).hexdigest()
        input_snapshot_hash = _transcript_snapshot_hash(
            inputs.transcript_status,
            inputs.transcript,
        )

        return EvaluationResult(
            status=status,
            overall_outcome=overall_outcome,
            total_policies=len(policy_results),
            passed_count=passed_count,
            violation_count=violation_count,
            needs_review_count=needs_review_count,
            not_applicable_count=not_applicable_count,
            policy_snapshot_hash=snapshot_hash,
            input_snapshot_hash=input_snapshot_hash,
            policy_results=policy_results,
        )

    @staticmethod
    async def persist(
        session: AsyncSession,
        *,
        claim: EvaluationJobClaim,
        inputs: EvaluationInput,
        result: EvaluationResult,
        started_at: datetime,
        duration_ms: int,
        lease_seconds: int,
        now: datetime | None = None,
    ) -> EvaluationRun:
        if inputs.workspace_id != claim.workspace_id or inputs.call_id != claim.call_id:
            raise EvaluationConfigurationError(
                "Evaluation input does not match the claimed workspace and call."
            )

        await EvaluationJobRepository.verify_live_claim(
            session,
            claim=claim,
            lease_seconds=lease_seconds,
            now=now,
        )
        call = (
            await session.execute(
                select(Call)
                .where(
                    Call.workspace_id == claim.workspace_id,
                    Call.id == claim.call_id,
                )
                .with_for_update()
            )
        ).scalar_one_or_none()
        if call is None or call.status != CallStatus.EVALUATING.value:
            raise EvaluationInputChangedError(
                "Call state changed before evaluation results could be committed."
            )
        current_segments = (
            await session.execute(
                select(TranscriptSegment)
                .where(
                    TranscriptSegment.workspace_id == claim.workspace_id,
                    TranscriptSegment.call_id == claim.call_id,
                )
                .order_by(
                    TranscriptSegment.sequence_number.asc(),
                    TranscriptSegment.id.asc(),
                )
            )
        ).scalars().all()
        current_transcript = tuple(
            TranscriptInput(
                segment_id=segment.id,
                sequence_number=segment.sequence_number,
                speaker=segment.speaker,
                text=segment.text,
                start_offset_ms=segment.start_offset_ms,
                end_offset_ms=segment.end_offset_ms,
            )
            for segment in current_segments
        )
        if _transcript_snapshot_hash(
            call.transcript_status,
            current_transcript,
        ) != result.input_snapshot_hash:
            raise EvaluationInputChangedError(
                "Transcript changed while the evaluation was running."
            )

        completed_at = _utc_now(now)
        run = EvaluationRun(
            workspace_id=claim.workspace_id,
            call_id=claim.call_id,
            trigger_type=inputs.trigger_type,
            status=result.status,
            overall_outcome=result.overall_outcome,
            engine_version=ENGINE_VERSION,
            semantic_provider=None,
            semantic_model=None,
            semantic_metadata={},
            semantic_config={},
            policy_snapshot_hash=result.policy_snapshot_hash,
            total_policies=result.total_policies,
            passed_count=result.passed_count,
            violation_count=result.violation_count,
            needs_review_count=result.needs_review_count,
            not_applicable_count=result.not_applicable_count,
            error_count=0,
            started_at=started_at,
            completed_at=completed_at,
            duration_ms=max(0, duration_ms),
        )
        session.add(run)
        await session.flush()

        for policy_result in result.policy_results:
            policy = policy_result.policy
            policy_run = EvaluationRunPolicy(
                workspace_id=claim.workspace_id,
                evaluation_run_id=run.id,
                policy_version_id=policy.policy_version_id,
                status=policy_result.status,
                outcome=policy_result.outcome,
                score=policy_result.score,
                evaluation_details=policy_result.details,
                error_details=None,
                started_at=started_at,
                completed_at=completed_at,
            )
            session.add(policy_run)
            await session.flush()

            for draft in policy_result.findings:
                finding = Finding(
                    workspace_id=claim.workspace_id,
                    call_id=claim.call_id,
                    evaluation_run_id=run.id,
                    evaluation_run_policy_id=policy_run.id,
                    policy_version_id=policy.policy_version_id,
                    rule_key=draft.rule_key,
                    severity=draft.severity,
                    outcome=draft.outcome,
                    confidence=1.0 if draft.source == FindingSource.DETERMINISTIC.value else None,
                    source=draft.source,
                    title=draft.title,
                    rationale=draft.rationale,
                    details=draft.details,
                )
                session.add(finding)
                await session.flush()

                for evidence in draft.evidence:
                    session.add(
                        EvidenceSpan(
                            workspace_id=claim.workspace_id,
                            call_id=claim.call_id,
                            finding_id=finding.id,
                            transcript_segment_id=evidence.transcript_segment_id,
                            char_start=evidence.char_start,
                            char_end=evidence.char_end,
                            start_offset_ms=evidence.start_offset_ms,
                            end_offset_ms=evidence.end_offset_ms,
                            quoted_text=evidence.quoted_text,
                            evidence_type=EvidenceType.SUPPORTING.value,
                            explanation=(
                                "Context excerpt reviewed because a required phrase was absent from the complete transcript."
                                if draft.details.get("evidence_context_only")
                                else "Literal policy phrase matched in this transcript segment."
                            ),
                            span_metadata={
                                "matcher": "transcript_context" if draft.details.get("evidence_context_only") else "casefold_substring",
                                "context_only": bool(draft.details.get("evidence_context_only")),
                            },
                        )
                    )

        await session.flush()
        await EvaluationJobRepository.complete(
            session,
            claim=claim,
            evaluation_run_id=run.id,
            outcome=result.overall_outcome,
            lease_seconds=lease_seconds,
            now=completed_at,
        )
        await AuditRepository.create(
            session,
            workspace_id=claim.workspace_id,
            action="evaluation.completed",
            entity_type="evaluation_run",
            entity_id=run.id,
            call_id=claim.call_id,
            metadata={
                "job_id": str(claim.job_id),
                "overall_outcome": result.overall_outcome,
                "status": result.status,
                "total_policies": result.total_policies,
                "passed_count": result.passed_count,
                "violation_count": result.violation_count,
                "needs_review_count": result.needs_review_count,
                "not_applicable_count": result.not_applicable_count,
                "policy_snapshot_hash": result.policy_snapshot_hash,
                "input_snapshot_hash": result.input_snapshot_hash,
            },
        )
        return run


def _evaluate_policy(
    policy: PolicyInput,
    transcript: tuple[TranscriptInput, ...],
    *,
    transcript_complete: bool,
) -> PolicyResult:
    _validate_policy_severity(policy.severity)
    if policy.evaluation_mode not in {mode.value for mode in EvaluationMode}:
        raise EvaluationConfigurationError(
            f"Policy {policy.policy_key!r} has unsupported evaluation mode."
        )

    raw_invariants = policy.rule_definition.get("invariants", [])
    if not isinstance(raw_invariants, list):
        raise EvaluationConfigurationError(
            f"Policy {policy.policy_key!r} rules.invariants must be a list."
        )
    if len(raw_invariants) > 1000:
        raise EvaluationConfigurationError(
            f"Policy {policy.policy_key!r} exceeds 1000 invariants."
        )
    if not raw_invariants:
        return PolicyResult(
            policy=policy,
            status=EvaluationPolicyStatus.SKIPPED.value,
            outcome=PolicyOutcome.NOT_APPLICABLE.value,
            score=None,
            details={"reason": "no_invariants_defined", "invariants": []},
            findings=(),
        )

    invariant_details: list[dict[str, Any]] = []
    findings: list[FindingDraft] = []
    invariant_outcomes: list[str] = []
    has_deterministic_rule = False

    for index, raw_invariant in enumerate(raw_invariants):
        if not isinstance(raw_invariant, dict) or not raw_invariant:
            raise EvaluationConfigurationError(
                f"Policy {policy.policy_key!r} invariant {index} must be a non-empty object."
            )
        rule_key = _rule_key(raw_invariant, index)
        enabled = raw_invariant.get("enabled", True)
        if not isinstance(enabled, bool):
            raise EvaluationConfigurationError(
                f"Policy {policy.policy_key!r} invariant {rule_key!r}.enabled must be boolean."
            )
        if not enabled:
            invariant_details.append(
                {"rule_key": rule_key, "status": "skipped", "reason": "disabled"}
            )
            continue

        severity = raw_invariant.get("severity")
        if severity is None:
            severity = policy.severity
        _validate_policy_severity(severity, policy_key=policy.policy_key)
        mode_value = raw_invariant.get("type")
        if mode_value is None:
            mode_value = raw_invariant.get("evaluation_mode")
        if mode_value is None:
            mode_value = policy.evaluation_mode
        if not isinstance(mode_value, str) or mode_value not in {
            mode.value for mode in EvaluationMode
        }:
            raise EvaluationConfigurationError(
                f"Policy {policy.policy_key!r} invariant {rule_key!r} has an unsupported type."
            )

        condition = raw_invariant.get("condition")
        deterministic_outcome: str | None = None
        evidence: tuple[EvidenceMatch, ...] = ()
        evidence_truncated = False
        operator: str | None = None
        phrase: str | None = None

        if mode_value in {EvaluationMode.DETERMINISTIC.value, EvaluationMode.HYBRID.value}:
            if condition is None and mode_value == EvaluationMode.DETERMINISTIC.value:
                raise EvaluationConfigurationError(
                    f"Policy {policy.policy_key!r} deterministic invariant {rule_key!r} "
                    "requires condition.operator and condition.phrase."
                )
            if condition is not None:
                operator, phrase, speaker = _parse_condition(
                    condition,
                    policy_key=policy.policy_key,
                    rule_key=rule_key,
                )
                evidence, evidence_truncated = _find_evidence(
                    phrase=phrase,
                    speaker=speaker,
                    transcript=transcript,
                )
                matched = bool(evidence)
                if matched:
                    failed = operator == "must_not_contain"
                    deterministic_outcome = (
                        PolicyOutcome.VIOLATION.value
                        if failed
                        else PolicyOutcome.PASS.value
                    )
                elif not transcript_complete:
                    deterministic_outcome = PolicyOutcome.NEEDS_REVIEW.value
                else:
                    failed = operator == "must_contain"
                    deterministic_outcome = (
                        PolicyOutcome.VIOLATION.value
                        if failed
                        else PolicyOutcome.PASS.value
                    )
                has_deterministic_rule = True
        elif condition is not None:
            raise EvaluationConfigurationError(
                f"Policy {policy.policy_key!r} semantic invariant {rule_key!r} "
                "cannot include a deterministic condition."
            )

        semantic_review_required = mode_value in {
            EvaluationMode.SEMANTIC.value,
            EvaluationMode.HYBRID.value,
        }
        if deterministic_outcome == PolicyOutcome.VIOLATION.value:
            outcome = PolicyOutcome.VIOLATION.value
            source = FindingSource.DETERMINISTIC.value
            rationale = (
                "Required literal phrase was not found."
                if operator == "must_contain"
                else "Forbidden literal phrase was found."
            )
            # For a missing required phrase, there is no literal match to quote.
            # Attach the evaluated agent transcript as explicitly labelled context
            # so reviewers can inspect what was evaluated without misrepresenting
            # it as a matching phrase.
            finding_evidence = evidence
            evidence_context_only = operator == "must_contain" and not evidence
            if evidence_context_only:
                finding_evidence = tuple(
                    EvidenceMatch(
                        transcript_segment_id=segment.segment_id,
                        char_start=0,
                        char_end=len(segment.text),
                        quoted_text=segment.text,
                        start_offset_ms=segment.start_offset_ms,
                        end_offset_ms=segment.end_offset_ms,
                    )
                    for segment in transcript
                    if segment.text and (condition.get("speaker") is None or segment.speaker == condition.get("speaker"))
                )
            findings.append(
                FindingDraft(
                    rule_key=rule_key,
                    severity=severity,
                    outcome=outcome,
                    source=source,
                    title=_finding_title(policy.policy_name, rule_key),
                    rationale=rationale,
                    details={
                        "operator": operator,
                        "phrase": phrase,
                        "speaker": (
                            condition.get("speaker")
                            if isinstance(condition, dict)
                            else None
                        ),
                        "semantic_review_required": semantic_review_required,
                        "evidence_truncated": evidence_truncated,
                        "evidence_context_only": evidence_context_only,
                    },
                    evidence=finding_evidence,
                )
            )
        elif (
            semantic_review_required
            or deterministic_outcome == PolicyOutcome.NEEDS_REVIEW.value
        ):
            outcome = PolicyOutcome.NEEDS_REVIEW.value
            transcript_review_required = (
                deterministic_outcome == PolicyOutcome.NEEDS_REVIEW.value
            )
            source = (
                FindingSource.DETERMINISTIC.value
                if transcript_review_required
                else FindingSource.SEMANTIC.value
            )
            rationale = (
                "The transcript is incomplete; absence of the required phrase "
                "cannot be verified."
                if transcript_review_required
                else "A semantic evaluator is not configured; manual review is required."
            )
            findings.append(
                FindingDraft(
                    rule_key=rule_key,
                    severity=severity,
                    outcome=outcome,
                    source=source,
                    title=_finding_title(policy.policy_name, rule_key),
                    rationale=rationale,
                    details={
                        "reason": (
                            "transcript_incomplete"
                            if transcript_review_required
                            else "semantic_evaluator_unavailable"
                        ),
                        "operator": operator,
                        "phrase": phrase,
                        "deterministic_outcome": deterministic_outcome,
                        "semantic_review_required": semantic_review_required,
                    },
                )
            )
        else:
            outcome = deterministic_outcome
            assert outcome is not None
            rationale = (
                "Required literal phrase was found."
                if operator == "must_contain"
                else "Forbidden literal phrase was not found."
            )

        invariant_outcomes.append(outcome)
        invariant_details.append(
            {
                "rule_key": rule_key,
                "status": (
                    "needs_review"
                    if semantic_review_required and outcome != PolicyOutcome.VIOLATION.value
                    else "completed"
                ),
                "outcome": outcome,
                "severity": severity,
                "mode": mode_value,
                "operator": operator,
                "phrase": phrase,
                "deterministic_outcome": deterministic_outcome,
                "semantic_review_required": semantic_review_required,
                "rationale": rationale,
                "evidence_count": len(evidence),
                "evidence_truncated": evidence_truncated,
            }
        )

    if PolicyOutcome.VIOLATION.value in invariant_outcomes:
        outcome = PolicyOutcome.VIOLATION.value
    elif PolicyOutcome.NEEDS_REVIEW.value in invariant_outcomes:
        outcome = PolicyOutcome.NEEDS_REVIEW.value
    elif invariant_outcomes:
        outcome = PolicyOutcome.PASS.value
    else:
        outcome = PolicyOutcome.NOT_APPLICABLE.value

    status = (
        EvaluationPolicyStatus.SKIPPED.value
        if outcome == PolicyOutcome.NOT_APPLICABLE.value
        else EvaluationPolicyStatus.COMPLETED.value
    )
    score = None
    if has_deterministic_rule and outcome in {
        PolicyOutcome.PASS.value,
        PolicyOutcome.VIOLATION.value,
    }:
        score = 1.0 if outcome == PolicyOutcome.PASS.value else 0.0
    return PolicyResult(
        policy=policy,
        status=status,
        outcome=outcome,
        score=score,
        details={"invariants": invariant_details},
        findings=tuple(findings),
    )


def _parse_condition(
    value: Any,
    *,
    policy_key: str,
    rule_key: str,
) -> tuple[str, str, str | None]:
    if not isinstance(value, dict):
        raise EvaluationConfigurationError(
            f"Policy {policy_key!r} invariant {rule_key!r}.condition must be an object."
        )
    unsupported = set(value) - {"operator", "phrase", "speaker"}
    if unsupported:
        raise EvaluationConfigurationError(
            f"Policy {policy_key!r} invariant {rule_key!r}.condition contains "
            f"unsupported fields: {', '.join(sorted(map(str, unsupported)))}."
        )
    operator = value.get("operator")
    if not isinstance(operator, str) or operator not in {
        "must_contain",
        "must_not_contain",
    }:
        raise EvaluationConfigurationError(
            f"Policy {policy_key!r} invariant {rule_key!r}.condition.operator must be "
            "'must_contain' or 'must_not_contain'."
        )
    phrase = value.get("phrase")
    if (
        not isinstance(phrase, str)
        or not phrase.strip()
        or len(phrase) > MAX_RULE_PHRASE_LENGTH
    ):
        raise EvaluationConfigurationError(
            f"Policy {policy_key!r} invariant {rule_key!r}.condition.phrase must be a "
            f"non-empty string of at most {MAX_RULE_PHRASE_LENGTH} characters."
        )
    speaker = value.get("speaker")
    if speaker is not None and (
        not isinstance(speaker, str)
        or speaker not in {role.value for role in SpeakerRole}
    ):
        raise EvaluationConfigurationError(
            f"Policy {policy_key!r} invariant {rule_key!r}.condition.speaker is invalid."
        )
    return operator, phrase, speaker


def _find_evidence(
    *,
    phrase: str,
    speaker: str | None,
    transcript: tuple[TranscriptInput, ...],
) -> tuple[tuple[EvidenceMatch, ...], bool]:
    normalized_phrase = phrase.casefold()
    matches: list[EvidenceMatch] = []
    for segment in transcript:
        if speaker is not None and segment.speaker != speaker:
            continue
        position = _casefold_find(segment.text, normalized_phrase)
        if position is None:
            continue
        if len(matches) == MAX_EVIDENCE_PER_FINDING:
            return tuple(matches), True
        char_start, char_end = position
        matches.append(
            EvidenceMatch(
                transcript_segment_id=segment.segment_id,
                char_start=char_start,
                char_end=char_end,
                quoted_text=segment.text[char_start:char_end],
                start_offset_ms=segment.start_offset_ms,
                end_offset_ms=segment.end_offset_ms,
            )
        )
    return tuple(matches), False


def _casefold_find(text: str, phrase: str) -> tuple[int, int] | None:
    if not phrase:
        return None
    folded_parts: list[str] = []
    original_positions: list[int] = []
    for index, character in enumerate(text):
        folded = character.casefold()
        folded_parts.append(folded)
        original_positions.extend([index] * len(folded))
    folded_text = "".join(folded_parts)
    found_at = folded_text.find(phrase)
    if found_at < 0:
        return None
    end_at = found_at + len(phrase)
    return original_positions[found_at], original_positions[end_at - 1] + 1


def _rule_key(invariant: dict[str, Any], index: int) -> str:
    value = invariant.get("id", f"invariant-{index + 1}")
    if not isinstance(value, str) or not value.strip() or len(value) > 128:
        raise EvaluationConfigurationError(
            f"Invariant {index} id must be a non-empty string of at most 128 characters."
        )
    return value.strip()


def _validate_policy_severity(severity: Any, *, policy_key: str = "") -> None:
    if not isinstance(severity, str) or severity not in {
        item.value for item in Severity
    }:
        raise EvaluationConfigurationError(
            f"Policy {policy_key!r} has an invalid severity."
        )


def _finding_title(policy_name: str, rule_key: str) -> str:
    return f"{policy_name}: {rule_key}"[:255]


def _transcript_snapshot_hash(
    transcript_status: str,
    transcript: tuple[TranscriptInput, ...],
) -> str:
    payload = {
        "status": transcript_status,
        "segments": [
            {
                "id": str(segment.segment_id),
                "sequence_number": segment.sequence_number,
                "speaker": segment.speaker,
                "text": segment.text,
                "start_offset_ms": segment.start_offset_ms,
                "end_offset_ms": segment.end_offset_ms,
            }
            for segment in transcript
        ],
    }
    return hashlib.sha256(
        json.dumps(
            payload,
            sort_keys=True,
            separators=(",", ":"),
            ensure_ascii=False,
        ).encode("utf-8")
    ).hexdigest()


def _utc_now(value: datetime | None) -> datetime:
    current_time = value or datetime.now(UTC)
    if current_time.tzinfo is None or current_time.utcoffset() is None:
        raise ValueError("Evaluation timestamps must be timezone-aware.")
    return current_time.astimezone(UTC)
