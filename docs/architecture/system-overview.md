# System Overview

## Trust boundaries

- **Untrusted input:** transcripts, call metadata, tool outputs, and model responses.
- **Trusted enforcement:** deterministic policy engine and invariant checks.
- **Advisory evaluation:** semantic model outputs, which must be validated and cannot weaken hard rules.
- **Audit boundary:** persisted records identify input version, policy version, evaluator version, timestamps, and evidence.

## High-level flow

```text
Call Ingestion -> Persistence -> Audit Event + Evaluation Job -> Future Evaluation Worker
```

1. Receive call metadata and optional transcript segments (`POST /api/v1/calls`) scoped by workspace context.
2. Validate schema, tenant scope, timestamps, duration consistency, and idempotency (`Idempotency-Key` / `external_call_id` + SHA-256 request fingerprint).
3. Persist call, ordered transcript segments, append-only `AuditEvent`, and a pending `EvaluationJob` atomically in PostgreSQL. *(Stage 3 stops here; call ingestion never fabricates evaluation verdicts or marks calls as evaluated.)*
4. **Future evaluation worker (not yet implemented in Stage 3):**
   - Normalize transcript while preserving original segment offsets.
   - Run deterministic policy checks.
   - Run semantic evaluators for contextual policies.
   - Validate evaluator output against a strict result schema.
   - Merge findings, apply severity and confidence rules, and enforce mandatory invariants.
   - Persist evaluation, findings, evidence, and audit metadata.
   - Publish aggregate metrics and make results available to the console.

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
