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

## 2026-10-03 — `redis` is pinned below 6.5 for Celery (lift when kombu supports redis 8)
- Chose: `redis>=6.4,<6.5` and `celery[redis]` (Celery 5.6.3, kombu 5.6.2). The project had `redis>=8.1.0` only because `uv add` took the newest release.
- Why: kombu 5.6.2's `redis` extra requires `redis<6.5`. With `redis>=8.1.0` the resolver silently falls back to Celery 5.3.1 (years old), and `celery[redis]` 5.4 to 5.6 cannot resolve at all. Rejected: `celery` without the extra next to redis 8.1, which resolves but runs kombu's Redis transport on a version it does not declare support for.
- Also: `testcontainers[redis]` requires `redis>=7`, so it conflicted with the pin. The extra only installs the `redis` package, which the project already provides, so the test dependency is now `testcontainers[postgres]`; `RedisContainer` still imports and works. I found this when the first `uv add` failed; it was not in the plan.
- Checked: all 603 existing tests pass on redis 6.4. Our own Redis code is only basic async calls (`from_url`, `register_script`, `set`, `exists`, `delete`, `aclose`).
- Lift the pin when a kombu release declares support for redis 8: raise `redis` back to the newest release, restore `testcontainers[redis]` if wanted, and rerun the suite. Until then, a plain `uv add redis` or `uv lock --upgrade` will not move it.
- Also added: mypy overrides for `celery`, `kombu` and `billiard` (no type information shipped), and `disallow_untyped_decorators = false` for `marketlens.workers.tasks` only, because Celery's decorators are untyped.

