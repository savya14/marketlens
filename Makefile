.PHONY: up down migrate sync-companies lint test

up:
	docker compose up -d --build --wait

down:
	docker compose down

migrate:
	uv run alembic upgrade head

# Needs `make up` and `make migrate` first, and a real contact address in SEC_USER_AGENT.
sync-companies:
	uv run python -m marketlens.ingestion.company_master

lint:
	uv run ruff check .
	uv run ruff format --check .
	uv run mypy
	uv run lint-imports

test:
	uv run pytest
