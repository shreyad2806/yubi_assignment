# VoiceGuard

Continuous safety auditing and invariant verification for autonomous voice agents.

> Yubi Engineering Campus Challenge — Problem 4: AI Voice Agent Safety & Invariant Verification

VoiceGuard is designed as an auditable evaluation platform for voice-agent conversations. It combines deterministic policy checks for hard constraints with semantic analysis for contextual risks, and records explainable evidence for every finding.

## Repository status

This repository starts with the project architecture, interface contracts, and frontend workspace. Backend services and evaluation pipelines will be implemented in subsequent increments.

## Planned architecture

- **Web console** — operations dashboard, call explorer, policy configuration, evaluation runs, and audit evidence.
- **API layer** — typed REST endpoints and health/readiness surfaces.
- **Ingestion** — accepts call metadata, transcript segments, and evaluation events.
- **Evaluation orchestration** — runs deterministic checks and semantic evaluators.
- **Policy engine** — versioned policy rules, severity, and invariant enforcement.
- **Evidence & audit** — immutable evaluation records, evidence spans, explanations, and replay.
- **Metrics** — throughput, latency percentiles, precision/recall, false-positive rate, and violation trends.

## Intended repository layout

```text
voiceguard/
├── apps/
│   └── web/                 # Next.js operations console (frontend)
├── services/
│   └── api/                 # FastAPI service (backend; staged)
├── packages/
│   └── contracts/           # Shared API schemas and domain contracts
├── docs/
│   ├── architecture/
│   ├── product/
│   └── decisions/
├── data/
│   └── samples/              # Synthetic, non-sensitive sample fixtures
├── scripts/
├── tests/
│   ├── contract/
│   ├── integration/
│   ├── performance/
│   └── invariants/
├── .github/workflows/
├── docker/
├── .env.example
├── Makefile
└── README.md
```

## Evaluator quickstart

The web console includes a **Try VoiceGuard** workflow for importing reproducible synthetic call datasets. Download one of the CSV files in [data/samples](data/samples/README.md), choose an active agent in the current workspace, and submit it from the quickstart page. Imports are validated before writes, scoped to the selected workspace, and queued for asynchronous evaluation. The UI polls persisted call/evaluation states; it does not invent verdicts.

CSV import limits: 5 MiB and 100 calls per upload. Required columns and semantics are documented in [data/samples/README.md](data/samples/README.md). The sample data is synthetic and is not a production benchmark.

## Frontend

The web console is a Next.js App Router application. See [docs/product/frontend-design.md](docs/product/frontend-design.md) for the implementation brief and screen-level requirements.

## Backend (planned)

Python 3.12 + FastAPI, Pydantic models, PostgreSQL for durable records, and Redis only where it provides a clear queue/cache use case. Provider-specific LLM integrations must sit behind an adapter and must never be the sole enforcement mechanism for hard safety invariants.

## Local development

Frontend: see [apps/web/README.md](apps/web/README.md) (`cd apps/web && npm install && npm run dev`). Backend run instructions will be added when the API is implemented.

## Engineering principles

1. **Fail closed on hard invariants:** inability to evaluate a mandatory safety rule must never be silently treated as safe.
2. **Separate deterministic and semantic checks:** deterministic policy decisions are not delegated to an LLM.
3. **Evidence first:** every finding includes the policy version, evaluator, evidence span, and reason.
4. **Replayability:** evaluations are tied to input and policy versions.
5. **Honest benchmarks:** synthetic workload results are labelled as such; no production-scale claim without measurement.
6. **Privacy by design:** use synthetic transcripts in the demo; redact or minimize personal data in real inputs.

## Status

- [x] Workspace-scoped backend API and domain model
- [x] Deterministic evaluation engine and PostgreSQL worker queue
- [x] Dashboard, calls, evaluations, policies, audit, and settings screens backed by API data
- [x] Synthetic demo seed and verification scripts
- [x] Evaluator quickstart with downloadable CSV datasets, validation, ingestion, and persisted evaluation progress
- [ ] Run and record the final performance benchmark on the submission environment
