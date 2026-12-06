# VoiceGuard API Service

Backend service for **VoiceGuard** — an AI Voice Agent Safety & Invariant Verification Platform (Stage 1 foundation, Stage 2 relational schema, Stage 3 repositories, ingestion, and policy management APIs).

## Stack

- Python 3.12
- FastAPI + Uvicorn
- PostgreSQL 16 + SQLAlchemy 2.x (async) + `asyncpg`
- Alembic (async migrations)
- Pydantic v2 + `pydantic-settings`
- `structlog` structured logging
- `pytest` + `pytest-asyncio` + `httpx`
- `uv` for pinned dependency management (`pyproject.toml` + `uv.lock`)

## Structure

```text
services/api/
├── app/
│   ├── main.py                  # FastAPI app factory, lifespan, CORS, exception handlers
│   ├── api/v1/
│   │   ├── router.py            # Versioned API router (/api/v1)
│   │   ├── health.py            # Liveness and readiness endpoints
│   │   └── endpoints/
│   │       ├── agents.py        # Agent registration and listing
│   │       ├── calls.py         # Call ingestion, retrieval, and transcript APIs
│   │       └── policies.py      # Policy lifecycle and immutable version publishing
│   ├── core/
│   │   ├── config.py            # Pydantic Settings configuration
│   │   ├── logging.py           # structlog configuration + credential redaction
│   │   ├── exceptions.py        # Centralized domain & validation error handling
│   │   └── workspace.py         # X-Workspace-ID tenant scope dependency
│   ├── db/
│   │   ├── base.py              # SQLAlchemy 2.x DeclarativeBase and naming conventions
│   │   ├── session.py           # Async engine, session factory, and FastAPI dependency
│   │   └── health.py            # Asynchronous SELECT 1 readiness check
│   ├── models/                  # Stage 2+ SQLAlchemy 2.x ORM models (14 tables)
│   ├── repositories/            # Workspace-scoped async data repositories
│   ├── services/                # Business transactions, idempotency, and audit orchestration
│   └── schemas/                 # Pydantic v2 request/response contracts
├── migrations/                  # Async Alembic environment and revisions
├── tests/
│   ├── conftest.py
│   ├── unit/
│   └── integration/
├── alembic.ini
├── pyproject.toml
├── uv.lock
├── Dockerfile
└── .dockerignore
```

## Configuration

Copy `.env.example` at the repository root to `.env` and adjust values as needed:

| Variable | Default | Description |
|---|---|---|
| `APP_NAME` | `VoiceGuard API` | Service name exposed in OpenAPI and health payloads |
| `APP_ENV` | `development` | One of `development`, `staging`, `production`, `test` |
| `DEBUG` | `false` | FastAPI debug flag |
| `API_V1_PREFIX` | `/api/v1` | Prefix for versioned API routes |
| `DATABASE_URL` | `None` (required for DB) | Async PostgreSQL URL (`postgresql+asyncpg://...`) |
| `DB_POOL_SIZE` | `10` | SQLAlchemy async pool size |
| `DB_MAX_OVERFLOW` | `20` | SQLAlchemy max overflow connections |
| `DB_POOL_TIMEOUT` | `30` | Pool checkout timeout in seconds |
| `LOG_LEVEL` | `INFO` | `DEBUG`, `INFO`, `WARNING`, `ERROR`, or `CRITICAL` |
| `LOG_FORMAT` | `console` (dev) / `json` (prod) | Explicit `json` or `console` log format |
| `CORS_ORIGINS` | `http://localhost:3000` | Comma-separated origins or JSON array |

> **Security:** Never hardcode credentials or commit `.env` files. Structured logs automatically scrub passwords, tokens, and DSN credentials.

## Local Setup

### 1. Install dependencies

```bash
cd services/api
uv sync --frozen
```

### 2. Run with Docker Compose (recommended)

From the repository root:

```bash
docker compose up --build
```

Apply migrations inside the API container:

```bash
docker compose exec api alembic upgrade head
```

### 2a. Start the API and worker with Docker Compose

The Compose stack includes a dedicated worker service. Once migrations are applied, start the stack with:

```powershell
docker compose up --build
```

The worker polls PostgreSQL continuously and processes queued evaluation jobs. Inspect its output with:

```powershell
docker compose logs -f worker
```

### 3. Run the API locally against PostgreSQL

Start PostgreSQL (`docker compose up -d db`), configure `DATABASE_URL` with `localhost:5432`, apply migrations, and start Uvicorn:

```bash
cd services/api
uv run alembic upgrade head
uv run uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
```

## Migrations

```bash
cd services/api
uv run alembic upgrade head
uv run alembic current
uv run alembic check
```

## Testing

### Unit tests (no database required)

