.PHONY: help check api-install api-dev api-test db-up db-down db-migrate docker-up docker-down

help:
	@echo "VoiceGuard development commands"
	@echo "  make check        - verify repository scaffold files"
	@echo "  make api-install  - install backend dependencies with uv"
	@echo "  make api-dev      - run FastAPI dev server with reload"
	@echo "  make api-test     - run backend unit and integration tests"
	@echo "  make db-up        - start PostgreSQL container"
	@echo "  make db-down      - stop PostgreSQL container"
	@echo "  make db-migrate   - apply Alembic database migrations"
	@echo "  make docker-up    - build and start backend stack with Docker Compose"
	@echo "  make docker-down  - stop Docker Compose stack"

check:
	@test -f README.md
	@test -f SUBMISSION.md
	@test -f docs/product/frontend-design.md
	@echo "Scaffold checks passed."

api-install:
	cd services/api && uv sync

api-dev:
	cd services/api && uv run uvicorn app.main:app --reload --host 0.0.0.0 --port 8000

api-test:
	cd services/api && uv run pytest

db-up:
	docker compose up -d db

db-down:
	docker compose stop db

db-migrate:
	cd services/api && uv run alembic upgrade head

docker-up:
	docker compose up --build -d

docker-down:
	docker compose down
