# System Overview

## Trust boundaries

- **Untrusted input:** transcripts, call metadata, tool outputs, and model responses.
- **Trusted enforcement:** deterministic policy engine and invariant checks.
- **Advisory evaluation:** semantic model outputs, which must be validated and cannot weaken hard rules.
- **Audit boundary:** persisted records identify input version, policy version, evaluator version, timestamps, and evidence.

## High-level flow

```text
Call Ingestion -> Persistence -> Audit Event + Evaluation Job -> Evaluation Worker -> Results + Audit
```

1. Receive call metadata and optional transcript segments (`POST /api/v1/calls`) scoped by workspace context.
2. Validate schema, tenant scope, timestamps, duration consistency, and idempotency (`Idempotency-Key` / `external_call_id` + SHA-256 request fingerprint).
3. Persist call, ordered transcript segments, append-only `AuditEvent`, and a pending `EvaluationJob` atomically in PostgreSQL. *(Stage 3 stops here; call ingestion never fabricates evaluation verdicts or marks calls as evaluated.)*
4. **Evaluation worker:**
   - Atomically claim PostgreSQL jobs with `FOR UPDATE SKIP LOCKED`, renew/recover leases, and audit retries or terminal failures.
   - Evaluate active immutable policy versions against the call transcript. Literal deterministic conditions support `must_contain` and `must_not_contain`, with optional speaker filtering and original transcript offsets retained in evidence. Absence-based checks require a non-empty available transcript; incomplete input yields `needs_review`.
   - Persist evaluation runs, policy results, findings, evidence spans, call status, job completion, and audit events in one transaction after rechecking live claim ownership.
   - Semantic and hybrid invariants that require an unavailable semantic provider produce `needs_review`; they never become an automatic pass and cannot override deterministic violations.

## Key design rule

The LLM is an evaluator, not the policy authority. A model timeout, malformed response, or low-confidence result must be represented as an evaluation error or review-required outcome, never as an automatic pass for a mandatory policy.

## Initial service boundaries

- Web console
- API and authentication boundary
- Ingestion and normalization
- Evaluation orchestrator
- Deterministic policy engine
- Semantic evaluator adapter
- Audit/evidence persistence
- Metrics and reporting

The first implementation may deploy as a modular monolith. Split services only when measured throughput, independent scaling, or fault isolation justifies the added operational cost.
