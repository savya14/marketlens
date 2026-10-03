.PHONY: up down migrate sync-companies discover-filings download-filings lint test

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

# Needs discover-filings first. Options go in ARGS, e.g. make download-filings ARGS="--limit 20"
# or ARGS="--forms 10-K,10-Q,8-K". Documents land in RAW_DATA_DIR; failures are kept in filings.error.
download-filings:
	uv run python -m marketlens.ingestion.download $(ARGS)

lint:
	uv run ruff check .
	uv run ruff format --check .
	uv run mypy
	uv run lint-imports

test:
	uv run pytest