## 2026-10-03 — Celery: schedule, chain and overlap
- Chose: two scheduled entries, in UTC: `sync-company-master` on Sundays at 02:00, and `daily-filings` every day at 03:00 (the TRD's `sweep_universe_filings`). `daily-filings` is a small task that publishes the chain `discover | download`.
- Why a chain: it publishes download only after discover has succeeded, so download follows discover with no timer in between. Rejected: two crons, because a slow discover would race a fixed download time. Download is never scheduled on its own.
- A partial discover is a success: companies that failed inside it are in the result and logged, and download still runs for everything else. A domain error (blocked, no User-Agent, no companies, a bad argument) raises, fails the task and stops the chain. When Celery stops a chain it marks the unrun download task `FAILURE` as well; the test shows the download function never ran.
- Chose: a Redis lock per task (redis-py's `Lock`: owner token, expiry, owner-only release), taken without waiting. A run that finds the lock held is skipped, not queued or retried, and cancels the rest of its chain, so a download never follows a discover that did not run. The lock lasts the task's hard time limit plus 60 seconds, so a killed worker cannot hold it for long.
- Time limits: sync 15 minutes, discover 2 hours, download 4 hours, each with a soft limit 60 seconds earlier. They are constants in `tasks.py`.
- Known gap: with `acks_late` a crashed worker's task is redelivered, finds the dead worker's lock still held and is skipped, so that day's run waits for the next schedule. Accepted for a daily job; the fix is a lock that is renewed while the task runs.
- Retries: only transient errors (SEC unavailable after the client's own retries, a lost Redis or database connection), with exponential backoff from 60 seconds up to 15 minutes, at most 3 retries. `EdgarBlocked`, bad configuration and bad arguments are never retried: retrying a block makes it worse.
- Scheduled messages expire (12 hours for the daily run, 24 for the weekly one), so a worker that was down does not fire a backlog of stale runs when it returns.
- No `job_runs` yet (Week 3). Until then a run is visible in the worker log (each task logs its result as `task_finished`) and, for a day, in the Redis result backend.

## 2026-10-03 — Celery: the worker's startup check, and what did not work
- Chose: the worker refuses to start without `SEC_USER_AGENT`, through a worker bootstep that runs before the worker connects to anything. Beat, `inspect` and `call` build no worker, so beat, the health check and `make run-task` do not need it.
- What did not work: a `worker_init` signal handler. Celery's `Signal.send` logs and returns an exception raised by a handler instead of raising it, so the worker started anyway. I found this by running a real worker without the variable before writing the test; a subprocess test now pins it.
- Chose: Compose passes `SEC_USER_AGENT: ${SEC_USER_AGENT:?set it in .env}`. As with the database credentials, `docker compose` then fails for the whole project when it is missing.

## 2026-10-03 — Celery in Compose
- Chose: `worker-io` runs `-Q io -c 4`. The TRD said 8. At most 3 tasks run at once (one per task type, because of the locks) and each prefork slot is a full process, so 8 would be idle memory; revisit when per-filing tasks exist. The TRD line is updated.
- Chose: `beat` is behind the Compose profile `scheduler`. `make up` does not start it; `make scheduler-up` and `make scheduler-down` do, and `make down` stops it too. Why: once it runs it fires the sync and the daily discover and download against the live SEC, so starting it should be a decision.
- Chose: the worker bind-mounts `./data/raw` onto `/data/raw`: the same directory `make download-filings` writes on the host, so there is one store and the relative `raw_path` values in the database are valid on both sides. Rejected: a named volume, which would be a second store that re-downloads the 6 GB. The production VM needs its own override, since a bind mount has user-id problems on Linux. `make up` creates `data/raw` first so Docker does not make it root-owned.
- Chose: the image now ships `config/universe.yaml` (`!config` in `.dockerignore`, `COPY config /app/config`); without it the sync task would fail inside the container.
- Trigger by hand: `make run-task TASK=daily_filings` (or `sync_company_master`, `discover_filings`, `download_filings`), with `KWARGS='{"limit": 10, "forms": ["10-K"]}'` for the download.

## 2026-10-03 — Parser fixtures: which 30 filings
- Chose: 24 10-Ks and 6 10-Qs from the 1,541 downloaded documents, listed with a written reason each in `tests/fixtures/filings/selection.yaml` (copied into `manifest.json`). The rule: the cases named in the plan first, then one example of each structural oddity found by scanning all 392 10-Ks and 1,149 10-Qs, then controls that fill gaps in year, sector, filing agent and file-naming style. Among several years of one company with the same structure, take the one that fills a gap or costs fewer bytes.
- The scan counted "Item N" mentions, "Item 1A" mentions, "incorporated by reference" phrases, tables and inline XBRL in the visible text. These are regex counts on stripped HTML, indicators of structure and not parser output; the Week 3 parser's own results are the ground truth.
- Found, not in the plan: Morgan Stanley's 10-Ks and 10-Qs have no Item headings at all (3 Item mentions, none for Item 1A, in all 8 years), so it is the hardest case for a heading-based parser. Intel (every year), GE and McDonald's (from FY2019) use a cross-reference layout, and McDonald's switched to it between FY2018 and FY2019 (55 to 21 Item mentions). Southern Company is one filing for several registrants (each subsidiary named 450 to 800 times). Mastercard names Items about 200 times inside its text. RTX's by-reference 10-Ks end after FY2019: its next one has about 4.5 times the text, after the Raytheon merger.
- Confirmed: RTX and VZ FY2018 are the two smallest 10-Ks (0.57 and 0.64 MB), by reference to an annual report. GE FY2018 never mentions GE Vernova; FY2022 is the first after the GE HealthCare spin-off; FY2024 is after both. PM's "wrap" 10-K has a conventional Item index with page numbers plus 74 by-reference phrases; I did not read it beyond that.
- The set: 188.2 MB raw, against the 120 MB guessed in the plan, because the requested hard cases are the large ones (JPM, BAC, WELL, SO are 16 to 21 MB each). All 8 filing years, all 11 sectors, 21 filer prefixes (5 third-party agents plus self-filers), 20 inline-XBRL and 10 older documents.
- Left out on purpose: AAPL and KO (standard layouts), repeated years of the same structure, MS 2024, and the absolute largest filings of JPM, BAC, WELL and SO (chosen in other years to cover 2020 to 2023 and save about 19 MB raw). Southern Company's 10-K and 10-Q were my addition: 27 MB raw but under 1 MB compressed, and a multi-registrant filing is the kind of case that breaks an Item parser.

## 2026-10-03 — Parser fixtures: how they are stored
- Chose: each document as its own `.htm.xz` file committed to git under `tests/fixtures/filings/`, 7.04 MB in total (188.2 MB raw, 27 times smaller); the largest file is 766 KB and the smallest 26 KB. `manifest.json` records each document's SHA-256, sizes, sector, filer, source URL and reason; `build_filings.py` rebuilds everything from `data/raw` and `selection.yaml` and rewrites nothing that is already right (xz output is deterministic).
- Measured on the real 30: gzip -9 11.5 MB (largest file 1.35 MB); bzip2 7.7 MB; xz -9e 7.04 MB; zstd -19 7.6 MB; one solid tar.xz 6.4 MB. Why xz per file: it is in the Python standard library (`lzma`, no new dependency; zstd is not in 3.12), decompressing all 30 takes 0.4 seconds, and adding or swapping a document changes one file, whereas a solid archive changes one 6.4 MB blob for any edit.
- Rejected: Git LFS. It is not installed here, GitHub's free 1 GB a month of bandwidth would cover about 140 CI runs of the compressed set but only about 5 of the raw one, and compression already solves the size problem. Rejected: downloading from the SEC in CI (the requirement is that CI never calls it). Held in reserve: a GitHub release asset plus a fetch step, which keeps git history small; use it if the fixture set ever grows past about 50 to 100 MB.
- Cost: the repository is 1.8 MB today, so the first commit adds about four times its size. The documents never change, so it is a one-time cost.
- The pre-commit `check-added-large-files` hook keeps its 500 KB default everywhere except `tests/fixtures/filings/` (four files are over it: 612, 659, 695 and 765 KB). A test caps each fixture at 1 MB and the set at 10 MB. Checked with a real staged probe: the hook rejects an ordinary 684 KB file and passes the 765 KB fixture.
- CI needs no change: a plain checkout has the files. The new tests were run from a copy of the working tree with no `data/` and no `.git`, and passed.
- Not done: the expected Item labels for each document. Week 3 defines them when the parser exists; the manifest has room for them.

## 2026-10-04 — Item parser: headings alone cannot reach 95%
- Found (10-K): a line scanner over all 392 downloaded 10-Ks (regex counts, not parser output) shows 73 (19%) with an Item 1A under 2,000 characters or an Item 7 under 3,000. 31 of them (Morgan Stanley, Intel, GE, McDonald's; 8, 8, 8 and 7 years) have no Item headings in the body: Morgan Stanley has no "Item N" text outside a contents table, the others have only a cross-reference index at the end that lists pages. Others have an Item 7 that is one line pointing elsewhere ("appears on pages 46-154"): I read Chevron, Eaton, JPMorgan and Southern Company; Deere's is also under 200 characters but I did not read it. RTX and Verizon incorporate Items 7, 7A and 8 by reference (RTX from Exhibit 13, Verizon from its annual report). A heading-only parser would reach roughly 81%, against the PRD's 95%.
- Found (10-Q): the same kind of scan finds a Part I Item 2 heading with a body of at least 3,000 characters in 1,054 of 1,149 downloaded 10-Qs (91.7%). The misses are GE, Intel, JPMorgan and Morgan Stanley in all 23 of their 10-Qs, and 3 of Southern Company's. A first version counted all 23 Philip Morris 10-Qs as misses because PM has no Item 3; the end marker now accepts Item 3 or Item 4. Still a rough count.
- Chose (Savya's call, 2026-10-04): the spec requires a named-section fallback for 10-K Items 1A and 7: when the Item gives no valid section, find the section by its own title ("Risk Factors", "Management's Discussion and Analysis"), `parse_method = "section_title"`. Extended the same day to 10-Q Item I.2. Not for Items 1, 7A, 8 or 10-Q II.1A.
- Chose: no rule built from one filer's phrasing. JPMorgan's Q3 2019 10-Q has no title heading (its MD&A opens under "INTRODUCTION"), so it is labelled `present` with anchors and `required: false`: the tests do not assert it and the fixture coverage figures count it as a miss.
- Rejected: heading-only plus a lower target (MD&A would be missing for about one filing in five, which weakens Q&A on those companies), and deciding after measuring (it would mean rewriting the tests then).
- Chose: strict coverage with no exclusions, per form, with misses broken down by company as well as the overall percentage. A by-reference Item 7 counts as a miss. 10-K target 95%; 10-Q I.2 is reported with no target until measured. The fixtures give 21 of 24 10-Ks and 5 of 6 10-Qs by construction; the real figures come from running the parser over all of `data/raw`.
- Changed from the plan: `parse_method` is `heading`, `section_title` or `llm_assisted`, with `llm_assisted` not built in v0.1 (TRD, PRD and the schema say so). `toc_anchor` is dropped.

## 2026-10-04 — Item parser: interface, text space and labels
- Chose: `parse_items(document: bytes, form_type) -> ParseResult`, a pure function. Types are in `ingestion/parsers/models.py` (`Section`, `ParseResult`, `VALID_MIN_CONFIDENCE`, `ITEM_CODES`, `REQUIRED_ITEMS`), the text space in `text.py`, and `items.py` is a stub that raises `NotImplementedError` so the tests collect. `test_item_parser.py` is marked `xfail(raises=NotImplementedError, strict=False)`; delete the mark when the parser works. The finished parser never raises `NotImplementedError`: a layout it cannot read is a result with `status == "unsupported"` (the status values are `ok`, `partial`, `unsupported`; that reading of "unsupported layouts return a status" is mine).
- Chose: one text space, `visible_text(document)` (UTF-8 or windows-1252; scripts, styles and hidden elements dropped; blocks and table cells separate words; whitespace collapsed). `Section` has `char_start` and `char_end`, with `section.text == visible_text(document)[char_start:char_end]`. No Markdown: tables are plain cell text and Markdown tables are `tables.py`'s job. Sections are ordered by `char_start` and do not overlap. Both columns are in the TRD `filing_sections` row.
- Chose: 10-Q codes are `I.2` and `II.1A` (10-K codes unchanged). Why: the two Items 2 of a 10-Q (MD&A in Part I, unregistered sales in Part II) cannot be confused, and the code stays unique within a filing. Consequence: a filter on item `1A` no longer matches a 10-Q's risk factors. Intended fix, a design note only and built in W5: a `section_kind` column (`business`, `risk_factors`, `mdna`, `market_risk`, `financials`) mapped from the item code for both forms and copied onto `chunks`, so retrieval filters on `section_kind`.
- Chose: a heading that names several Items (`Items 1 and 2`, `Items 7 and 7A`) gives its body to the lowest code; any other kept Item gets no section and the warning `"7A: combined into 7"`, and in the labels the status `combined` with `combined_into`, left out of coverage. Only ConocoPhillips' `Items 1 and 2` occurs in the fixtures, and Item 2 is not kept, so ConocoPhillips Item 1 is `present`. `combined` is covered by small-page tests only.
- Chose: no new dependency. The standard library `html.parser` reads the 21 MB JPMorgan filing in 0.9 s.
- Labels (`tests/fixtures/filings/expected_items.yaml`): 132, of which 94 `present` (77 by heading, 17 by title), 9 `pointer`, 9 `by_reference`, 20 `unresolved` (not asserted). Anchors are compared after dropping everything except letters and digits. `char_count` must be within 0.8 to 1.25 times the label for headings and 0.5 to 2.5 for titles. I read each document, chose the headings by eye and cut the anchors with a script; they are my reading, not parser output.
- Found while labelling: Palantir's Item 7A heading reads "Qualitative and Quantitative" (so headings match by Item number); Lilly's Item 7 title is split across two blocks; ConocoPhillips has a combined heading; BofA's Item 7 heading has the company name inside it; Welltower repeats its Item 7 title as a page header 26 times and Mastercard 18; Southern Company puts the MD&A after the Item 7A heading.
- New boundaries added on 2026-10-04, to spot-check: Morgan Stanley Q1 2019 I.2 (from its title to "Quantitative and Qualitative Disclosures about Risk", 85,177 characters), GE Q1 2024 I.2 (from its title to "CONTROLS AND PROCEDURES", 57,386), JPMorgan Q3 2019 I.2 (from "INTRODUCTION" to the financial statements, 244,490, not asserted) and ConocoPhillips Item 1 (from "Items 1 and 2. BUSINESS AND PROPERTIES" to Item 1A, 64,550).
- Tests: `test_item_labels.py` (205, passing) checks every anchor against its document; six hand-made faults in the labels (a mistyped anchor, a changed method, a length ten times too big, a missing flag, an old code, a bad status) were each caught. `test_item_parser.py` has 160 tests, 120 on the fixtures and 40 on small pages. Checked against a throwaway fake parser that answers from the labels: it passes, and each of eight faults in the fake (a missing section, wrong offsets, method, title, confidence or status, a valid pointer, overlapping sections) fails it. The small-page tests have not been run against any implementation.

## 2026-10-04 — Test helpers live in `tests/helpers.py`
- Chose (Savya's rule: no test imports from `tests.conftest`): `ROOT`, the path constants, `SecFixtures`, `FilingDocuments`, `ItemLabels` and `locate_label` are in `tests/helpers.py`, and all 15 test files that imported them were updated. `conftest.py` keeps the fixtures only. Committed on its own, before the parser changes.

## 2026-10-04 — The plan is 19 weeks: W3b
- Chose: W3 is the Item parser and coverage metric (with ADR-013 and the edgartools baseline). W3b, its own week (week 4), holds XBRL facts, `concept_map.yaml`, `metrics_resolved`, the fiscal year and period fill, the admin ingest endpoint and `job_runs`. Everything after shifts by one week (the old W4 to W18 are now W5 to W19), so the plan is 19 weeks; TRD section 12 and the PRD release table are updated, and the W1 and W2 boxes are ticked. ADR-002's "measurements after Week 4" is now "after Week 5".
- Changed: the fiscal year and period fill (the "Fiscal year and period for filings (W3 plan)" entry) now belongs to W3b. Its design is unchanged.

## 2026-10-04 — edgartools as the coverage baseline (ADR-013)
- Chose: edgartools 5.60.0 in its own dependency group, `baseline`, which `uv sync` and CI do not install (22 packages, among them pandas, numpy, pyarrow and lxml). `make baseline` runs `scripts/edgartools_baseline.py` with `--group baseline`; it is offline, and it prints every disagreement with the labels. The comparison logic is tested without edgartools.
- Result on the 30 fixtures: 18 filings with no disagreement and 12 with 22 in all (3 Items missing, 4 lengths, 5 starts, 9 ends, 1 body for a pointer). The labels were not changed because of it. Not adjudicated: some of these may be mistakes in my labels.

## W3 follow-ups: what the parser returns (2026-10-04)

- Chose: `ParseResult` holds one `ItemResult` per Item code (`items`, in `ITEM_CODES` order), each with a status (`found`, `pointer`, `by_reference`, `combined`, `not_found`) and the `Section` only when found. `ParseResult.status` (`ok`, `partial`, `unsupported`) is a derived property, and `ParseResult.sections` is the found sections in document order. `ParseResult` gained `form_type`, which the derivation needs.
- Chose: warnings are `ParseWarning(code, item_code, char_start, char_end, confidence)`, not strings. Codes: `not_found`, `pointer`, `by_reference`, `combined`, `too_short`, `out_of_order`, `unreadable` (document-level, `item_code` None). Every Item that is not found has a warning unless a document-level one explains it.
- Chose: a candidate that fails validation is `not_found` plus a warning with its offsets and score, not a section with low confidence. A found section therefore always has confidence of at least 0.5 (`VALID_MIN_CONFIDENCE`), and the model refuses anything else.
- Chose: `pointer` and `by_reference` are told apart by where the content is (this document, or an exhibit or annual report), not by wording, and the tests assert the label's exact status. That is stricter than before, when "not valid" was enough.
- Checked: the updated fixture tests pass against a throwaway fake that answers from the labels, and each of nine faults in the fake (a missing section, wrong offsets, method, title, confidence, status, a valid pointer, overlapping sections, a missing warning) fails them. The small-page tests have still not been run against an implementation.

## W3 follow-ups: the label rule (2026-10-04)

- Chose: `status` in `expected_items.yaml` records the truth about the document and `required` records what the parser must find. `present` means the body is in the document, with or without an Item heading in front of it; `pointer` means the content sits inside another Item's body; `by_reference` means it is not in the document.
- Changed: JPMorgan's and NVIDIA's Item 8 were `pointer`; both are now `present`, `via: section_title`, `required: false`, with anchors from the auditor's report to the end of the notes (JPM 521,538 characters, NVDA 98,778), because the statements are in the document as a block that no Item heading leads to. The 7A pointers (PM, Berkshire twice, Lilly, BofA, Southern Company, JPMorgan) stay `pointer`: their content is inside Item 7. Counts: 132 labels, 96 `present`, 7 `pointer`, 9 `by_reference`, 20 `not_labelled`.
- Renamed: `unresolved` is `not_labelled` in the YAML, spec, tests and the baseline script. It is a scoping choice, not a claim about the document, and those labels get no anchors. GE's financial statements, for one, do exist; the rule would make them `present, required: false` if anyone labels them.
- Left as it is: `required: false` labels may carry any `via`, and the "only known filings use the title fallback" checks skip them.

## W3 follow-ups: the anchor convention and deltas (2026-10-04)

- Chose: for `via: heading` labels the start anchor is this Item's heading text and the end anchor is the next Item's heading text; each boundary is the start of its anchor. A section therefore begins at the start of its own heading and runs to the start of the next one, page furniture included. This reverses spec section 3, which kept the heading outside `[char_start, char_end)`; `Section.text` now starts with `Item 1A. Risk Factors`. The parser tests compare offsets exactly (ignoring whitespace at the edges) for heading labels, and no longer use the length range or the first-2,000 and last-1,500 windows for them. Those stay for `section_title` labels, whose boundaries are judgement calls.
- Rewrote the anchors of 75 heading labels from the old body anchors (first and last words of the body) to the headings. I proposed each heading with a throwaway script and read every one that was not plain; five needed a hand-made anchor (PM 7 and COP 1 where an earlier mention looked like a heading, BAC 7 with the company name inside its heading, MSFT 1 and SO 10-Q II.1A). `chars` is now the exact distance between the boundaries and, with the anchors, picks the one place a label means; a test requires that each label fits its document exactly once and that each anchor matches the Item heading pattern at its offset.
- Chose: `start_delta` and `end_delta` (signed, boundary = anchor + delta) are for exceptions only and are never derived from a computed reference boundary. After the convention change no heading label needs one, so none is written. A delta that skips more than 200 characters, or text that is not page furniture, is held for review (a test fails it). Held: Morgan Stanley's Q1 2019 I.2 end needs +466 and skips the last sentence of its final paragraph and a page header.
- Held, not rewritten: MSFT and LIN Item 8 are still in the body convention and carry `held: true` with a note, until they have been checked. The GE FY2018, FY2022 and FY2024 Item 7 ends and the Morgan Stanley 10-K Item 7 end are `section_title` labels and are unchanged. Morgan Stanley's Q1 2019 I.2 start is cleared: it sits after the real heading, not on the contents page.
- Consequence to check: Microsoft's title-less page headers count as the first heading of their Item (spec 4.2, the run starts at the first), so its Item 1 starts at the header `Item 1` in front of the forward-looking-statements note, 1,800 characters before `ITEM 1. BUSINESS`, and its Item 1A eight characters before `ITEM 1A. RISK FACTORS`.
- Baseline script: for heading labels it compares length only, because the anchors are headings that edgartools' text may leave out.

## W3 follow-ups: the heading scan (2026-10-04)

- Committed the throwaway scanners behind the 81% and 92% as `scripts/heading_scan.py`: a line scan for 10-Ks (Item 1A of at least 2,000 characters and Item 7 of at least 3,000) and a regex count over `visible_text` for 10-Qs (Part I Item 2 of at least 3,000, ended by the next Item 3 or Item 4; the Item 4 is the Philip Morris fix, since PM has no Item 3). It reads the filings table and `data/raw`, so it needs the stack up, and it was kept as two scans because the spec's figures come from them as they were.
- Result over all downloaded filings (2026-10-04): 10-K 319 of 392 (81.4%), 73 misses: CVX, ETN, GE, INTC, JPM, MS 8 each (all their 10-Ks), DE 7, MCD 7, SO 7, RTX 2, VZ 2. 10-Q 1,054 of 1,149 (91.7%), 95 misses: GE, INTC, JPM, MS 23 each, SO 3. The 10-K list has more names than the spec's prose (CVX, ETN, DE, MCD, SO, RTX, VZ as well as the no-heading filers), which is the heading scan's own miss list and not a parser result.
- Tested on small pages (the Item 4 end marker, a contents entry that must not hide a body, the size limits to the character) and on the 30 fixtures: the scan misses exactly the 11 10-Ks and 3 10-Qs that have no usable heading.

## W3 follow-ups: the running-header rule (2026-10-04)

- Chose: a title-less Item header (`PART I Item 1A`, `Item 1B, 2, 3, 4`) is page furniture, not a heading. Boundaries sit at titled headings; a running header in front of a heading belongs to the section before it, and one inside a section is not a boundary. This reverses the reading in spec 4.2 from the anchor-convention commit, where a title-less header counted as the first heading of its Item and Microsoft's Item 1 started 1,800 characters before `ITEM 1. BUSINESS`. Titled repeats (Welltower, Mastercard) are unchanged: one run, the section starts at the first.
- Rewrote the anchors of MSFT 1, 1A, 7, 7A and 8 to the titled headings (MSFT 1 is now `ITEM 1. BUSINESS` to `ITEM 1A. RISK FACTORS`, 54,207 characters). Only MSFT in the fixtures has this pattern. A test requires every heading anchor to have a title, and two small-page tests cover a header in front of a heading and a header inside a section.
- Changed what `held` means: it now only says the parser tests do not assert the label while Savya checks it (MSFT 8, LIN 8). The convention is a separate field, `anchors: body`, for a heading label not yet rewritten (LIN 8). MSFT 8 is rewritten and held.

## W3 follow-ups: anchors for sections found by title (2026-10-04)

- Chose: `via: section_title` labels use the heading convention too. The start anchor is the title heading (`RISK FACTORS`, `Management's Discussion and Analysis`), the end anchor is the heading the spec 4.6 table names, each boundary is the start of its anchor, and the tests are exact. 17 labels rewritten, including the three `required: false` ones (JPM and NVDA Item 8, JPM Q3 2019 I.2), whose starts are a block (the auditor's report, `INTRODUCTION`) and whose ends are `Supplementary information`, `Schedule II` and the statements of income. A test requires every title end anchor to contain the heading in a mirror of the 4.6 table.
- Moved: six ends that stopped mid-paragraph now sit at the heading: GE FY2018 Item 7 (+50), GE FY2024 Item 7 (+148, the sentence `We also use FCF* as a performance metric...`), MCD 7 (+204), JPM 7 (+242), MS 10-K 7 (+276) and MS Q1 2019 I.2 (+466). JPM Q3 2019 I.2 moved +184 as well. Each gap was read: it is the tail of the same section and its page footer, with no other section's heading in it. Morgan Stanley's Q1 2019 I.2 end therefore needs no delta.
- Held, not rewritten: GE FY2022 Item 7 (`anchors: body`, `held: true`). Its end anchor is 47 characters before `OTHER FINANCIAL DATA`; the gap is ` *Non-GAAP Financial Measure 2022 FORM 10-K 29 `.
- Changed: `anchors: body` is now the only body-convention marker (LIN 8, GE FY2022 7), and the loose parser checks apply to it alone.

## W3 follow-ups: the 10-K miss list (2026-10-04)

- Recorded the 73 10-Ks that headings alone miss, by layout, in spec 4.6 and 7: no Item headings or an index at the end 31 (GE 8, INTC 8, MS 8, MCD 7), an Item 7 heading that is a pointer 38 (JPM 8, SO 7, CVX 8, ETN 8, DE 7), by reference 4 (RTX 2, VZ 2). The fallback can recover 69, so the ceiling is 388 of 392, 99.0%. Spec 4.6 used to name two layouts and only the fixtures' companies.
- Found by reading the heading lines of one recent 10-K each: Chevron, Eaton and Deere put the Item 7, 7A, 8 and 9 headings one or two lines apart, a cross-reference block, and the MD&A title elsewhere. That is 23 of the 38 pointer-layout misses with no fixture; JPMorgan and Southern Company are the only fixtures with a pointer Item 7. The reading is from the heading lines, not a full inspection, until a fixture and its labels exist.

## W3 pending steps: the filers' own indexes (2026-10-05)

- Checked the 11 asserted labels of the GE, INTC and MCD fixtures against each filing's own cross-reference index, mapping the index page ranges to the printed page footers (throwaway script, not committed). Nine agree to the page. INTC Item 7 (pages 18-36) takes in page 33, which Intel's index gives to Item 7A; MCD's index gives Item 7 pages 3-33, a span that also covers Items 1, 1A, 2 and 3, while the label is the MD&A block on pages 6-24. Neither label is changed.
- Rewrote GE FY2022 Item 7 to the heading convention, approved on the condition that GE's index puts `OTHER FINANCIAL DATA` outside Item 7: the index gives Item 7 pages 6-29, and `OTHER FINANCIAL DATA` is the first heading on page 30, which it gives to Items 5 and 1A. The label runs from the MD&A title to `OTHER FINANCIAL DATA.` (119,560 characters, 95 more than the body anchors) and is no longer held or `anchors: body`.
- Added `index_pages` to the 11 labels checked: the filer's index pages exactly as printed, topic order kept (INTC 7 is `29-32, 18-29, 34-36, 65-72`). INTC 7 and MCD 7 have notes saying why their pages differ. A label test requires it on every present label of a filing that has one, in page-range form.
- Rewrote LIN Item 8 to the heading convention, as MSFT Item 8 was: `ITEM 8. FINANCIAL STATEMENTS AND SUPPLEMENTARY DATA` to `ITEM 9. CHANGES IN AND DISAGREEMENTS ...`, 213,604 characters, each heading the only one in the document. Against the body anchors it starts 52 characters sooner and ends 1,394 later (the rest of the quarterly data, the (a) table of 2019 and 2018 charges, the page footer). Still held for Savya's spot-check. No label is `anchors: body` now; the convention stays defined in the spec, `tests/helpers.py` and `scripts/show_boundary.py`.
- Changed the edgartools baseline (`make baseline`) to compare boundaries, not only length, for the heading-convention labels. edgartools' text is located in our `visible_text` by its first and last 200 squashed characters (then 100, then 50, each occurring once); its start may sit up to the start heading plus 200 characters of furniture after ours, its end up to 200 before ours or take in the next heading. 93 of the 96 present labels located, 0 unlocated (edgartools has no text for the other 3). 32 disagreements on 29 labels (was 22 on 12 fixtures, length only): 17 are page furniture in front of our heading that edgartools gives to the section after (`Table of Contents` 15 characters: COST I.2, HD I.2 and II.1A, LIN 1A, 7, 7A, 8, NVDA 7; `PART I`/`PART II`: MA 1, 1A, 7, 8; a page number: RTX FY2019 1, 1A; `Table of Contents Index to Financial Statements`: SO 1A, 8, SO 10-Q I.2), which spec 4.2 gives to the section before. The other 15, on 12 labels, are layouts: edgartools has no text for COP 1 (combined "Items 1 and 2"), INTC 7 and MCD 7 (index layouts); runs GE FY2022 7 on 1,308 characters and GE FY2024 7 on 6,822 past `OTHER FINANCIAL DATA`, which both indexes put outside Item 7; finds GE FY2018 7, MS 10-K 7 and MS Q1 2019 I.2 elsewhere (no Item headings); runs JPM 7 from the five-year summary before the MD&A into the financial statements; starts SO 7 at the Item 7 heading before the 7A heading; and runs COP 7A from its heading through Item 8 to Item 9B. No label changed.
- Cleared the last two held labels, MSFT Item 8 and LIN Item 8, after Savya's spot-check: both start at the titled ITEM 8 heading (the furniture before it stays with the previous section) and end at the ITEM 9 heading. No label is held; the parser tests now assert 93 found Items.
- Changed the baseline tolerance (Savya): edgartools' start may also be up to 200 characters before ours, so page furniture in front of our heading is allowed on that side too. 15 disagreements on 12 labels remain, all layouts; spec section 6 lists them. GE's own index supports our GE FY2022 and FY2024 Item 7: edgartools runs on to `RISK FACTORS`, onto page 30 (Items 5 and 1A) and page 25 (Item 1C), past the index's Item 7 pages.
- Removed the body convention (Savya), now that no label uses it: `uses_heading_anchors` and the loose locating in `tests/helpers.py`, the loose parser checks in `test_item_parser.py`, the body-anchor checks in the baseline script, the convention column in `show_boundary.py`, and its description in the spec and the label header. Every label has heading anchors, and a label test rejects an `anchors` field. Eight tests that covered only the body convention are gone.
- Added `tests/` and `scripts/` to mypy in `make lint` (Savya; CI runs `make lint`), non-strict: a second run turns off strict's typing requirements on the command line (`MYPY_LOOSE` in the Makefile), so unannotated test code passes and wrong types fail. `src/` stays strict. It found five type errors, fixed: a test's kwargs type, an untyped dict in a fixture test, and the sync Redis `pttl` result compared as an int. `tests/helpers.py:105` (a strict-only `Any` return) is fixed too. Strict on tests and scripts would report 11; not chosen.

## W3 pending step 3: the pointer-layout fixtures (2026-10-05)

- Added one recent 10-K each for Chevron, Eaton and Deere, the three pointer-layout filers that had no fixture (23 of the 38 pointer-layout misses): CVX FY2025, ETN FY2025, DE FY2025, 666,320 bytes compressed (33 fixtures, 7.71 MB). `heading_scan` gives the same shape in every year (Item 1A found, Item 7 a 170 to 274 character pointer), and the oldest and newest filings of each were read side by side: the same layout, so no older year was added. `visible_text` takes 0.26 s (CVX), 0.14 s (ETN) and 0.39 s (DE).
- Chose: each Item 7 ends where the filer's own pages say (Savya). Chevron's Financial Table of Contents lists the MD&A from page 35 to page 60 and Reports of Management on page 61, whose heading is Management's Responsibility for Financial Statements (`index_pages: '35-60'`). Deere's FY2019 pointer gives pages 22-32, and page 33 of FY2019 opens with the statement of consolidated income; FY2025 ends at the same heading, which now has SUPPLEMENTAL CONSOLIDATING DATA before it. Eaton gives no pages: its MD&A is the last part of the document, so the label ends at FORWARD-LOOKING STATEMENTS on the last page and is held for Savya.
- Checked: each 7A pointer's target is inside the Item 7 span (CVX Financial and Derivative Instrument Market Risk, ETN Market Risk Disclosure, DE Financial Instrument Market Risk Information), so all three are `pointer`. Item 8 is `present, required: false` in all three: the statements are a block of their own.
- Changed: `index_pages` may sit on one label outside an Item-index filing, with a note (CVX 7). The test counts are derived (fixtures from the manifest, coverage misses named, statuses checked against the pins), in a commit of their own before the documents, so that every commit stays green; the labels came with the documents for the same reason. ETN, not INTC, is now the latest 10-K in the set.

## W3 Item parser, stage 1: Item headings (2026-10-05)

- Changed (Savya): Claude implements `items.py`, in two stages; CLAUDE.md and STATUS say so.
- Chose: a heading is a block that begins with "Item N" (spec 4.1), so `text.py` gained `visible_text_and_blocks`, the same string plus where each block starts. Checked first: the string is identical on all 33 fixtures and all 83 `via: heading` anchors sit at a block start. Mentions inside sentences are excluded by position, not by guessing from the words around them.
- Chose: per Item, the longest candidate wins (TRD step 3): a contents entry runs a line, the body runs pages, so the contents page is skipped without being detected. Pointer and by-reference are read from the wording of a short Item (under 2,500 characters, the first 600), before the length floors and the order check. Not for 10-Q Part II Item 1A: JPM's and SO's real statements say "Refer to" and "See".
- Found on the fixtures and fixed, each with a test: a bare "Item 1" alone in its block is a page header even when a heading follows (MSFT); a block that follows a comma, has a comma after the number, or has a title over 150 characters is a sentence (JPM 10-Q, PM, MA's "Special | Items 2,3" cells); a title cut on "and" goes on in the next block (LLY); a repeat must start with the first heading's title, so Conoco's sentence "Items 1 and 2—Business and Properties, contain ..." is not merged with the heading after it, while Mastercard's "... - NOTES TO ..." headers are.
- Added: floors for 7A (500) and 8 (2,000), beyond the spec's suggestion, so a contents entry never passes as a section.
- Result: 21 fixtures pass both fixture tests (BAC except its Item 7 title, held for Savya), 12 wait for stage 2 as strict expected failures, every fixture is well formed and parses in at most 1.1 s. Two small-page tests passed shortened headings to `begins()`; corrected to the headings the pages print.

## W3: ETN Item 7's end, BAC Item 7's title, the coverage metric (2026-10-05)

- Decided (Savya): ETN FY2025 Item 7 ends before FORWARD-LOOKING STATEMENTS. That section's first sentence, "This Annual Report on Form 10-K contains forward-looking statements", makes it a disclaimer for the whole 10-K, not part of the MD&A. The label is no longer held, so no label is held. Its Item 7 is now asserted and needs the title fallback, so ETN joins the stage-2 fixtures (13).
- Decided (Savya): `Section.title` is the heading as printed. BAC FY2020 Item 7's label title now includes "Bank of America Corporation and Subsidiaries", which is what its heading block says, and its expected failure is gone. The spec (section 2) adds that chunk headers, retrieval filters and the UI take the Item's name from `item_code` through the planned `section_kind` mapping, never from the title.
- Added `scripts/item_coverage.py`, the W3 coverage metric (spec 7): `parse_items` over every downloaded 10-K and 10-Q, the found rate of each required Item, coverage with and without the by-reference filings, misses by company and status, and outliers (a section over 40% of its document, a filing whose sections are out of Item order). It reuses the heading scan's loader. Stage 1 result: 10-K 77.6% (78.4% without by-reference), 10-Q 84.2%, below the heading scan's 81.4% and 91.7% because of two parser misses the scan does not have (a 10-Q contents page that ends in Part II, and NEM's long heading block). The 40% outlier is mostly Item 8 in a 10-K and I.2 or II.1A in a 10-Q, which is normal; the count by Item is printed so the rest stand out.

## W3 Item parser, stage 2 preparation (2026-10-05)

- Changed (Savya): a 10-Q heading's Part comes from a PART heading only while it is usable, that is until the Item numbers start again; otherwise from Form 10-Q's fixed Item titles; a restart of the numbers decides only for an unrecognised title. The old rule carried a contents page's PART II into a body with no PART I heading. 10-Q coverage 84.2% to 90.3%: Bank of America, Linde, Netflix and Palantir recovered. Bank of America's I.2 was checked: it starts at the body's MD&A heading and ends at Item 3, and the statements come after it.
- Changed: the 150-character title test stops at the first " (". Newmont's and Costco's Item 7 heading blocks add "(dollars in millions, except per share ...)" and "(amounts in millions, ...)", 171 and 175 characters, so the real heading was read as a sentence and the contents entry won. The title keeps the note, as printed. Coverage now equals the heading scan: 10-K 81.4%, 10-Q 91.7%; every miss left is a title-fallback layout or by reference.
- Added `scripts/show_section.py ACCESSION ITEM` (the parser's cut of one Item of any downloaded filing, like show_boundary) and, to the coverage report, a per-company median check: a section under half or over twice its company's median for the same Item and form (3 filings at least). The five outliers Savya named are real boundaries except COP's 10-Q II.1A, where a 151-character contents entry with dot leaders beat the body's 144-character "no material changes" statement under longest-wins; the order check rejected it. Recorded as a weakness for short Items, not fixed in this step.

## W3 Item parser, stage 2 preparation, round 2 (2026-10-07)

- Fixed (Savya): contents lines are left out before the longest-span comparison. A contents line is shorter than 300 characters and its title is followed by dot leaders or only a page reference ("57", "Pages 3-33"), or, in a one-block line, ends in the page number. A page number after a full stop is a footer, not a reference, and a short pointer ("Refer to ... on pages 119 to 126.") has words after its title, so neither is a contents line. COP's 10-Q II.1A is now the body's statement; coverage unchanged; no filing has Item order broken. The 332 found sections under 300 characters are all 10-Q II.1A statements; none is a contents line.
