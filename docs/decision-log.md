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

## 2026-10-03 — Filing discovery: the cutoff
- Chose: discover keeps filings with `filing_date >= 2019-01-01` (`DISCOVER_FROM`), a deliberate year of margin on the PRD's "fiscal 2020 onward".
- Why a date and not a fiscal year: `fiscal_year` is NULL until the parse step (see the fiscal-fill entry above). The extra pages' `filingFrom` / `filingTo` are filing dates, so the same column makes page skipping exact.
- Rejected: `period_of_report >= 2020-01-01`. It is blank for many forms, and it drops fiscal-2020 filings: Apple's Q1 fiscal 2020 10-Q covers the period ended 2019-12-28, and NVIDIA's fiscal 2020 Q1 to Q3 10-Qs cover periods ended 2019-04-28, 2019-07-28 and 2019-10-27.
- Rejected: `filing_date >= 2020-01-01`. It keeps Apple's 10-Q (filed 2020-01-28) but drops NVIDIA's three, which were filed in 2019. A unit test pins both cases.
- Why 2019-01-01 and not later: the earliest fiscal-2020 filing for any company is a January-year-end company's Q1 10-Q, filed around May 2019, so the cutoff cannot be later than that. The calendar-year boundary is round and adds only a few months of extra filings.
- Cost: a few fiscal-2019 filings are stored too (Apple's FY2019 10-K, filed October 2019). That is over-inclusion, never under-inclusion; the parse step knows the fiscal year and the download step can decide what to fetch.
- Limit: the cutoff is a module constant and a function parameter, not a Setting, so it changes in code.

## 2026-10-03 — Filing discovery: amendments
- Chose: only the exact forms 10-K, 10-Q and 8-K are stored. 10-K/A, 10-Q/A, 8-K/A and transition reports (10-KT) are not. In-range amendments are counted in `DiscoverResult.amendments_skipped`, so the loss is visible.
- Why: PRD FR-1.2 names the three forms. A Part III-only 10-K/A has no Item 1A or 7 and would count against the parser coverage metric (defined over 10-Ks). A restating amendment repeats a fiscal year, giving two 10-Ks for one (company, fiscal_year, form_type), which the index and the year-over-year risk diff would have to disambiguate; that design work is not in v1. Restated numbers are already in `financial_facts`, which keeps every reported value.
- Revisit if: a company's only 10-K for a year is an amendment. Adding amendments later is a filter change plus an idempotent rerun, since `form_type` keeps the `/A` form.

## 2026-10-03 — Filing discovery: skipping extra pages
- Chose: a page from `filings.files` is skipped only when `filingTo + 7 days < cutoff`. A page with a missing or unreadable range is fetched. Every fetched row is still checked against the cutoff on its own `filingDate`, so the headers only decide which pages to skip, never what is stored.
- Why the margin: the page headers are not exact. In the real JPMorgan fixture, page 001 says `filingTo` is 2025-09-30 but holds rows filed on 2025-10-01. A strict `filingTo < cutoff` rule could skip a page that still holds wanted rows; a page costs one request, a lost filing costs a gap nobody notices.
- Cost: JPMorgan files about 2,000 structured-note prospectuses a month, so its pages are monthly and a 2019 cutoff means roughly 80 page requests for that one company. Most companies need 0 to 4. This is fine at 8 requests per second.

## 2026-10-03 — Filing discovery: co-registrants and errors
- Limit: `accession_no` is unique, so a filing with co-registrants (the same accession listed under more than one company's submissions) stays with the first company that inserts it; the other is counted as already known. No handling yet. Revisit if a universe company turns out to share filings with another.
- Chose: each company is read, checked and inserted in its own transaction. Everything for a company is parsed before its first insert, so a company that fails leaves nothing behind, and a rerun resumes cheaply.
- Chose: `EdgarBlocked` aborts the whole run at once (completed companies stay committed). Any other error for one company (SEC unavailable after retries, a 404, a malformed wanted row) is logged with the ticker, the company is skipped and listed in `DiscoverResult.failed`, and the run goes on. The CLI prints the result and then exits 1 if `failed` is not empty.
- Rejected: aborting on the first error of any kind. One company's odd row would then block the other 49, and a rerun does not need an operator to find out which companies were missed.
- Chose: `ON CONFLICT (accession_no) DO NOTHING`, never an update, so a filing already marked downloaded is not reset, and the same statement stays safe once Celery runs several workers.

## 2026-10-03 — XOM replaced by MPC; the no-10-K check
- What happened: in a July 2026 reorganization ExxonMobil Holdings Corp (CIK 0002115436) became the new parent and the `XOM` ticker moved to it. The 10-K history stays under the old Exxon Mobil Corp filer. The company sync resolved `XOM` to the new CIK, so discover found only 5 filings and no 10-K.
- Chose: replace XOM in `config/universe.yaml` with the next-largest S&P 500 Energy company, by the same market-cap rule as before, and keep 3 Energy names (CVX, COP and the new one). The pick is Marathon Petroleum (MPC, about $118.6B), from a US energy market-cap list fetched on 2026-10-03 (the page shows no timestamp). It is a near-tie with Valero (VLO, about $117.0B), so the order can flip on another day; as with the other sector cutoffs, treat it as approximate. Then Phillips 66 (about $105.6B) and Williams (about $86.3B).
- Added to the universe rule: a ticker's current CIK must hold the company's 10-K history since 2019. The header of `universe.yaml` says so.
- Rejected: supporting predecessor CIKs now. It needs a ticker-to-several-CIKs mapping kept by hand, which breaks "CIKs are never typed by hand" and creates a second source of truth. It also changes the schema: `companies.cik` is unique and a filing belongs to one company, so we would need a CIK-per-company table, handling of duplicate or overlapping filings, and fiscal continuity across two filers for the year-over-year risk diff. The SEC's submissions list former names of one CIK, not successor entities, so nothing would link the two filers automatically. One company out of 50, with other large Energy names available, does not justify that.
- Possible future step: predecessor-CIK support (a configured list of predecessor CIKs per company, discovered and deduplicated like any other filer). Revisit if the universe grows or a company we cannot swap out is affected.
- Chose: `discover_filings` reports `no_annual_report`, the in-universe companies with no stored 10-K filed on or after the cutoff. It reads the table, not just the run, so a rerun reports the same companies until the cause is fixed. Each is logged as a `filings_no_annual_report` warning, and the CLI prints the result and then exits 1. Companies in `failed` are left out of the check, because they were not fully read and are already reported. A 10-K/A alone does not count, since amendments are not stored; a company whose only annual report is an amendment is flagged, which is the right signal.
- Why: a wrong CIK otherwise shows up weeks later as a company that cannot answer annual-report questions. The next reorganization now fails the discover run at once.
- Rule for the download step: it must only process filings whose company has `in_universe = true`. XOM's 5 rows stay in `filings` as `discovered` and are never downloaded; the sync sets XOM's `in_universe` to false. The download step's plan will carry a test that a `discovered` filing of a non-universe company is never selected.

## 2026-10-03 — Download: scope and the 8-K flag
- Chose: download fetches 10-K and 10-Q by default. 8-K is downloaded only when named (`--forms 10-K,10-Q,8-K`), and anything else (10-K/A, 424B2, an empty list) is rejected before any work.
- Why: whether 8-Ks are indexed for Q&A or used only for alerts is still an open PRD question, and 5,130 of the 6,671 wanted filings are 8-Ks. Discover keeps storing them, so deciding later costs one command, not a rediscovery.
- Chose: only filings of companies with `in_universe = true` are selected. XOM's 5 rows stay `discovered` and are never fetched; a test requests nothing for them. This is the rule recorded in the XOM entry, now implemented.

## 2026-10-03 — Download: one store
- Chose: `RAW_DATA_DIR` is the single store. `EdgarClient` already writes every document, forever and atomically, to `{RAW_DATA_DIR}/{cik10}/{accession_no}/{filename}`; download calls it and records `raw_path` as that path relative to `RAW_DATA_DIR`. No copy, no second location. It is the TRD's `data/raw/{cik}/{accession}/` layout.
- Why relative: the host runs with `data/raw` and containers with `/data/raw`, so an absolute path would break one of them.
- Why re-running fetches nothing: the selection skips `downloaded` rows, and the client serves a file already on disk without a request, so a row that lags its file (a crash between write and commit) is repaired with no HTTP. The status update only touches a row that is still `discovered` or `failed`, so a filing a later step has moved on is never reset.
- Limit: a row marked `downloaded` whose file was deleted by hand is not noticed. A verify command is a possible later step.

## 2026-10-03 — Download: failures, retries and ordering
- Chose: a new nullable `filings.error` column (migration 0003), with `CHECK (error is null or status = 'failed')`. A failed download is `status = 'failed'`, `error = '<ExceptionName>: <message>'` (at most 1,000 characters) and `raw_path` NULL; success sets `downloaded` and clears the error.
- Why: the PRD says every failed job must be visible with its error message, and `job_runs` does not exist until W3. Rejected: logging only (the message is lost with the log and cannot be queried) and waiting for `job_runs` (the first trial run would have nothing to inspect).
- Chose: a download failure is retried on the next run, selected as `failed` with `raw_path IS NULL`. A filing that failed after a successful download (a later parse failure, `raw_path` set) is not fetched again. This tells the stages apart without a separate stage column.
- Chose: `EdgarBlocked` stops the whole run and marks nothing failed: a block is not the filing's fault, so the rows in flight or not yet tried stay `discovered`. Every other per-filing error (404, SEC unavailable after retries, a bad file name) is recorded and the run goes on. Each filing is its own transaction, so a stopped run keeps what finished.
- Chose: fresh filings are selected before retries, newest first within each group. Why: a document that keeps failing (a permanent 404) would otherwise take a slot in every `--limit` run and block progress. Retries are not capped; add an attempt count if a permanent failure becomes noise.
- Chose: four downloads at a time (a function parameter, not a flag). The shared rate limit, not this number, caps requests per second; documents are read into memory whole, so the number in flight is kept small.

## 2026-10-03 — Download: how big is it?
- Counts from the cached submissions (same cutoff, in-universe): 392 10-Ks, 1,149 10-Qs, 5,130 8-Ks. They reconcile with discover's 6,676 once XOM's 5 are added.
- The submissions `size` column looks like the size of the whole submission, not of the primary document: AAPL's median 8-K is 0.41 MB and its median DEF 14A 5.4 MB, both too large for the document alone. So it is an upper bound: 29.9 GB for 10-K + 10-Q (12.0 + 17.9) and 7.6 GB for 8-Ks. The disk has 190 GiB free.
- A guess for the real size of 10-K + 10-Q is a few GB; this is unverified. Calibrate with `make download-filings ARGS="--forms 10-K --limit 10"` and the same for 10-Q, whose result reports `bytes_downloaded`, and scale by 392 and 1,149. Record the measured total here after the full run.

## 2026-10-03 — Download: measured size
- Downloaded 1,541 primary documents (392 10-K, 1,149 10-Q) for the 50-company universe, filings since 2019-01-01.
- Total 5.99 GB (5.7 GB on disk with cached JSON); average about 3.9 MB per document, largest about 21.6 MB (JPM 2018 10-K).
- Full run took about 3 minutes, held at about 8 documents per second by the shared token bucket. Re-run selected 0. No failures.
- 8-Ks (5,130) not downloaded; still behind --forms until their v1 use is decided.
