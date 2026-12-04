# VoiceGuard API Service

Stage 1 backend foundation for **VoiceGuard** — an AI Voice Agent Safety & Invariant Verification Platform.

## Stack

- Python 3.12
- FastAPI + Uvicorn
- PostgreSQL + SQLAlchemy 2.x (async) + `asyncpg`
- Alembic (async migrations)
- Pydantic v2 + `pydantic-settings`
- `structlog` structured logging
- `pytest` + `pytest-asyncio` + `httpx`
- `uv` for pinned dependency management (`pyproject.toml` + `uv.lock`)

## Structure

```text
services/api/
├── app/
│   ├── main.py              # FastAPI app factory, lifespan, CORS, exception handlers
│   ├── api/v1/
│   │   ├── router.py        # Versioned API router (/api/v1)
│   │   └── health.py        # Liveness and readiness endpoints
│   ├── core/
│   │   ├── config.py        # Pydantic Settings configuration
│   │   ├── logging.py       # structlog configuration + credential redaction
│   │   └── exceptions.py    # Centralized exception handling
│   ├── db/
│   │   ├── base.py          # SQLAlchemy 2.x DeclarativeBase and naming conventions
│   │   ├── session.py       # Async engine, session factory, and FastAPI dependency
│   │   └── health.py        # Asynchronous SELECT 1 readiness check
│   └── schemas/
│       ├── common.py        # Standard API response and error envelopes
│       └── health.py        # Health and readiness response models
├── migrations/              # Async Alembic environment and versions
├── tests/
│   ├── conftest.py
│   ├── unit/                # Unit tests (no live DB required)
│   └── integration/         # PostgreSQL, session, lifespan, and Alembic tests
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

From the repository root or `services/api/`:

```bash
cd services/api
uv sync
```

Or using Make from the repository root:

```bash
make api-install
```

### 2. Run with Docker Compose (recommended)

From the repository root:

```bash
docker compose up --build
```

This starts PostgreSQL (`db`) with a persistent volume and health check, then starts the FastAPI service (`api`) on port `8000`.

### 3. Run the API locally against PostgreSQL

Start PostgreSQL (`make db-up` or your local PostgreSQL instance), set `DATABASE_URL` with `localhost` instead of `db`:

```bash
cd services/api
uv run uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
```

## Migrations

Alembic is configured for async SQLAlchemy in `migrations/env.py` and reads `DATABASE_URL` from application settings (`app.core.config.get_settings()`).

```bash
cd services/api
uv run alembic current
uv run alembic upgrade head
```

Inside Docker Compose:

```bash
docker compose exec api alembic upgrade head
```

When Stage 2 introduces domain models under `Base.metadata`, generate migrations with:

```bash
uv run alembic revision --autogenerate -m "describe_change"
```

## Testing

### Unit tests (no database required)

```bash
cd services/api
uv run pytest tests/unit
```

### Full suite (unit + integration)

Integration tests require an isolated PostgreSQL test database set via `TEST_DATABASE_URL` (never point this at production or developer data):

```bash
cd services/api
TEST_DATABASE_URL=postgresql+asyncpg://voiceguard:voiceguard@localhost:5432/voiceguard_test uv run pytest
```

## Endpoints

| Method | Path | Purpose | Responses |
|---|---|---|---|
| `GET` | `/` | Welcome metadata and documentation URLs | `200` |
| `GET` | `/health` | Liveness check (no DB dependency) | `200` |
| `GET` | `/ready` | Readiness check (`SELECT 1` against PostgreSQL) | `200`, `503` |
| `GET` | `/api/v1/health` | Versioned liveness check | `200` |
| `GET` | `/api/v1/ready` | Versioned readiness check | `200`, `503` |
| `GET` | `/docs` | Swagger UI | `200` |
| `GET` | `/openapi.json` | OpenAPI schema | `200` |
