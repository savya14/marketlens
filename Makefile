.PHONY: up down site-up site-down scheduler-up scheduler-down run-task migrate sync-companies discover-filings download-filings parse-sections openapi web-types baseline release-database restore-check showcase load-test lint test

# data/raw is bind-mounted into the worker; create it here so Docker does not make it root-owned.
# The scheduler (beat) is behind a profile, so this does not start it: see scheduler-up.
up:
	mkdir -p data/raw
	docker compose up -d --build --wait

# With both profiles, so a running beat or Caddy is stopped too.
down:
	docker compose --profile scheduler --profile prod down

# The site as visitors see it: http://localhost:8080, the web app and /v1 on one origin behind
# Caddy. Starts what it needs, but no workers. `make up` serves the two apart, on 3000 and 8000.
site-up:
	docker compose --profile prod up -d --build --wait caddy

site-down:
	docker compose --profile prod rm -sf caddy

# Start and stop the scheduler explicitly. Once it runs it fires the weekly company sync (Sundays
# 02:00 UTC) and the daily discover, download and parse (03:00 UTC) against the live SEC.
scheduler-up:
	mkdir -p data/raw
	docker compose --profile scheduler up -d --build beat

scheduler-down:
	docker compose --profile scheduler stop beat
	docker compose --profile scheduler rm -f beat

# Run a task now, through the worker. TASK is sync_company_master, discover_filings,
# download_filings, parse_sections, daily_filings or update_if_due; KWARGS is optional JSON for the task, e.g.
#   make run-task TASK=download_filings KWARGS='{"limit": 10, "forms": ["10-K"]}'
# The task id is printed; the result is in `docker compose logs worker-io` and, for a day, in
# `docker compose exec worker-io celery -A marketlens.workers.celery_app result <id>`.
run-task:
	$(if $(TASK),,$(error TASK is required, e.g. make run-task TASK=daily_filings))
	docker compose exec worker-io celery -A marketlens.workers.celery_app call marketlens.$(TASK) $(if $(KWARGS),--kwargs='$(KWARGS)')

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

# Needs download-filings and `make migrate` first. Parses the downloaded 10-Ks and 10-Qs that the
# current parser version has not parsed and stores their sections; offline. Options go in ARGS, e.g.
# ARGS="--limit 20", ARGS="--forms 10-K" or ARGS="--all" (parse everything again).
parse-sections:
	uv run python -m marketlens.ingestion.sections $(ARGS)

# Rewrite tests/contract/openapi.json after a deliberate change to the API's schema. The web app's
# types are generated from that file, and a test fails while it differs from the code. Offline.
# Run `make web-types` after it.
openapi:
	uv run python -m tests.contract.snapshot

# Rewrite web/lib/api/schema.d.ts from that file. Needs Node 22 and `npm ci` in web/. Offline.
web-types:
	npm --prefix web run types

# Compare edgartools with the labels on the fixtures (ADR-013). Needs the `baseline` dependency
# group, which `uv sync` does not install; `--group baseline` fetches it. Offline. See the script's
# docstring for ARGS, for example ARGS="--all" or ARGS="ms-10k-2019-02-26".
baseline:
	uv run --group baseline python scripts/edgartools_baseline.py $(ARGS)

# Make the database file of a release in dist/ from the local database, or refuse it: nothing private
# may be in it (docs/specs/launch.md 4). Starts Postgres if it is not running, and only reads.
release-database:
	docker compose up -d --wait postgres
	uv run python scripts/release_database.py

# Restore that file into a throwaway Postgres and compare it with the two files beside it. A release
# needs a pass. For another file: make restore-check FILE=some/other.dump
restore-check: FILE ?= dist/marketlens-db.dump
restore-check:
	uv run python scripts/restore_check.py $(FILE)

# The showcase site (docs/specs/launch.md 7.2) in dist/showcase/, from the data of the release in
# containers of its own; the local database is not used. Needs Node 22 and `npm ci` in web/. Asks the
# live SEC, so it needs a real contact address in SEC_USER_AGENT; ARGS=--no-update asks it nothing.
# To look at it: python3 -m http.server 8090 -d dist/showcase, then http://localhost:8090/marketlens/
showcase:
	uv run python scripts/showcase.py data $(ARGS)
	uv run python scripts/showcase.py pages

# The load test (docs/specs/launch.md 10): the pages and the API at 50 requests a second, then the API
# at 200. Fails if an answer fails or if the p95 at 50 is over 200 ms; at 200 the times are only
# reported. It takes four minutes, and the computer should do nothing else. The site must run with higher rate limits, and get its own back afterwards:
#   PUBLIC_RATE_LIMIT_PER_MINUTE=1000000 WEB_RATE_LIMIT_PER_MINUTE=1000000 make site-up
#   make load-test
#   make site-up
# Another address goes in SITE. Locust runs in an environment of its own: with it in .venv, pytest
# would load its plugin.
load-test: SITE ?= http://localhost:8080
load-test: LOCUST = uv run --isolated --only-group load locust -f load/locustfile.py --headless \
	--only-summary --run-time 70s --host $(SITE)
load-test:
	$(LOCUST) --users 50 --spawn-rate 50 Pages
	$(LOCUST) --users 50 --spawn-rate 50 Api
	$(LOCUST) --users 200 --spawn-rate 200 Api

# mypy: src/ is strict (pyproject.toml); tests/, scripts/ and load/ are checked too, with strict's typing
# requirements turned off, so unannotated test code passes but wrong types still fail.
MYPY_LOOSE = --allow-untyped-defs --allow-incomplete-defs --allow-untyped-calls \
	--allow-untyped-decorators --allow-any-generics --allow-subclassing-any --no-warn-return-any \
	--implicit-reexport

lint:
	uv run ruff check .
	uv run ruff format --check .
	uv run mypy
	uv run mypy $(MYPY_LOOSE) tests scripts load
	uv run lint-imports

test:
	uv run pytest
