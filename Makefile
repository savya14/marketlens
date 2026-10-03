.PHONY: up down migrate sync-companies discover-filings lint test

up:
	docker compose up -d --build --wait

down:
	docker compose down

migrate:
	uv run alembic upgrade head

# Needs `make up` and `make migrate` first, and a real contact address in SEC_USER_AGENT.
sync-companies:
	uv run python -m marketlens.ingestion.company_master

# Needs sync-companies first. Inserts new 10-K, 10-Q and 8-K filings with status 'discovered'.
discover-filings:
	uv run python -m marketlens.ingestion.filings

lint:
	uv run ruff check .
	uv run ruff format --check .
	uv run mypy
	uv run lint-imports

test:
	uv run pytest
