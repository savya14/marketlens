# Decision log

Short, dated records of non-obvious choices: what was chosen, what was rejected, and why.
Major architecture decisions also have a full ADR in `docs/adr/`.

## 2026-10-01 — Market: US equities via SEC EDGAR
- Chose: US large caps, using SEC filings (10-K, 10-Q, 8-K) and XBRL company facts.
- Rejected: NSE/BSE (no free, structured filing text; scraping NSE is blocked) and forex (no company filings, so no NLP work to show).
- Why: EDGAR gives free, structured filings and financial data, which makes the retrieval and evaluation work possible. See ADR-001.

## 2026-10-02 — Local Docker runtime: OrbStack
- Chose: OrbStack.
- Rejected: Docker Desktop.
- Why: same Docker CLI and Compose, but lower memory and battery use on an Apple Silicon MacBook Air.

## 2026-10-02 — Postgres image
- Chose: `timescale/timescaledb-ha:pg16.15-ts2.30.2`, pinned by digest; multi-arch, runs natively on arm64.
- Rejected: the `-oss` variant, because continuous aggregates (needed for `sentiment_daily`) are not in the open-source-only build.
- Verified: pgvector 0.8.6 (TRD requires 0.8 or later for iterative index scans); TimescaleDB 2.30.2.
- Gotcha: this image stores data in `/home/postgres/pgdata`, not `/var/lib/postgresql/data`. Mounting the volume at the usual path would lose data on restart. A persistence test (row survives `make down` / `make up`) confirmed the mount.

## 2026-10-02 — `db` must not import `core`
- Chose: `db/` exposes only `create_engine(url)` and `create_session_factory(engine)`. The API builds the engine from `get_settings()` inside `api/`.
- Rejected: `get_engine()` / `get_session()` helpers in `db/` that read Settings directly.
- Why: the TRD's layering rule says `core` and `db` depend on nothing internal. import-linter flagged the helpers as a broken contract; I removed them rather than loosen the rule.

## 2026-10-02 — Async session settings
- Chose: `expire_on_commit=False`; `in_universe` has both a Python default and a server default.
- Why: in async SQLAlchemy, reading an expired or unloaded attribute triggers an implicit database load, which fails in async code.

## 2026-10-02 — Database tests use real Postgres
- Chose: testcontainers starts Postgres from the same image string as `docker-compose.yml`. Each test runs inside a savepoint that is rolled back.
- Rejected: mocking the database, and silently skipping integration tests when Docker is missing.
- Why: mocks would not catch constraint, migration or extension problems. Savepoint rollback isolates tests without recreating the schema. A loud failure when Docker is missing is better than a silent gap.

## 2026-10-02 — Migration downgrade keeps extensions
- Chose: downgrading `0001` drops the `companies` table but leaves the `vector` and `timescaledb` extensions installed.
- Why: extensions are database-level setup that later objects depend on. Dropping `timescaledb` would destroy any hypertables.

## 2026-10-02 — Model/migration drift check
- Chose: a test calls Alembic's `check` command; it runs in `make test` and the CI test job.
- Rejected: putting it in `make lint`, which should stay database-free.
- Limit: Alembic does not compare CHECK constraints, so a changed CHECK is not caught by the drift test. The `cik` constraint tests cover that against the migrated schema.
- Verified: adding a model column, or changing `sic` from `String(4)` to `String(5)`, without a migration made the test fail and name the change.

## 2026-10-03 — Company universe
- Chose: 50 S&P 500 large caps, sector-balanced across all 11 GICS sectors, with quotas IT 10, Financials 7, Health Care 6, Consumer Discretionary 5, Industrials 5, Consumer Staples 5, Communication Services 4, Energy 3, Utilities 2, Materials 2, Real Estate 1. Each entry stores ticker and sector only.
- Rejected: strict top 50 by market cap, which gives 20 IT names and no Utilities, Materials or Real Estate. That would starve the risk-factor classifier of climate, commodity and regulatory risk text.
- Rule: one share class per company (GOOGL, not GOOG), because both share one CIK and `companies.cik` is unique.
- Rule: CIKs are resolved from the SEC ticker map, never typed by hand. A wrong CIK would silently ingest another company's filings.
- Rule: each company must have a 10-K for fiscal 2020 or earlier, so recent spin-offs (GE Vernova, Sandisk) are out.
- Side benefit: varied fiscal year ends (MSFT June, AAPL September, NVDA January, CSCO July) will exercise the fiscal-period logic.
- Known hard cases: Berkshire's unusual 10-K layout; GE's risk factors changed sharply after its spin-offs; Palantir has the shortest history.
- Limit: market-cap order came from a third-party ranking, so names near each sector's cutoff are approximate.

## 2026-10-03 — API container
- Chose: `/health` is liveness only; it returns `{"status":"ok"}` and touches neither Postgres nor Redis.
- Why: orchestrators call it often, and a database blip should not make the container look dead and restart it. Dependency checks belong in a separate readiness endpoint (`/ready`, later).
- Chose: multi-stage Dockerfile, `python:3.12-slim` and the uv image both pinned by digest, project installed with `--no-editable`, runtime runs as uid 10001.
- Why: an editable install leaves a `.pth` file pointing at `/app/src`, which does not exist in the runtime stage. Non-root limits damage if the container is compromised. Digest pins make builds reproducible.
- Chose: `.dockerignore` is an allowlist, so `.env`, `.git`, tests and docs can never reach an image.
- Change: removed `readme = "docs/PRD.md"` from `pyproject.toml`, because the wheel build reads it and `docs/` is outside the build context.

