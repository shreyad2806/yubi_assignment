# VoiceGuard — AI Voice Agent Safety & Invariant Verification

**VoiceGuard is an AI voice agent guardrails, safety evaluation, and invariant verification platform** built for the Yubi Engineering Campus Challenge (Problem 4). It helps teams inspect autonomous voice-agent conversations, enforce non-negotiable safety rules, detect policy violations, and trace every decision to transcript evidence.

> **Search topics:** AI voice agent safety, voice AI guardrails, LLM agent evaluation, autonomous AI agents, AI safety, invariant verification, deterministic policy engine, conversation intelligence, transcript analysis, policy-as-code, explainable AI, evidence-based auditing, human-in-the-loop review, FastAPI, Next.js, PostgreSQL, Python, TypeScript.

## What VoiceGuard does

VoiceGuard ingests voice-call metadata and transcript segments, evaluates each call against versioned workspace policies, and stores explainable outcomes and evidence. The operations console exposes calls, evaluation runs, policies, findings, and audit history using live API data.

- **Deterministic safety guardrails:** enforce literal must-contain and must-not-contain invariants independently of an LLM.
- **Fail-closed evaluation:** provider errors and unsupported semantic checks do not silently become a pass; uncertain cases remain reviewable.
- **Evidence-backed violations:** persist the matched policy version, transcript evidence spans, offsets, rationale, and outcome.
- **Versioned policy-as-code:** publish immutable policy versions and activate or archive policies with an audit trail.
- **Durable asynchronous processing:** PostgreSQL-backed evaluation jobs claimed with `FOR UPDATE SKIP LOCKED`, leases, retry limits, and stale-worker protection.
- **Workspace isolation:** API queries and ingestion are scoped to the active workspace.
- **Idempotent ingestion:** repeated requests and repeated CSV imports reuse matching calls rather than creating duplicate call records.
- **Evaluation observability:** inspect call status, pass/violation/needs-review outcomes, evaluation duration, trends, findings, and audit events.

## Architecture

```text
Next.js operations console
        |
        | workspace-scoped REST API
        v
FastAPI + Pydantic
        |
        +---- Call ingestion ---- Transcript segments
        |             |
        |             +---- PostgreSQL evaluation_jobs
        |                              |
        |                              v
        |                       Evaluation worker
        |                              |
        |                       Versioned policies
        |                              |
        |                  Deterministic invariant engine
        |                              |
        |                  Evaluation runs + findings
        |                              |
        +---------------------- Evidence spans + audit events
                                       |
                                  PostgreSQL
```

**Safety boundary:** deterministic invariants are not delegated to an LLM. Semantic/hybrid policies without a configured evaluator return an explicit review state rather than being represented as verified. The current demo is focused on reproducible deterministic checks; it does not claim a production semantic model integration.

## Technology stack

| Layer | Technologies |
|---|---|
| Frontend | Next.js App Router, React, TypeScript, Tailwind CSS |
| Backend API | Python 3.12, FastAPI, Pydantic v2 |
| Persistence | PostgreSQL, SQLAlchemy async, asyncpg |
| Migrations | Alembic |
| Background processing | PostgreSQL job queue, `FOR UPDATE SKIP LOCKED`, worker leases and retries |
| Quality | pytest, PostgreSQL integration tests, Vitest, ESLint, TypeScript |
| Runtime | Docker, Docker Compose, uv, npm |

## Application routes

| Route | Purpose |
|---|---|
| `/` | Workspace dashboard, KPI summaries, trends, and critical findings |
| `/try-voiceguard` | CSV evaluator quickstart, call ingestion, and persisted evaluation progress |
| `/calls` | Search and filter ingested voice calls |
| `/calls/[callId]` | Inspect transcript, findings, and evaluation history |
| `/evaluations` | Browse evaluation runs, policy outcomes, timestamps, and durations |
| `/policies` | Create deterministic policies, activate and archive policies |
| `/audit` | Review workspace-scoped audit events |
| `/settings` | Inspect API configuration and health |

## Evaluator quickstart

The repository includes three synthetic CSV datasets for repeatable evaluation:

- [Basic safety dataset](data/samples/voiceguard-basic-safety.csv)
- [Adversarial safety dataset](data/samples/voiceguard-adversarial.csv)
- [Mixed benchmark dataset](data/samples/voiceguard-mixed-benchmark.csv)

The web console validates the CSV before ingestion, requires an agent in the active workspace, queues each call for evaluation, and polls persisted results. Re-uploading an identical file is idempotent. CSV limits are 5 MiB and 100 rows per upload. See [sample schema and dataset notes](data/samples/README.md).

**All sample transcripts are synthetic.** They are useful for a reproducible demo and regression testing, not evidence of production accuracy, real customer performance, or a measured industry benchmark.

## Local development

### Prerequisites

- Python 3.12
- uv
- Node.js 22 or later
- npm
- PostgreSQL 16 or later, or Docker Compose

### Start the backend

From the repository root:

```bash
docker compose up --build
```

This starts PostgreSQL, the FastAPI service, and the continuous evaluation worker. The API health endpoint is `/health`; OpenAPI documentation is available at `/docs` when enabled.

For local Python development, follow [the API setup guide](services/api/README.md).

### Start the frontend

```bash
cd apps/web
npm ci
```

Create `.env.local` with the API URL and a valid workspace UUID:

```dotenv
NEXT_PUBLIC_API_BASE_URL=http://localhost:8000
NEXT_PUBLIC_WORKSPACE_ID=your-workspace-uuid
```

Then run:

```bash
npm run dev
```

See [frontend setup and route documentation](apps/web/README.md).

## Deployment

The Render Blueprint and Vercel project setup are documented in [docs/deployment.md](docs/deployment.md). Review the Render compute and database plans before applying the Blueprint; the API, persistent PostgreSQL database, and background worker use paid resources.

## Verification

Run backend tests from `services/api`:

```bash
uv sync --all-groups
uv run pytest -q
```

Run frontend checks from `apps/web`:

```bash
npm ci
npm run typecheck
npm test
npm run lint
npm run build
```

GitHub Actions runs scaffold checks, backend tests against PostgreSQL, and frontend typecheck, unit tests, lint, and production build for pushes and pull requests to `main`.

## Engineering principles

1. **Hard invariants remain deterministic:** mandatory safety checks are enforced by explicit rules.
2. **Fail closed:** evaluation failures are never silently reported as safe.
3. **Evidence first:** findings retain transcript evidence and policy-version context.
4. **Replayability:** each run is tied to an input and policy snapshot.
5. **Tenant isolation:** every operational query is workspace-scoped.
6. **Idempotency:** repeated ingestion does not create duplicate calls or jobs.
7. **Honest measurement:** synthetic data is labelled, and performance claims require recorded benchmarks.
8. **Privacy-aware demos:** sample transcripts contain no real customer conversations.

## Project status

The core workspace-scoped API, PostgreSQL evaluation worker, deterministic invariant engine, operations console, synthetic CSV quickstart, and CI checks are implemented. A production performance benchmark and any production-grade semantic provider integration remain outside the verified demo scope.

## Repository

- **Source code:** [github.com/shreyad2806/yubi_assignment](https://github.com/shreyad2806/yubi_assignment)
- **API docs:** `/docs` on a running API instance
- **Sample datasets:** [data/samples](data/samples/)
