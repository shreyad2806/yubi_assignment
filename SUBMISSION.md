# Problem 4 — AI Voice Agent Safety & Invariant Verification

**Candidate Name:** Shreya Dubey  
**Institution & Roll Identifier:** VIT Bhopal University | [Roll Number]  
**GitHub Repository Link:** https://github.com/shreyad2806/yubi_assignment  
**Target Commit Hash:** [Freeze SHA before submission]

## 1. Problem Definition

VoiceGuard audits autonomous voice-agent conversations against safety policies. It ingests call metadata and transcripts, evaluates versioned invariants, and persists explainable findings and evidence. The 100,000-calls/day figure is a design target, not a claimed production measurement.

## 2. Solution and Use Case

A workspace-scoped call is ingested with transcript segments and an evaluation job. PostgreSQL-backed workers claim jobs using row locking, execute deterministic checks, and persist runs, policy outcomes, findings, evidence spans, and audit events. Semantic or hybrid policies without a configured evaluator return `needs_review`; they are never silently treated as passing. Immutable policy versions and input/policy hashes support replay and auditability.

## 3. Evaluator Walkthrough

1. Start PostgreSQL, apply migrations, start the API and web app, and run a worker in drain or continuous mode (commands are in the repository README).
2. Open **Try VoiceGuard** in the web console.
3. Select an active agent from the current workspace.
4. Download or upload one of the synthetic CSV datasets: Basic Safety (10 calls), Adversarial Scenarios (20 calls), or Mixed Benchmark (100 calls).
5. Run the import. The API validates the complete CSV before creating calls, scopes agent lookup and all records to the supplied workspace, and queues jobs.
6. Watch persisted evaluation progress and outcomes. Open Calls, Evaluations, and findings to inspect transcripts and evidence.

CSV uploads are limited to 5 MiB and 100 calls. The schema is documented in `data/samples/README.md`. All sample data is synthetic and contains no personal information.

## 4. System Architecture

- **Frontend:** Next.js App Router, TypeScript, Tailwind CSS; typed API access and explicit loading/error/empty states.
- **API:** FastAPI and Pydantic v2; workspace context is enforced through `X-Workspace-ID`.
- **Persistence:** PostgreSQL with SQLAlchemy async and Alembic migrations.
- **Queue:** PostgreSQL evaluation jobs claimed with `FOR UPDATE SKIP LOCKED`, leases, retries, and stale-owner protection.
- **Evaluation:** deterministic invariant engine; semantic/hybrid work remains review-required until a provider is configured.
- **Audit:** evaluation runs, policy outcomes, findings, evidence spans, and audit events are persisted.

## 5. Invariants and Edge Conditions

- Hard deterministic invariants cannot be overridden by semantic output.
- Missing, malformed, or failed semantic evaluation is not a pass.
- Policy versions are immutable; corrections append a new version.
- Call ingestion is workspace-scoped and idempotent; changed payloads under a reused key conflict.
- CSV files are fully parsed and validated before ingestion; duplicate IDs within a file, malformed rows, and agents outside the workspace are rejected.
- Integration tests cover tenant isolation and ingestion validation; worker tests cover retries, concurrency, stale claims, and persistence behavior.

## 6. Benchmarks and Performance

The sample CSVs are functional synthetic evaluation fixtures, not a statistically labelled benchmark. Do not report throughput, p50/p95/p99 latency, precision, recall, or false-positive rates until the benchmark harness has been run on a recorded environment and labelled test set. The dashboard displays persisted evaluation counts and per-run durations only; it does not imply production performance.

## 7. Trade-Offs and Scalability Limits

A PostgreSQL queue avoids an additional broker and is appropriate for this demonstrator; queue contention and database write amplification must be measured under larger concurrent workloads. CSV import is intentionally bounded to 100 calls and 5 MiB per request. At higher volumes, use a durable import-batch record and chunked background ingestion while retaining workspace-scoped idempotency. Semantic evaluation is adapter-based and is not represented as active when no provider is configured.

## 8. AI Assistance Audit Log

AI assistants were used for implementation planning, code drafting, test-case suggestions, debugging, and documentation. Generated changes were reviewed against repository contracts and deterministic safety requirements. A concrete defect encountered during development was an unsupported evaluation trigger value in synthetic seed jobs; the worker rejected it rather than silently passing the calls. The trigger was corrected to the supported `batch` enum, and seed repair/re-evaluation logic was added. Tool-assisted code must be validated with the repository test suite before final submission.
