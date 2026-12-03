# System Overview

## Trust boundaries

- **Untrusted input:** transcripts, call metadata, tool outputs, and model responses.
- **Trusted enforcement:** deterministic policy engine and invariant checks.
- **Advisory evaluation:** semantic model outputs, which must be validated and cannot weaken hard rules.
- **Audit boundary:** persisted records identify input version, policy version, evaluator version, timestamps, and evidence.

## High-level flow

1. Receive call metadata and transcript segments.
2. Validate schema, tenant scope, timestamps, and idempotency key.
3. Normalize transcript while preserving original segment offsets.
4. Run deterministic policy checks.
5. Run semantic evaluators for contextual policies.
6. Validate evaluator output against a strict result schema.
7. Merge findings, apply severity and confidence rules, and enforce mandatory invariants.
8. Persist evaluation, findings, evidence, and audit metadata.
9. Publish aggregate metrics and make results available to the console.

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