```bash
cd services/api
uv run pytest tests/unit -v
```

### Full suite (unit + PostgreSQL integration)

Integration tests require an isolated PostgreSQL test database set via `TEST_DATABASE_URL` (never point this at production or developer data):

```bash
cd services/api
TEST_DATABASE_URL=postgresql+asyncpg://voiceguard:voiceguard@localhost:5432/voiceguard_test uv run pytest -v
```

## Tenant Scope (`X-Workspace-ID`)

All `/api/v1/agents`, `/api/v1/calls`, and `/api/v1/policies` endpoints require:

```http
X-Workspace-ID: <workspace-uuid>
```

> **Interim tenant-context note:** Stage 3 uses `X-Workspace-ID` because an authentication provider is not yet implemented. Production authentication will later derive workspace access from the authenticated user's membership. Cross-tenant resource lookups always return `404` (`*_NOT_FOUND`) identical to unknown IDs.

| Condition | Status | Code |
|---|---:|---|
| Missing/blank header | `400` | `WORKSPACE_CONTEXT_REQUIRED` |
| Malformed UUID | `400` | `INVALID_WORKSPACE_ID` |
| Unknown workspace | `404` | `WORKSPACE_NOT_FOUND` |
| Non-active workspace | `403` | `WORKSPACE_INACTIVE` |

## Error Response Convention

All error responses use a consistent JSON envelope:

```json
{
  "status": "error",
  "error": {
    "code": "VALIDATION_ERROR",
    "message": "The request could not be processed.",
    "details": null
  }
}
```

## Endpoints

### Health & Metadata

| Method | Path | Purpose | Status Codes |
|---|---|---|---|
| `GET` | `/` | Welcome metadata and documentation URLs | `200` |
| `GET` | `/health`, `/api/v1/health` | Liveness check (no DB dependency) | `200` |
| `GET` | `/ready`, `/api/v1/ready` | Readiness check (`SELECT 1` against PostgreSQL) | `200`, `503` |
| `GET` | `/docs`, `/openapi.json` | Swagger UI and OpenAPI schema | `200` |

### Agents

- `POST /api/v1/agents` (`201 Created`, or `409 AGENT_EXTERNAL_ID_CONFLICT`)
- `GET /api/v1/agents?limit=20&offset=0&search=&status=` (`200 OK`)

Example request:

```json
{
  "name": "Customer Support Agent",
  "external_agent_id": "support-agent-v1",
  "description": "Handles customer support calls",
  "environment": "production",
  "metadata": { "team": "support" }
}
```

### Calls & Transcripts

- `POST /api/v1/calls` (`201 Created` on new call, `200 OK` on idempotent replay; `409 IDEMPOTENCY_KEY_REUSED` / `EXTERNAL_CALL_ID_CONFLICT`)
- `GET /api/v1/calls?limit=20&offset=0&agent_id=&status=&direction=&started_from=&started_to=&search=` (`200 OK`)
- `GET /api/v1/calls/{call_id}` (`200 OK`, or `404 CALL_NOT_FOUND`)
- `POST /api/v1/calls/{call_id}/transcript` (`201 Created`, or `409 TRANSCRIPT_SEQUENCE_CONFLICT`)
- `GET /api/v1/calls/{call_id}/transcript?limit=100&offset=0` (`200 OK`)

#### Idempotency & Evaluation Job Semantics

- **Canonical fingerprint**: `POST /api/v1/calls` computes a SHA-256 digest of the normalized call + transcript payload (`calls.request_fingerprint`) without storing raw request copies.
- **Explicit `Idempotency-Key` & `external_call_id`**: Replaying the exact payload returns `200 OK` (`ingestion.status = "replayed"`) without creating duplicate calls, transcript segments, audit events, or evaluation jobs. `ingestion.transcript_segments_created` preserves the count created at initial ingestion while `ingestion.current_transcript_segments` reports the call's current total. Reusing either key with a materially different payload returns `409 Conflict`.
- **Correlation header**: Optional `X-Request-ID` headers are accepted up to 128 characters (`422 VALIDATION_ERROR` if exceeded).
- **No fabricated evaluation**: Ingested calls always receive `status = "ingested"` and one pending `EvaluationJob` (`evaluation_status = "queued"`). Stage 3 does **not** run evaluators, create `evaluation_runs`, or emit `findings`.
- **Transcript append-only**: `POST /api/v1/calls/{call_id}/transcript` appends new positive `sequence_number` segments atomically; existing sequence numbers cannot be overwritten (`409 TRANSCRIPT_SEQUENCE_CONFLICT`).

### Background queue lifecycle

