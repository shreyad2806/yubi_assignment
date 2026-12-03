# Domain Model (Initial Contract)

## Core entities

- **Tenant:** organizational boundary for calls, policies, users, and reports.
- **Call:** one voice-agent interaction, identified by a stable external or generated ID.
- **TranscriptSegment:** ordered utterance with speaker, text, timestamps, and optional channel metadata.
- **Policy:** versioned statement of an auditable requirement.
- **PolicyVersion:** immutable policy definition used by an evaluation.
- **EvaluationRun:** execution metadata, status, evaluator versions, timing, and input references.
- **Finding:** policy outcome with severity, status, confidence where relevant, and explanation.
- **EvidenceSpan:** transcript segment/time range supporting a finding.
- **AuditEvent:** append-only record of configuration changes and evaluation lifecycle transitions.

## Finding outcome vocabulary

- `pass`
- `violation`
- `needs_review`
- `not_applicable`
- `evaluation_error`

A missing evaluator result is not equivalent to `pass`.

## Idempotency and ordering

Ingestion should accept an idempotency key scoped to tenant and source. Transcript segments retain source sequence and timestamps. Out-of-order segments must be detected and handled explicitly rather than silently reordered without recording the normalization decision.

## Privacy

Use synthetic call transcripts for the demo. Production design should minimize stored personal data, apply tenant isolation, redact configured sensitive spans, and enforce retention controls.