## 2026-10-03 — EDGAR client design (W2)
- Chose: the token bucket has capacity 1 (requests spaced at least 1/rate apart) and reads Redis `TIME` inside the Lua script.
- Rejected: capacity equal to the rate. A burst of 8 at t=0 plus a full refill at t=0.99 sends 16 requests in one second, over the SEC's limit of 10.
- Chose: a 403 sets a shared `edgar:blocked` Redis key with a 1 hour TTL and raises `EdgarBlocked`, which is not an `EdgarUnavailable`. Cache hits still work while blocked.
- Rejected: retrying a 403, and a flag with no expiry (an unattended system would stay stopped until someone noticed).
- Chose: a `Retry-After` above 60 s fails fast with `EdgarUnavailable`, so the Celery task retries later instead of holding an `io` worker slot asleep.
- Open: the SEC does not document the status code or duration of a block, so the 403 and 429 handling is a conservative guess. Check against the `edgar_requests_total` metric once it exists.
- Chose: `redis`, `tenacity` and `httpx` as runtime dependencies; `testcontainers[redis]` for tests, using the image in `docker-compose.yml`.
- Chose: test fixtures are real SEC responses trimmed to the fields we use, served through `httpx.MockTransport`; error cases are hand-built.
- Rejected: pytest-recording cassettes. The SEC cannot be made to return 429, 403 or timeouts on demand, so cassettes would only cover the success paths, at the cost of a dependency.
- Chose: `SEC_USER_AGENT` is optional in `Settings` and required by `EdgarClient`, so the API and migrations start without it. `RAW_DATA_DIR` defaults to the relative `data/raw`; the container path `/data/raw` is set in Compose later.

## 2026-10-03 — EDGAR client
- Chose: one shared request flow (`_fetch`) for every endpoint: cache → stop flag → token → send → retry → map errors → atomic cache write. Public methods are one line each.
- Chose: the token bucket reads Redis `TIME`, not the worker's clock, and holds one token (no burst). Requests from all workers combined stay at or below `SEC_MAX_RPS`, even after idle periods.
- Chose: 403 sets a shared `edgar:blocked` flag (1-hour expiry) and raises `EdgarBlocked`, which is never retried. Retrying a block makes it worse.
- Chose: retries only for 429, 5xx, timeouts and transport errors, with full-jitter backoff capped at 60 s. `Retry-After` is a floor; above 60 s the client fails fast instead of stalling a worker.
- Chose: cache TTLs of 10 min (submissions), 1 h (company facts), 24 h (ticker map), forever (filing documents, which never change once filed). Writes are atomic (temp file + `os.replace`).
- Changed: `edgar_client.py` was implemented by Claude instead of by hand; removed from "Modules I write myself" in CLAUDE.md.

## 2026-10-03 — `filings` table (migration 0002)
- Chose: `filing_date` (date, the SEC's own filing date) and `filed_at` (timestamptz, the acceptance time) as two NOT NULL columns. `filing_date` is not in the original TRD row; the TRD now lists it.
- Rejected: one column. A date cannot measure the 30-minute freshness target or `ingestion_lag_seconds`, and the date part of the acceptance time is wrong for citations: a 10-Q with `filingDate` 2026-08-06 was accepted at 2026-08-07T00:19Z, so the UTC date would show the 7th.
- Chose: `primary_doc_url` NOT NULL. Rejected: nullable. Discover always knows it, and a blank `primaryDocument` is a data problem to surface and skip, not store. Loosening the column later is trivial.
- Chose: `parser_version` as a String, because stale rows are found by "not equal to the current version" and never need ordering.
- Chose: `status` as a String with a CHECK, not a Postgres enum, because enum values are painful to change in a migration. `fiscal_period` has no value list yet, because XBRL `fp` can hold unusual values; add a CHECK in W3 once the real values are known.
- Chose: CHECK that `fiscal_year` and `fiscal_period` are both set or both NULL, since both come from the same tags. `raw_path` is stored relative to `RAW_DATA_DIR`, so the host path (`data/raw`) and the container path (`/data/raw`) both work.
- Limit: Alembic does not compare CHECK constraints, so `test_filing_model.py` tests each one against the migrated schema.

## 2026-10-03 — Fiscal year and period for filings (W3 plan)
- Problem: the submissions JSON has `filingDate` and `reportDate` but no fiscal year or period, so `filings.fiscal_year` and `fiscal_period` are NULL after discover. Deriving them from `reportDate` and the company's fiscal year end is not reliable: January year ends use two conventions (NVDA and Walmart name the year after the calendar year the period ends in; Home Depot and Target after the year it starts in), and 52/53-week years move `reportDate` around the nominal date.
- Chose: the primary source is the cover-page inline XBRL tags `dei:DocumentFiscalYearFocus` and `dei:DocumentFiscalPeriodFocus`, read from the primary document at parse time. This sets `fiscal_year` before chunking, which matters because the TRD copies it onto every chunk and filtered search would miss chunks with a NULL year.
- Chose: company facts (`fy`, `fp` per accession number) is a cross-check, not a second source. On a mismatch, log it and do not pick one. On the JPMorgan fixture every accession maps to exactly one `(fy, fp)` pair; the values are filing-level (a 10-K cover fact dated 2024-01-31 carries `fy` 2023).
- Chose: a filing with neither source keeps both columns NULL. That is correct for 8-Ks and other filings without XBRL cover data.
- Rejected: deriving from dates, and relying on company facts alone, because `refresh_company_facts` runs daily, so a new 10-Q could sit with a NULL year for up to a day and its chunks would copy the NULL.
- Open: track how many 10-K and 10-Q rows still have NULL after the parse step, and how many mismatches the cross-check logs.