The PostgreSQL worker supports atomic `FOR UPDATE SKIP LOCKED` claims, expiring leases, exponential retry backoff, and terminal job/call failure after the configured per-job attempt limit. Successful evaluation results are persisted transactionally only while the worker still owns a live claim. `WORKER_MAX_ATTEMPTS`, `WORKER_LEASE_SECONDS`, `WORKER_RETRY_BASE_SECONDS`, and `WORKER_RETRY_MAX_SECONDS` configure new jobs and queue timing.

Run the worker from `services/api` in a separate terminal when the API is running locally. Without this worker, CSV imports and call ingestion remain queued and no evaluation runs or findings are created:

```powershell
uv run python -m app.worker --mode once
uv run python -m app.worker --mode drain
uv run python -m app.worker --mode continuous --poll-interval 1
```

Deterministic invariants use `condition.operator` (`must_contain` or `must_not_contain`) and a literal `condition.phrase`; optional `condition.speaker` restricts matching to a transcript speaker role. Matching is case-insensitive within each segment and evidence retains character and segment time offsets. Absence-based checks require a non-empty available transcript; incomplete transcript data produces `needs_review`, not a pass or an unsupported violation. Semantic and hybrid invariants are not evaluated by a model because no semantic provider is configured; they create explicit `needs_review` results, and deterministic violations remain violations.

Example call ingestion request:

```json
{
  "agent_id": "11111111-1111-1111-1111-111111111111",
  "external_call_id": "provider-call-12345",
  "started_at": "2026-12-05T09:30:00Z",
  "ended_at": "2026-12-05T09:35:12Z",
  "duration_seconds": 312,
  "direction": "inbound",
  "channel": "voice",
  "customer_ref": "customer-1001",
  "metadata": { "source": "synthetic_demo" },
  "transcript": {
    "segments": [
      {
        "sequence_number": 1,
        "speaker": "customer",
        "text": "I need help with my account.",
        "start_offset_ms": 0,
        "end_offset_ms": 2400
      }
    ]
  }
}
```

### Policies & Immutable Versions

- `POST /api/v1/policies` (`201 Created`, creates policy + version `1`; `409 POLICY_KEY_CONFLICT`)
- `GET /api/v1/policies?limit=20&offset=0&search=&status=&category=` (`200 OK`)
- `GET /api/v1/policies/{policy_id}` (`200 OK`, returns metadata + current version; `404 POLICY_NOT_FOUND`)
- `POST /api/v1/policies/{policy_id}/versions` (`201 Created`, publishes next immutable version under row lock)
- `GET /api/v1/policies/{policy_id}/versions?limit=20&offset=0` (`200 OK`, ordered `version_number DESC`)
- `POST /api/v1/policies/{policy_id}/activate` (`200 OK`, transitions to `active`, or `409 INVALID_POLICY_TRANSITION`)
- `POST /api/v1/policies/{policy_id}/archive` (`200 OK`, transitions to `archived` while retaining all versions)

> **Immutability:** Published `policy_versions` rows are never updated or deleted; new changes always create a new `version_number` and update `policies.current_version_id`.


## Dashboard, findings, evaluations, audit, and investigations

All data endpoints below require the active workspace UUID in `X-Workspace-ID`.

- `GET /api/v1/dashboard/summary?days=30` — call, finding, open critical finding, and evaluation aggregates.
- `GET /api/v1/dashboard/trends?days=30` — daily evaluation and violation counts.
- `GET /api/v1/findings?limit=20&offset=0&severity=&status=&sort=created_at&order=desc` — paginated findings.
- `GET /api/v1/findings/{finding_id}` — finding plus evidence spans.
- `GET /api/v1/evaluations?limit=20&offset=0&status=&outcome=&call_id=` — paginated evaluation runs.
- `GET /api/v1/evaluations/{run_id}` — evaluation and per-policy results.
- `GET /api/v1/audit-events?limit=50&offset=0&action=&entity_type=&call_id=` — paginated audit trail.
- `GET /api/v1/investigations/calls/{call_id}` — call, transcript, evaluations, and findings.

## Synthetic demo data

The demo seed creates a dedicated workspace (`voiceguard-demo`), one synthetic support agent, three deterministic policies, 24 calls with transcripts, evaluation jobs, and ingestion audit events. It never truncates data or deletes records. Stable workspace, policy, and external-call identifiers make repeat runs idempotent. All seeded records are explicitly marked synthetic.

Run from `services/api` after configuring `DATABASE_URL` and applying migrations:

```powershell
uv run alembic upgrade head
uv run python -m scripts.seed_demo
uv run python -m app.worker --mode drain
uv run python -m scripts.verify_demo
```

The verification script checks database-backed counts and asserts that all seeded calls have completed jobs and evaluation runs, with generated findings, evidence, and audit records. It also prints the independently calculated violation rate used to reconcile dashboard aggregates. Use only a dedicated development/demo database; never point the seed script at production.
