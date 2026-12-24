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
- Decided (Savya): an embedded Item ends a section only if no content of that section comes after it; adjacent ends it, nested stays in. Changed two labels: Morgan Stanley FY2018 1A ends at Selected Financial Data (138,490; 67,735 characters, was 71,890), which follows the risk factors directly; McDonald's FY2019 7 ends at SELECTED FINANCIAL DATA (91,843; 71,854, was 79,025): page 22 is the selected data (Item 6, on page 22 in McDonald's index), pages 23-24 are Item 5 material (stock performance graph, market for the common equity), so no MD&A text follows. Checked the other labels for embedded Items: nested and unchanged are Intel FY2025 7 (the 7A block on page 33, then Critical accounting estimates), GE FY2018 7 (Mine Safety Disclosures on page 68, MD&A through page 77) and Deere FY2025 7 (SELECTED FINANCIAL DATA, then FINANCIAL INSTRUMENT MARKET RISK INFORMATION). Mastercard and Welltower only repeat their own Item heading as a page header.
- Added: 10 held-out labels (`tests/fixtures/filings/heldout_items.yaml`), title-found required sections from other years of the stage-2 filers, labelled by reading before any rule ran and committed before scoring. Their documents are in data/raw, not fixtures.
- Prototype (scratch, not committed), end rules scored on the 19 title-found fixture labels and the 10 held-out. As specified, the combined rule (refined C, the filer's index choosing the end page and the vocabulary the place on it, where an index exists; otherwise A, vocabulary or Item heading, ignoring anything less prominent than the section's heading) gets 20 of 29 exact, 6 of 10 held-out. Refined C fixes the four ends that fell one character early on a page footer, and merging Intel's topic ranges across the one-page 7A gap makes Intel 7 exact. After that first run, two variants from fixture failures (Item headings exempt from prominence, for SO; nested when the section's own title repeats as a page header after the candidate, for CVX) and C* (the earlier of vocabulary and prominence on the end page, for GE FY2024) give 26 of 29 and 9 of 10 held-out; the held-out had been seen by then, so the 9 is not a clean held-out score. Still wrong under every rule: DE FY2025 7 (FORWARD-LOOKING STATEMENTS inside the MD&A, nothing marks it), MCD FY2019 7 (the cap is not taken: SELECTED FINANCIAL DATA is smaller but bold, the MD&A title larger but plain) and the DE FY2021 held-out (+16: its end heading is split across two blocks). The rule to build is Savya's choice.

## W3 Item parser, stage 2: the section-title fallback (2026-10-08)

- Decided (Savya, 2026-10-07): build combined\* (C\* where the filer's index places the section, A++ otherwise). Nesting under the section's own page headers, on a later page only, overrides "an Item heading is top-level". An exact SEC Item title is top-level like an Item heading unless nested, kept because it made MCD FY2019 7 exact and broke nothing (27 of 29). Held-out scores are always given as both numbers: 6 of 10 clean, 9 of 10 after changes made with the held-out visible. DE FY2025 7 and the DE FY2021 held-out are known misses.
- Built: `text.visible_layout` (one HTML pass; each block's font size, bold and capitals, and the first block after each page break; same text and blocks as before) and the fallback in `items.py`: the first title heading (not an Item heading's title, a contents row or group, or a page footer; up to two lead capitals words; over blocks of one look), pages numbered from their footers, end by index or by vocabulary with the explicit precedence. A heading section ends where a title section starts inside it (Southern Company's 7A). Title sections pass the floors and are not in the order check.
- Fresh held-out (6, labelled and committed before any rule ran on them, scored once): 3 of 6. Misses, kept as known misses with no rule change: DE FY2023 7 (FORWARD-LOOKING STATEMENTS, as DE FY2025), MCD FY2023 7 (an index entry that gives only the first page), INTC Q2 2023 I.2 (a footer longer than the 40-character zone, taken as the title start).
- Coverage: 10-K 81.4% to 99.0% (100% without the four by-reference filings), 10-Q 91.7% to 97.0% (JPM's 23 have no MD&A title; INTC 11).

## Frontend: a Next.js public site replaces Streamlit (2026-10-08)

- Decided (Savya): ADR-014 is accepted as drafted in the proposal: Next.js App Router, TypeScript, Tailwind and shadcn/ui; one VM behind Caddy, same origin; refresh token in an `HttpOnly` cookie, access token in memory. ADR-006 (Streamlit) is superseded. Rejected: keeping Streamlit, a Vite SPA, Streamlit with a static landing page, Vercel for `web`, tokens in `localStorage`, and a full BFF for v1 (it stays the fallback).
- Decided (Savya): the plan is the proposal's Option B with one change, the MCP server stays (a thin client of `/v1`, with its security pass in W17). Two setup weeks, W7b and W7c, go before W8, named as W3b is. The auth backend moves from W16 into W7c. New total: 21 weeks (was 19). Option B alone was 20.5; keeping MCP adds 0.75, and dropping the Evaluation page takes off 0.25. The W3 follow-up line (the contents-page nesting tiebreaker) has no weeks of its own.
- Decided (Savya): prices, indicators, charts, news sentiment, anomalies, the screener, the alert engine and Grafana move to a new "After v1.0" section of TRD section 12 and the PRD. They are not deleted. Price and news redistribution has to be settled before any page that shows them goes public.
- Decided (Savya): the PRD drops the "No JavaScript frontend" non-goal and keeps "No monetization": the site is free, sign-up exists only for the watchlist, no paid tier. The Admin and Evaluation pages are dropped in favour of FastAPI `/docs` and the README. The landing page's feed is the latest filings and risk-factor changes across the universe, not price movers.
- Decided (Savya): `web/` is in the repository layout. API changes approved: the refresh cookie and `POST /v1/auth/logout`, a section range or anchor parameter, a latest-risk-changes endpoint, and the trusted forwarded IP from Caddy. Not in v1: password reset and email verification.
- Decided (Savya): npm dependencies approved for the setup weeks: `next`, `react`, `react-dom`, `typescript`, `tailwindcss`, `openapi-typescript`, `vitest`, `@playwright/test`, `eslint`, and shadcn/ui components copied in. Anything else needs Savya.
- Changed: W3 is ticked in TRD section 12, and one follow-up line before W5 names the contents-page nesting tiebreaker for the DE and INTC known misses.
- Chose, not asked: W16 keeps its name and shrinks to 0.25 week (API keys, watchlist and its page, account delete), by the proposal's arithmetic, which is thin; the re-estimate after W7c decides. The Markdown renderer and a chart library are not on the approved list, so the TRD says they are not chosen yet.
- Not done: TRD section 8 (the endpoint table) and the MCP tool table in section 7 are not edited, so they still list `get_watchlist_alerts`, `run_screen`, the prices, sentiment, anomaly, screen and admin endpoints and the Evaluation page's `/v1/evals/latest`. The four API changes are in ADR-014 and go into section 8 when built. `src/marketlens/ui/` (an empty `__init__.py`) is not removed; this is a documents-only change.
- Approved (Savya, 2026-10-08): for W7b, the packages shadcn/ui components themselves require (Radix primitives, `class-variance-authority`, `clsx`, `tailwind-merge`, `lucide-react`). The Markdown renderer and the chart library are chosen in W7b/W8 and need Savya. `src/marketlens/ui/` (only `__init__.py`) may be deleted in W7b when `web/` is created.

## Week 4: the contents-page nesting tiebreaker (2026-10-08)

- Verified first (step 1a, `scratch/contents_check.py`): Deere's contents page (FY2022-FY2025) lists the Items and nothing under them, so it does not support FORWARD-LOOKING STATEMENTS as an MD&A subsection; Intel's four 10-Q contents pages checked (2021-04-23, 2022-04-29, 2023-07-28, 2024-11-01) all list "Non-GAAP Financial Measures" with a page under the MD&A group, before the "Risk Factors and Other Key Information" (or "Other Key Information") group. So the tiebreaker is built, for Intel; it cannot change Deere. Deere's Item 1 text does call the heading "Management's Discussion and Analysis ... -Forward-Looking Statements", but that is a sentence, not a contents page, and is not used.
- Fresh set 3 picks (4 sections, `fresh3_heldout_items.yaml`), chosen by calendar spread and read by hand before any tiebreaker code ran: DE FY2022 Item 7 (earliest unlabelled year of FY2022-FY2024), INTC Q3 2022 I.2 (middle of the quarters that end at Non-GAAP Financial Measures), CVX FY2022 Item 7 (Financial Table of Contents lists MD&A subsections: a guard that the next group still ends the section), MS Q1 2022 I.2 (contents lists subsections under a bold row: same guard). One slip, logged: the tiebreaker code was first drafted in the working tree before the labels were written; it was never run, and was stashed so the labels are committed first.
- Built the tiebreaker (spec 4.6): a heading the contents lists under the section's row is nested. "Under the row" means rows printed less prominently than it, up to the first row that is not, because Intel's group heading is a point larger than its topics and Morgan Stanley's top-level rows are bold and its topics plain; a flat list lists nothing (the safe side). Applied as a skipped vocabulary end, a skipped prominent block on the last indexed page, and a continuation when the index's end lands on a listed heading.
- Decided, not asked (a bug, not a rule): the first fresh-2 run showed Intel Q3 2024 ending 8,789 too long, because its cross-reference index lists the MD&A title as a cell of its own and the page-header nesting read it as a page header, so "Risk Factors and Other Key Information" was nested. The index (`index_span`) is left out of that search. The 29 were rescored after it (27, no line changed) before fresh 2 was run again (6 of 6) and before fresh 3 was scored (once: 2 of 4). Fresh 2 was therefore scored twice and its second number is tuned; it is reported with both.
- No rule was changed after fresh 3. Its two misses are known misses: DE FY2022 7 (Deere's contents lists nothing under the MD&A) and INTC Q3 2022 I.2 (+22: the 18-point "Other Key Information" group heading is not end vocabulary, so the continuation lands on the market-risk heading after it).

## Week 4: the W3b spec (2026-10-08, docs only)

- Wrote `docs/specs/xbrl-facts.md`. Measured before writing, on companyfacts for 8 companies fetched through our own client (cached, git-ignored) and on the cover tags of all 1,541 downloaded documents: `fy`/`fp` are the filing's labels (one AAPL quarter appears under four of them); 10-Q durations start exactly on the fiscal-year start (442 of 442) and discrete quarters the day after the previous balance-sheet date (402 of 402), so periods are matched by date against the filer's own fiscal calendar, not by length in days (Costco's quarters are 12 and 16 weeks); the facts' own `fy`/`fp` mode agrees with the cover tags 143 of 143 times, so it is the fallback for the 88 untagged documents.
- Chose, not asked: `financial_facts` is a plain table, not a hypertable (about 1.2 million rows, written in filing order so inserts keep landing in old chunks, queried by company and concept); the TRD's fiscal-period rule is flagged as wrong, not edited; column renames (`filing_fy`, `filing_fp`, `filed_on`) so nobody labels a period with the filing's fiscal year again; a 0.1% rounding tolerance for `restated` (159 of 195 revisions are rounding); the admin endpoint is protected by a static token that fails closed plus no public route, as the recommendation (3 options in the spec).
- Left for Savya, in spec section 13: the TRD edits, `metrics_resolved` as a table, derived quarters against the PRD's "exact" acceptance, dividends, shares outstanding for META and BRK-B, gross profit (a gap for 5 of 8), a weekly refresh for amendments, `job_runs` on W2's tasks, `hypothesis`, two modules outside the TRD layout, `companies.fiscal_year_end`.

## Week 4, part 2: parser freeze and Intel check (2026-10-08)

- Decided (Savya): the Item parser is frozen. DE FY2022-FY2025 Item 7 stay known misses, and no rule reads prose from Item 1.
- Read (`scratch/intc_checks.py`): INTC 10-Q I.2 ends. 2019-04-26, 2019-07-26 and 2019-10-25 end exactly at the `OTHER KEY INFORMATION` heading (14 pt, bold, capitals; Intel's 2019 contents lists the market-risk section under the MD&A, so it is inside): right. 2023-10-27 ends at the `Quantitative and Qualitative Disclosures About Market Risk` heading, 224 characters after the 18-point `Other Key Information` heading and its `Form 8-K Disclosable Events` paragraph: wrong, 224 too long (known miss). The four ending at a Non-GAAP table header are short of `Other Key Information` by 6,012 (2021-04-23), 5,979 (2021-07-23), 5,978 (2021-10-22) and 6,613 (2023-04-28) characters. Known misses, no rule change.

## Week 4, part 2: W3b build (2026-10-08)

- S2: `fiscal_label` takes the year and period (not a `CoverTags`) and returns `(label, reason)`, so the same function validates the tags and the facts' labels and the job can count rejections by reason. A 10-K accepts `FY` and `Q4` only (Q4 mapped to FY); the spec first said "any other value is mapped to FY", which would have hidden a mis-tag (spec 7.3 corrected).
- S2: `parse_year_end` takes one numeric pattern for `--12-31`, `12/31`, `8/31` and `12-27`; a month abbreviation ("Sept.") is not a month name and gives None (none of the 1,453 tags uses one).
- S3: `Fact` is a frozen slotted dataclass, not a pydantic model (spec 2 said BaseModel): 1.2 million rows pass through it and the payload is validated by `_read_row` anyway. Duplicates inside one payload are collapsed in `flatten` because one `INSERT ... ON CONFLICT DO UPDATE` cannot touch a key twice. Inserted vs updated is counted with `RETURNING (xmax = 0)`; rows the WHERE leaves alone are not returned and count as unchanged.
- S4: checked every candidate concept against the 50 cached payloads (`scripts/facts_coverage.py --cache`). Changes to the spec's lists, each from a company with no value: `RevenuesNetOfInterestExpense` last in revenue (Goldman Sachs, Morgan Stanley); `LongTermDebtAndCapitalLeaseObligations` last in long_term_debt (Southern, Verizon, Philip Morris, Marathon); overrides CAT and WELL (`NetIncomeLossAvailableToCommonStockholdersBasic`), MA (`ProfitLoss`, noncontrolling interests immaterial) and VZ (`PaymentsToAcquireOtherProductiveAssets`), all in a new `append` mode. Gaps accepted as reported-only: banks and insurers for operating income, gross profit, R&D, capex; 13 companies print no total liabilities; BRK-B and V have no EPS or diluted shares (class dimensions); META, BRK-B, MA and V have no shares outstanding. BAC's CIK carries the entity name "BofA Finance LLC" in companyfacts, a quirk of the SEC's name field; its facts are the parent's (revenue, assets and the rest resolve).
- S5: `metrics.py` resolution. The fiscal calendar comes from `filings` rows, so a fact is placed by exact date (a year start, or the day after the previous period's end), as the spec says; 0 days of tolerance. A discrete Q4 or `ytd_difference` needs the cumulative figure (the 9-month figure for Q4) as a fact: a company that printed only discrete quarters would get no Q4. Real 10-Qs always carry the year-to-date figures, so this was not worth a second rule.
- S5, found on the NVDA fixture: the facts' `fy`/`fp` labels are wrong for some untagged filings (the SEC derives them; NVIDIA's 10-Qs ending 2020-04-26 and 2020-07-26 are labelled fiscal 2020, the same as the year before, and collide with it). So the fallback of spec 7.4 is not "the facts' label": `fiscal.repair_facts_labels` gives a facts-sourced 10-Q its year from the next 10-K (or the previous plus one) and its quarter from the months to that year end (9, 6, 3) or from the previous one (3, 6, 9); a tag-sourced label is never touched. The earlier check of 143 agreements was on tagged filings plus 11 untagged filings of four companies, none of which hit the bug.
- S5: the five payload fixtures are `tests/fixtures/sec/companyfacts_<TICKER>.json.xz` (12 KB each, built by `tests/fixtures/sec/build_facts_fixtures.py` from the payload cache), not plain JSON through `build_fixtures.py` as the spec said: compressed they are small, and the builder reads the cache that the facts task fills, not `tests/fixtures/sec/raw/`.
- S6: the fill reads every 10-K/10-Q document's first 4 MB each run (to know which labels came from tags, since the schema has no column for it, and the repair must never touch a tag-sourced label); about 120 MB per company, a minute or two for the weekly full refresh. A cheaper way is a `label_source` column; not worth a schema change now. `xbrl.py` imports `metrics.py` and `fiscal.py`; `metrics.py` imports `Fact` only for the type checker (`TYPE_CHECKING`), and `FACT_TAXONOMIES` moved to `db/models/financial_fact.py` next to `FACT_FORMS`, which breaks the cycle without a new module.
- S7: `job_runs` is written by a `Recorder` in `workers/tasks.py`, best effort (a failed write is logged and never fails or delays the task, so a database outage cannot stop ingestion). W2's three tasks go through `run_exclusive` (job_type is the task name), `daily_filings` records itself and its chain's ids. One row per Celery task id, so a retry updates the same row (attempt = retries + 1) and a transient error leaves it `running` until the last retry. A skipped run is a `skipped` row.
- S7: new file `core/queue.py` (outside the TRD layout, noted for Savya): the API and the workers are independent layers (import-linter), so the API cannot import the Celery tasks it must start. `publish_task` sends a task by name with an id the caller chose, to the `io` queue, from a throwaway Celery client; `core` may import Celery. The queueing logic (`queue_company_facts`, `refresh_company_facts`, `companies_with_recent_filings`) is in `ingestion/xbrl.py`, below both layers, with `publish` injectable for tests. Jobs are committed before they are published.
- S7: `queue_company_facts` returns the live job of a ticker (`reused`) instead of a second one; an unknown or out-of-universe ticker queues nothing for the whole request. The weekly beat entry is `refresh-company-facts-weekly` (Sundays 04:30, `kwargs={"full": True}`), the daily one 04:00.
- S8: admin API. `require_admin` (`api/deps.py`) is the one place that decides admin: no `ADMIN_TOKEN` gives 503 for every admin route, a missing or wrong bearer token 401 with `WWW-Authenticate`, compared with `hmac.compare_digest`; the log carries a 8-character hash of the token, never the token. Errors are RFC 9457 problem JSON with a `request_id` (`api/problems.py`), and every response carries `X-Request-ID`. A new file each, in `api/` (the layout names routers, dependencies and auth there). The task publisher is a dependency (`get_publisher`) so tests send nothing to a broker. The idempotency key is stored as its SHA-256 in Redis for 24 hours (`SET NX`), with the response; a replay carries `Idempotent-Replay: true`.
- S8: `Settings.admin_token` is a `SecretStr`, at least 32 characters, blank means unset (and so disabled). `.env.example` lists it.
- S8: the company sync now fetches each company's submissions file (50 cached requests) for `fiscalYearEnd` (decision 13). A missing, unavailable or odd value leaves the column as it was and is logged; a 403 still stops everything. The 50-company sync tests now take about 5 s each, because the requests go through the real token bucket; the new tests use a two-company universe.
- S8: coverage reports `api/routers/admin.py` lines 117-129, 133-136 and 168-170 as not run although `tests/integration/test_admin_api.py` (41 tests) passes through them (they are the lines after the first SQLAlchemy `await` in a handler). `concurrency = greenlet` in the coverage config made pytest hang, so it was reverted; total coverage stays 99.31%, over the 75% floor. Not chased further.
- S9, found by the 50-company backfill: three 10-Qs carry wrong labels at the source, GE 2020-04-29 (its own tags say 2019 Q3) and NVIDIA 2020-05-21 and 2020-08-19 (own tags and the SEC's facts say fiscal 2020 for fiscal 2021's first two quarters). Each pair of duplicate labels made the calendar pick the later (wrong) filing. Changed decision S5: `repair_quarter_labels` replaces the label of ANY 10-Q whose dates disagree with its neighbouring 10-K (it was facts-sourced labels only), and runs over every 10-Q on each fill, so no source column is needed and the fill no longer reads documents it has already labelled. A 10-K's label is never repaired. `repaired` in the job stats shows how often it fires.
- S9: `fiscal_year_end_mismatch` compares nominal month ends on both sides, because the SEC's `fiscalYearEnd` is the last year end's own MMDD ("0926", "1227"), not nominal.

## Week 4: pre-push fixes (2026-10-09)

- A 10-K's label is now repaired against its own company's naming convention (Savya's request, changing the S9 line "a 10-K's label is never repaired"). Not by a fixed rule on the date: Home Depot and Target name the year by its start, Walmart and TJX by its end. The convention is the majority offset between the label and the nominal year of the period end, needing three 10-Ks and more than half agreeing; one 10-K in the backfill changes (TJX 0001628280-19-003834, 2018 to 2019). The cost: a company that really changes convention is read as wrong in its minority years; none of the 50 does.
- `.claude/hooks/block_bad_edits.py` (PreToolUse on Bash) blocks every `sed -i` and every Python heredoc, in Python so that a missing tool cannot let everything through; unreadable input and a missing interpreter also block (`|| exit 2` in the registered command, because a command-not-found exit of 127 would otherwise be allowed). Quoted text and heredoc bodies are ignored, so a commit message that mentions `sed -i` passes.
- Splits (Savya's request): `config/splits.yaml` and a resolver step (spec 6.11), not `split_adjusted` rows in `financial_facts`: the facts table stays what the filings printed, and `metrics_resolved.split_factor` (migration `0005`, CHECK > 0, working downgrade) records what was applied. The factor is keyed on the filing date of the earliest filing in the final run of equal raw values, never the period end. Found: my first detector looked only at forward splits and missed GE's 1-for-8 reverse split of 2021-08-02; Yahoo Finance had it. Yahoo's other five entries (GE three, RTX, MRK) are price adjustments the filings do not show, so they are not in the table. CAT cannot be fetched from Yahoo Finance; its filings show no restated per-share figure.
- Concept consistency (Savya's request): `choice: company` for `cash`, `shareholders_equity` and `long_term_debt`, and a new `by` field: `coverage` (default, the concept with the most periods, ties to the map order) or `order` (the first concept with any value). `shares_outstanding` keeps its decided rule and is marked `by: order`; by coverage it would have moved eight companies (COST, DE, ETN, INTC, JPM, LIN, NEM, NVDA) from a thin period-end series to the cover count, which is a different date, so I did not do it without asking. Cost, measured before the change: six company series lose periods against the union of their concepts (AVGO long-term debt 12, INTC cash 10, KO long-term debt 8, GOOGL long-term debt 5, TMO long-term debt 2, ETN cash 1); they are counted as `periods_lost`. `scripts/facts_coverage.py` now ends with the mid-series definition switches of the `choice: company` metrics.
- Provenance (Savya's request, done before the derived-basis guard instead of after it, because the guard reads `restated`, which only means something once a split no longer sets it). The resolver builds runs of exactly equal raw values per slot and cites the earliest filing of the last run; `restated` is any step from one filing's value to the next that moves by more than 0.1% and is not a split or its rounding (spec 6.4, 6.5). `Pick` gained `last_filed_on`. Simulated before building: 17,121 of 25,607 citations change, no value changes, `restated` goes from 660 to 491.
- Derived-basis guard (Savya's request): a derived quarter is refused (`derived_impossible`, `derived_basis`, spec 6.7), not stored. `non_negative` is a new field in the concept map for six metrics. The recast test is a heuristic and a parameter (`RECAST_TOLERANCE`, 5%): an operand revised by a filing after the other's last print by more than 5% of the result. Measured on the backfill: it flags 125 of 8,129 differences, a quarter of them in company-years that fail the sum-to-year check (the base rate is 1%), so it is no proof of a recast, only a reason not to publish a number. A refused difference no longer counts as `derivation_conflict` against a reported quarter.
- `dividends_paid` takes one concept per company (Savya's request, from the AVGO sum-to-year failures: the per-period fallback gave Q1, Q4 and the year as total dividends and Q2 and Q3 as common-only, so each year was short by the preferred dividends, 149 M). It also fixes META 2025. It costs COST 4 rows. `dividends_per_share` (declared against paid) would fix COP and LLY 2019 but costs 59 rows (LIN 14, PG 10, COP 9, BAC 7); not done, not asked.
- Concept choice, newest period first (Savya's request): of the 38 reported rows the first version lost, three companies lost their newest value (GOOGL long-term debt 2025Q2 to 2026Q2, INTC cash to 2026Q2, KO long-term debt 2024Q2 to 2026Q1). `by: coverage` now only considers concepts with a value for the newest period. Cost, measured by resolving in memory: GOOGL long-term debt loses 16 older periods, KO 21, INTC cash 13, and gains the newest 5, 8 and 10. `concept_choice_changed` compares with the concept most of the stored rows come from.
- `shares_outstanding` by coverage (Savya's request, reversing decision 5 of 2026-10-08): DE, LIN, NVDA, NEM and JPM had 3, 4, 8, 8 and 8 of 31 periods from the period-end count and now take the cover count, 134 more rows in all. The two counts are as of different dates, so each row's date comes from its source fact (`financial_facts.period_end`: the cover date for a cover count); no column was needed, so migration 0005 did not change. `scripts/facts_coverage.py` prints the lag per company.
- Split check in the refresh (Savya's request): the detection moved from `scripts/detect_splits.py` into `ingestion/metrics.py` (pure, so the worker and the script share it; no new file) and runs inside every facts job, not only in a separate step after the weekly refresh, because the weekly refresh only queues the per-company jobs and a check after "the resolve" has to be in the job that resolves. The job fails before it replaces any row and rolls back its transaction (the facts are not stored either), naming the ticker, the ratio, the dates and the first accession at the new basis. The script keeps the whole-universe report and the comparison with the table.
- NEE revenue was wrong in every period, found reading its sum-to-year failures: with the shared list the resolver took `RevenueFromContractWithCustomerIncludingAssessedTax`, a disclosure NEE prints rounded to 0.1 bn (23.0 bn for 2022), because NEE has no `Revenues`; its income-statement total is `RegulatedAndUnregulatedOperatingRevenue` (20,956 M for 2022, as printed). One override, `prepend`. Of the 50, only GS and MS (`RevenuesNetOfInterestExpense`, intended), TJX (net sales under the including-tax concept) and NEE resolve revenue from a concept other than `Revenues` or the excluding-tax one; the other three look right, but revenue was not compared with the printed statements for all 50 beyond the ten hand checks.
- `dividends_per_share` takes one concept per company (Savya's request). Cost, measured: 95 rows (WELL 29, PG 21, LIN 14, COP 9, BAC 7, CVX 4, NEM 4, MU 3, NVDA 3, LLY 1). LLY and COP 2019 no longer fail the sum check, but because they no longer have four quarters (LLY has no Q1; COP has only the year), not because the quarters add up.
- Cumulative floor for dividends per share (Savya's request, instead of a hand-set Visa exclusion): 1% tolerance as asked, plus half a cent per quarter, because a first version at 1% alone refused Intel's 2024 year (0.25 against 0.13 + 0.13 printed to the cent). Result on the 50: 21 figures refused: Visa 15, CVX 4 (the six-month figure of 2019, 2020, 2024, 2025), NEE 2 (the years 2019 and 2020, which are right: a fourth quarter of 0.35 from a later 10-Q beats the 10-K's 0.31). Visa's reported quarters stay; Visa 2021's year (0.32) stays, as it has no reported quarter to compare.
- Rounding scan (Savya's request), run on the 25,501 rows after the second round: 5 of 597 dollar series have 3 or more exact multiples of 100 M, three wrong (rounded) and none of them fixable by an override, two genuine. Read: CSCO dividends paid (7 discrete quarters printed to 0.1 bn, up to 2.5% off the exact cumulative difference), PG R&D (all 8 years rounded), NVDA dividends paid (6 quarters, 1 M of 99 off) are rounded and stay as known gaps; META capex and VZ net income are genuine (each value agrees with the exact difference of cumulative figures). NEE, which started this, no longer shows. The scan runs in `scripts/check_invariants.py`, with the verdicts in the script, and fails for a series nobody has read.

## Plan: re-sequenced for a July 2027 campus drive (2026-10-12)

- Why: the campus placement drive is in July 2027 and the online assessments (DSA) are the gate for every target company, so the resume needs a live, measured project by about December or January, not at week 18. The plan as of 2026-10-08 put the public deploy and the load test at W18 and the first measured result at the end.
- Chose: (1) a public launch (W8b, the old W18 folded in) right after the web Ask page; (2) a new read-API unit, W5a, after W5, because the company, filing, section and financials endpoints need no retrieval and the data exists, and W7b generates its types from the OpenAPI schema; (3) auth (W7c), API keys, watchlist and the MCP server (W16, W17) after launch, since nothing public needs accounts; (4) risk changes and the classifier (W9 to W12) after those, alongside the 7th-semester mini project, which is where the fine-tuning gap in the CV gets closed; (5) 300 hand-labelled risk factors first (150 development, 150 test) instead of 800; (6) golden set of 100 for the launch, 200 with peer authors in W19; (7) ablations A1 (W6) and A6 (W7) first, A2 to A5 and A7 in W19.
- Rejected: dropping the classifier (it is the only training project); dropping auth (the watchlist and API keys need it); cutting the evaluation work (it is what interviewers probe hardest, so it was shrunk, not removed).
- Cost: the plan is still about 21 weeks. W5a adds about 1; 300 labels save about 1; W18 folds into W8b. The first live version arrives after about week 13 instead of week 18. Re-estimate at the W8b checkpoint.
- Also decided: refresh-token reuse detection and the grace window are stretch items in W7c, rotation is required; the item parser stays frozen; the DSA preparation for the online assessments has priority over any unplanned project (ClipNex waits until after placements).
- Files changed: TRD section 12, PRD section 8 (release plan), ADR-014 (dated update), STATUS.md (shortened; the full previous text is in `docs/status-archive.md`).

## Plan: the v0.2 launch is split in two, and W5a comes first (2026-12-20)

- Why: internship applications are being decided in January, and a single v0.2 launch means no live URL until about March.
- Chose (Savya): **v0.2a "Data site, public"**, target live by 2027-01-25: W5a (this week), W7b (frontend setup), W8a (landing page with company search and latest filings; company page with key financials; financials table and compare; filing viewer; no Ask), W8b-1 (deploy: VM, Caddy, backups, the two pre-deployment items in STATUS, Locust on the read endpoints, one measured p95). Gate: a live URL and a measured p95. **v0.2b "Filing answers"**, target before the midsems on 2027-03-03: W5, W6, W7, W8 (Ask page and answer eval), W8b-2 (redeploy, Locust on Q&A). Gate unchanged: recall@5 at 0.85, an eval report, a Q&A p95.
- Rejected (Savya): keeping one launch.
- Found: the 2026-10-12 entry above says the data behind the section endpoint exists. It does not on `main`: `parse_items` is a pure function, there is no `filing_sections` table and no `parse_sections` step (TRD 4, step 3), and migrations stop at 0005. So W5a starts by storing sections, and `section_kind`, planned for W5, moves into this week because it belongs on that table.

## W5a: stored sections and the public read API (2026-12-20)

- **An older draft of the sections table exists and was not merged.** The local branch `week-5-chunking` (4 commits of 2026-10-12, never pushed) has its own migration `0006`, `FilingSection` model and `ingestion/sections.py`. This week is built from `main` as asked, and that branch is untouched. Reused from it: the NUL rule, the `char_count = length(text)` CHECK and the idea of retrying filings that failed after their download. Different here, because the session prompt says so: an upsert that keeps section ids instead of delete and insert, `ON DELETE CASCADE`, `parse_status` and `item_statuses` on `filings`, a process pool, a Celery task. The two branches both define revision `0006`, so they cannot both be merged: when W5 starts, take only the W5 plan text from the old branch, then delete it.
- **Branch point.** `week-5a-read-api` starts at `origin/main` (`b1f9752`), one commit ahead of the local `main`, which had not been pulled.
- **The local database was empty** (the Docker volume was created on the day this started), so S0 rebuilt it with the existing targets: 50 companies, 6,860 filings discovered, 1,593 documents recorded from the disk cache and the SEC with 0 failures, 50 facts jobs succeeded (721,276 facts, 26,345 resolved metrics). There are 52 more 10-Ks and 10-Qs than on 2026-10-08 because companies have filed since.
- Baseline before any change: 2,184 passed, 1 strict xfail, coverage 99.30%, lint clean.
- `uv.lock` was written with uv 0.11.29, the version CI and the Dockerfile pin; the laptop's 0.13.1 would have raised the lock file's revision.
- **Which filings a parse run takes:** new downloads, then filings parsed by another `PARSER_VERSION`, then filings that failed after their download, newest first in each group. Retrying the failed ones is an addition to the prompt: the usual cause is a file missing from disk, and without a retry the filing would stay failed for ever.
- **Only `OSError` and `ValueError` fail a filing.** The parser never raises on odd input, so anything else is a bug in our code: it stops the run, and every filing finished before it is kept, because each filing has its own transaction.
- **A process pool for the CLI, one process in the task.** Parsing is pure CPU work, so threads would share one core. The CLI uses cores minus two, started with `spawn` (forking a process that already has an event loop and database sockets is unsafe). The Celery task parses in its own process, because `worker-cpu -c 2` is already a pool and a Celery prefork child may not start children. In both cases only one process writes to the database.
- **The nightly task takes at most 500 filings**, with a 60-minute limit. A normal night has fewer than 20; the limit matters after a `PARSER_VERSION` change, which then spreads over four nights or is run once by hand with the CLI.
- **`worker-cpu` starts without `SEC_USER_AGENT`**: the start-up check now asks for it only when the worker reads the `io` queue. `WORKER_CPU_CONCURRENCY` (default 2) is a Compose variable, not a Settings field, because only the command line of the container uses it.
- **Engine fix.** `get_session` built and disposed an engine for every request: a new pool, a new connection, a password handshake, then all of it thrown away. The API now keeps one engine and one Redis client per process, found by the URL in Settings (so the tests' dependency overrides still work), closed at shutdown. `get_session(settings)` kept its signature. The tests must call `close_clients()` themselves, because pooled connections belong to one event loop and httpx's ASGI transport does not run the lifespan. Before and after: the S10 table below.
- **The rate limiter lets requests through when Redis is down** (and logs it). Everything these routes serve is in Postgres; failing closed would turn a cache outage into a site outage. Cost: no limit during a Redis outage. The bucket is a new Lua script, not the EDGAR one, which makes callers wait and allows no burst.
- **`client_ip` ignores `X-Forwarded-For`** until W7b: a client can send any value, so trusting it now would give every request a fresh bucket. Behind Compose every host request arrives from the bridge address, so locally all callers share one bucket.
- **A cursor is checked completely** (alphabet, shape, types, id range, the form of the key) and is a 400 if we did not make it. It is not signed: it holds only a public sort key and an id, so a forged one can do nothing that a filter cannot.
- **A catch-all handler makes an unexpected error problem JSON too** (it was a plain-text 500), and a 405 now keeps its `Allow` header.
- **Two small modules not named in the prompt**: `api/caching.py` and `api/lookups.py`, beside `pagination.py` and `rate_limit.py`. Four files of one job each read better than one `utils.py`.
- **Filing lists show 10-K and 10-Q unless `form=8-K` is asked for.** The 8-Ks are discovered but have no document or sections, and 5,267 of them against 1,593 periodic reports would fill the landing page with rows that lead nowhere.
- **Why a section is missing is in the 404** (`pointer`, `by_reference`, `combined into Item X`, `not_found`, not parsed yet, not an Item of this form). An unknown Item code is a 404 and not a 422, because it is part of the path.
- **The section text is read in a second query**, after the ETag check, so a 304 never touches the text. The ETag also has a constant for the shape of the response: without it, adding a field would leave clients with the old shape for as long as they revalidate.
- **Values are decimal strings.** The column is `numeric(30,6)`; JSON numbers become 64-bit floats in JavaScript and in most other clients, which hold about 15 significant digits. Written with `format(value, "f")`, not `Decimal.normalize()`, which rounds to 28 digits and writes `1E+9`. Rejected: an integer plus a scale (awkward for every client) and floats (wrong for large values, and wrong silently).
- **`years` counts back from each company's own latest year with data** for the metrics and period asked for, so a company that has not filed this year still shows as many years, and `quarterly` can start a year later than `annual`.
- **Contract tests** run Schemathesis 4 against the started app (its real lifespan and Settings) with a fixed seed, so CI and the laptop see the same 40 requests per route; each generated request with path parameters is sent again for a filing and company that exist, and one known-good request per route must be a 200 with data. They found one defect on the first run: `?to=0` was accepted as a date, because Pydantic reads a bare number as a Unix time. Dates are now `YYYY-MM-DD` only.
- **`tests/contract/openapi.json` is written by `make openapi`** from the code alone, without settings or services, and a test compares it byte for byte. An upgrade of FastAPI or Pydantic can change it too: that is a change to what W7b generates, so it should show.
- **The financials rules live in one function, `load_series`**, used by both endpoints, so a comparison can never disagree with the company page.
- **Backfill, measured (S5).** 1,593 filings in 124.5 s of wall time with 8 processes on a 10-core laptop (686 s of CPU, about 0.4 s a filing), 0 failures, 3,915 rows, 255,985,061 characters. `pg_total_relation_size('filing_sections')` is 119,644,160 bytes (114 MB): Postgres compresses the text to under half. Largest section: 962,324 characters (Southern Company, 10-K FY2018, Item 7). A second run with `--all` left an identical MD5 over every column of every row, ids included, and all 3,915 texts equal `visible_text(document)[char_start:char_end]`.
- **Coverage cross-check: exact.** On the 1,541 files that were on disk in October, 388 of 392 10-Ks and 1,126 of 1,149 10-Qs, as STATUS says. The first query, by filing date up to 2026-10-08, gave 389 of 393: Costco's 10-K was filed on 2026-10-07 and was not downloaded until today, so the cut has to be the file's date. On everything: 394 of 398 and 1,171 of 1,195. The misses are the known ones (RTX and VZ FY2018 and FY2019 by reference; every JPM 10-Q).
- **Latency (S10).** 200 sequential calls per route over httpx to the running container, rotating over 50 companies and 120 10-Ks, after 5 warm-up calls; milliseconds. "Before" is the same code with the old `get_session` (an engine per request), built as a second image and run on the same port and data, so the table shows that one change.

| Route | p50 before | p95 before | p50 after | p95 after |
|---|---|---|---|---|
| `GET /health` | 1.0 | 1.7 | 0.9 | 1.1 |
| `GET /ready` | 1.7 | 3.9 | 1.4 | 1.9 |
| `GET /v1/companies` | 16.6 | 18.5 | 2.1 | 3.0 |
| `GET /v1/companies?query=` | 18.1 | 30.7 | 1.9 | 2.2 |
| `GET /v1/companies/{t}` | 19.7 | 37.6 | 2.6 | 3.3 |
| `GET /v1/companies/{t}/filings` | 18.1 | 21.4 | 2.5 | 3.1 |
| `GET /v1/filings` | 18.5 | 21.7 | 3.0 | 3.9 |
| `GET /v1/filings (page 7 of 200)` | 19.9 | 28.2 | 4.0 | 5.5 |
| `GET /v1/filings/{a}` | 17.2 | 19.8 | 2.1 | 3.6 |
| `GET .../sections/7 (first 20k)` | 17.6 | 20.5 | 3.2 | 5.4 |
| `GET .../sections/7 (20k at 900k of 962k)` | 20.1 | 22.5 | 4.9 | 5.6 |
| `GET .../sections/7 (100k at 800k of 962k)` | 21.2 | 27.5 | 5.7 | 7.3 |
| `GET .../financials (18 metrics, 5 years)` | 24.5 | 33.6 | 4.4 | 6.3 |
| `GET .../financials (quarterly, 20 years)` | 28.5 | 51.3 | 8.7 | 30.8 |
| `GET /v1/financials/compare (5 tickers)` | 22.8 | 27.2 | 3.0 | 3.6 |

- **No index was added.** The rule was an `EXPLAIN ANALYZE` for anything over 50 ms at p95; the slowest route is at 30.8 ms (20 years of 18 metrics by quarter, 246 KB of JSON). Migration `0006` stays as it was. These are one client's numbers on a laptop, not a load test: that is W8b-1.
- **Rejected: storing section text uncompressed** (`SET STORAGE EXTERNAL`) to make `substr` faster near the end of a long section. A window at character 900,000 has a median of 4.9 ms; the gain would not pay for more than twice the disk.
- **Coverage now traces greenlets and threads** (`pyproject.toml`). SQLAlchemy's asyncio layer runs queries in greenlets, and after a switch coverage.py lost the trace, so lines that tests certainly run were reported as missed. Same tests, correct count.
- **What broke on the way.** The contract tests' app fixture was first session-scoped, so its environment (`LOG_LEVEL=ERROR`) stayed for every test after it and 18 of them failed; it is module-scoped now. An earlier lint failure was hidden by a pipe to `tail`; checks run with `pipefail` since.
- **README.** Savya has an uncommitted rewrite of `README.md` in the working tree. The README commit on this branch changes the committed text only; the same facts were added to the draft, which stays uncommitted.

## W7b: frontend setup (2026-12-20)

- Approved (Savya): the plan in `docs/specs/web-setup.md`. Five development packages beyond ADR-014: `@tailwindcss/postcss`, `eslint-config-next`, `@types/node`, `@types/react`, `@types/react-dom`. Three files outside the TRD layout: `ops/caddy/Caddyfile`, `web/Dockerfile`, `tests/seed_compose.py`.
- Approved (Savya): the first staging deploy moves from W7b to W8b-1, and the check that Caddy does not buffer SSE to W8b-2, because no SSE endpoint exists before Ask.
- **Caddy is trusted by one fixed address, not by subnet.** The subnet would include `web` and the gateway, from which every request through the published API port arrives. Rejected: a shared secret header (one more secret to keep) and Uvicorn's `--forwarded-allow-ips` (configuration outside Settings, and it rewrites the socket address for the whole app).
- **The last entry of `X-Forwarded-For` is used, not the first.** Caddy replaces the header, so there is only one; if a proxy ever appends instead, the entries before the last are whatever the client wrote. What is not an IP address falls back to the socket address.
- **An `edge` network for `api`, `web` and `caddy`.** It gives Caddy a fixed address outside the range Docker hands out, and it keeps `web` and Caddy away from Postgres and Redis.
- **shadcn/ui is copied in by hand, not with its CLI.** In a trial the CLI added `cn`, `shadcn` and `tw-animate-css`, which are not approved, and a font fetched from Google at build time. The table component and the theme tokens are its output; `cn` is our own function on `clsx` and `tailwind-merge`. Components that animate will need `tw-animate-css` or their own CSS.
- **TypeScript 5.9.3 and ESLint 9.39.5, not the latest.** `openapi-typescript` 7 accepts only TypeScript 5; the plugins inside `eslint-config-next` do not accept ESLint 10. Cost: npm warns that ESLint 9 is no longer supported.
- **The page renders on request and caches the fetch** for 300 seconds, the API's own `max-age`. Rejected: ISR, because `next build` would need a running API. Measured: 1 API call for 30 page views from a fresh container.
- **The healthcheck of `web` accepts any answer, even a 404.** Asking for the page would mark `web` as broken whenever the API is down.
- **The smoke test's data is the read API's test seed** (`tests/seed_compose.py`), so CI never calls the SEC. It refuses a database that already has companies.
- **The image build is the CI build**, so the `web` job has no separate `npm run build`.
- **What broke on the way.** When the `edge` network first got its subnet, Compose rebuilt it under a running `web` container and reattached it without its name, so Caddy answered 502; `make down` and up fixed it. The CI rehearsal's clean-up ran with the rehearsal's project name still exported and started this folder as a second, empty project; only that project's volumes were removed, and the row counts of the real database were checked afterwards.

## W8a: the data site's pages (2026-12-20)

- Approved (Savya): the plan in `docs/specs/web-pages.md`, with migration `0007` and one re-run of the section parsing, the 1,200-a-minute bucket for `web`, forwarding `/v1` in development only, and no chart and no derived figures in W8a. No new package.
- **The server fetches from a fixed set of URLs; what comes from a visitor's input is fetched by the browser.** That bounds what `web` can ask for (about 5,700 URLs), so its bucket can have a size with a reason. Rejected: only a larger bucket (one visitor with arbitrary comparisons or windows could empty it for everyone) and only browser fetching (the filing text would not be in the page for a crawler, which is why ADR-014 chose Next.js).
- **`web` is recognised by its socket address**, fixed in Compose like Caddy's. Rejected: a header from `web` (Savya ruled it out) and the result of `client_ip`, which for a request through Caddy is an address the visitor has a say in.
- **Development forwards `/v1` inside `next dev`.** Rejected: `ALLOWED_ORIGINS` (CORS code that production never runs, and a second base URL in the browser) and working only through Caddy on 8080 (an image build for every change). The TRD and ADR-014 said `ALLOWED_ORIGINS` stays for local development; corrected.
- **`sic`, `industry` and `exchange` come with the company sync**, from the submissions file it already reads, so the SEC gets no extra request.
- **Paragraph positions are stored beside the text.** None of the 3,915 sections has a line break, because `visible_text` collapses white space. Rejected: putting line breaks into the text (every parser offset and label would move, and the parser is frozen) and guessing paragraphs from sentences in the browser.
- **Company search filters the list on the page.** All 50 companies are there already. It has to become a request when the universe outgrows one page of the API (200).
- **A table row is one line of text.** The plan joined only short cells (15 characters) to each other, which ran whole tables together. The rule now joins a value to the label before it, and the next label starts a new line: "Revenue $ 130,497 $ 60,922 Up 114%". Checked by eye on the latest 10-K of NVDA, JPM, SO and DE.
- **Paragraph starts, measured.** `make parse-sections ARGS="--all"` took 308 s of wall time, against 124.5 s in W5a (not the same conditions, and the cause was not looked into). 3,915 of 3,915 sections have them, at most 8,670 in one section. `filing_sections` grew from 114 MB to 140 MB. An MD5 over all other columns is unchanged.
- **A ticker in a URL is looked up in the cached company list**, and an accession number must have the right form, before the API is asked. So an invented ticker costs no request; an invented accession number of the right form costs one.
- **Links are not prefetched.** Next would otherwise render, and ask the API for, the pages behind every link in view, 50 companies on the landing page alone.
- **The `web` bucket, tested empty.** A loop inside the container kept it empty for 335 s. `/companies/NVDA` answered 200 with its data before and after its 300 s were over, while the API log shows a 429 for each refresh. Pages that were not cached gave a 500 with the plain error page, and 200 three seconds after the loop ended.
- **`next dev` writes an `AGENTS.md` into `web/` at every start** (Next 16.5). Turned off with `agentRules: false` and `experimental.agentUpgrade: false`: the file is outside the TRD layout and nobody asked for it.
- **TypeScript's `lib` is ES2023**, for the type of numeric strings in `Intl.NumberFormat`. The compile target stays ES2022.
- **What broke on the way.** The viewer listed Items as 1, 7, 8, 1A, 7A, because a JavaScript object puts keys that look like numbers first; a unit test caught it, and the names are a `Map` now.

## Plan: match StocksBrew, in seven stages (2026-12-20)

- Why: Savya wants real users and named StocksBrew (stocksbrew.online, open source) as the picture of what MarketLens should become. Looked at on 2026-12-20: its live pages without an account, its README, architecture and job docs, and the start of its call engine. It starts from the stocks a person follows, says what changed, and puts a plain sentence before the numbers.
- Chose (Savya): **match its features**. The PRD (section 4) lists them one by one with a stage each, and that list is fixed. v0.2a (launch by 2027-01-25) and v0.2b (Ask, before 2027-03-03) are stages 1 and 2 and keep their scope. Then: stock page with prices (3), My stocks (4), Explore (5), calls and agents (6), every US stock and paid plans (7).
- This reverses three non-goals of the PRD: no buy and sell calls, no monetization, no full-market coverage. "No trading" stays; StocksBrew does not trade either.
- Rejected (Savya): a narrower product, "what changed in the companies you follow, with proof", which Claude recommended and drafted the same day. Reasons given for it: 10 to 12 hours a week against a live product with about 860 commits, and a call engine whose own code says its backtest "found no edge". Its Today page, feed and earlier risk changes are kept, inside stages 3 and 4.
- **Calls come late and with conditions:** a published rule and no LLM, a permanent public record, 8 private weeks first, and a legal check on publishing recommendations before the first public call. ADR-007 (evidence, not verdicts) holds until an ADR in stage 6 replaces it.
- **W19 (full eval, ablations, write-up) moves into stage 3**, from the end of the plan. Otherwise the interview evidence would wait for stages that come after the drive.
- **The classifier and anomaly flags become a side track**, with the 7th-semester mini project. No stage waits for them.
- **No code is taken from it.** It is AGPL-3.0; only ideas are used. Its Yahoo and scraped sources are not copied either.
- **Today works without an account** for every covered company. Rejected: a feed only for signed-in users, because a visitor or an interviewer would see nothing.
- **About 500 companies come before all of them.** Measured today with 50: 458 MB of database without chunks, 6.1 GB of raw files. Ten times that still fits one VM if the raw files stay on the laptop; the whole market is measured again first (W28).
- **The feed is computed when read**, from `filings`, `risk_factor_changes` and `metrics_resolved`. Rejected: an events table, until a measurement asks for one. Sentences come from fixed rules, not from an LLM.
- **`/v1/me/changes` is its own route.** Rejected: a list of tickers on the public route, which would put a watchlist into URLs, logs and shared caches.
- Changed from the 2026-10-12 order: risk changes move before the MCP server, so `get_risk_changes` has data when the server ships; API keys move from W16 to W17, the only thing that uses them; counts by risk category wait for the classifier (W12).
- Cost: stage 3 is about 9 weeks, an estimate. Stages 4 to 7 are not estimated and are the larger part; the full match will not be done by July 2027.
- Open, each blocking a stage: a price source with display rights (3), a news source (5), the legal check (6), commercial terms for every source (7), and a monthly budget.
- Known weakness: large companies file a 10-Q or 10-K four times a year, so the feed is quiet between seasons. 8-Ks count as changes, and with nothing recent the page shows each company's last change.
- Files changed: PRD (all sections), TRD (mainly sections 7, 8 and 12), STATUS.md.

## W8b-1: the launch plan (2026-12-21)

**The server parts are replaced by the next entry, "W8b-1: no server" (2026-12-22).**

- Approved (Savya): the plan in `docs/specs/launch.md`, as written. New files `ops/deploy.sh`, `ops/backup.sh` and `ops/systemd/`, and `locust` as a development package. Accounts, the VM, the domain and every secret are created by Savya.
- **An Azure B2s (2 vCPU, 4 GiB) for W8b-1, not the TRD's 8 GB.** Measured on the laptop, the whole stack uses about 1.6 GiB idle; no model is loaded before W8b-2, where the VM is resized to B2ms. Rejected: B2ms now, at about twice the cost for memory nothing uses yet.
- **The student credit does not reach July.** At about $40 a month (estimated from list prices, not checked) the $100 credit lasts to about mid-March. Where the site runs after that is decided by mid-February; this is the PRD's open question on monthly spending.
- **Releases are tags; images are built by CI on a tag and pulled from GHCR; `ops/deploy.sh` is run by hand over SSH.** Rejected for now: the TRD's `deploy` job in GitHub Actions, which needs a private SSH key in GitHub and SSH open to its runners. It can call the same script later.
- **Migrations may only add**, so the previous release runs on the new schema and a rollback is a restart with the old images. Anything else is split over two releases.
- **Backups: the VM can write to Blob storage but not delete.** Retention is a lifecycle rule on the storage account, so a broken or compromised VM cannot remove old copies.
- **IPv4 only at launch.** Without IPv6 on the Docker network every IPv6 visitor would arrive with the gateway's address and share one bucket. Before IPv6: IPv6 buckets per /64.
- **A 404 answered to `web` is not counted in its bucket**, so made-up accession numbers cannot empty it. Rejected: a rate limit in Caddy (a third-party module and a custom image), the visitor's address forwarded by `web` (it may split Next's fetch cache per visitor, and it is a second header to trust), and caching 404s (an attacker never repeats a number).
- **Alerts: a Discord webhook from inside, UptimeRobot from outside**, because the VM cannot report its own outage.
- **The predecessor/successor CIK mapping moves to W20.** No company needs it today, it would be the first hand-typed CIK, and the 120-day check built now finds the case it is for.

## W8b-1: no server (2026-12-22)

- Decided (Savya): **no paid cloud and no server.** The full app runs on the user's own computer in Docker, with a ready-made database. A free showcase site on GitHub Pages has a video and three demos that a daily GitHub Actions job refreshes. Spec: `docs/specs/launch.md`, rewritten.
- Why: cost. The VM was estimated at about $40 a month, and the student credit would have ended around March, before the placement drive in July 2027.
- **What went wrong:** Savya decided this on 2026-12-20, in chat. It was not written into the documents, so the plan of 2026-12-21 was written from documents that still said Azure, approved, and mostly built. Nothing was pushed, bought or created online. Lesson: a decision that contradicts a document goes into that document the same day.
- Rejected: Oracle's free server with a free database elsewhere (Savya, 2026-12-20); a small paid VM; only a recorded video, because nobody could try anything.
- **What it costs us:** the backend is not live on the internet, so the claim is "anyone can install and run it". Performance numbers come from the laptop and are always labelled so. Company pages are no longer crawlable; only the showcase is.
- **The demos are a company page, a comparison and a filing**, not searches, because Ask does not exist before W8. Real answered questions replace them in W8b-2.
- **The gate changed** from a live URL and one p95 to: the public showcase, a clean install, and one p95 on the laptop. The date, 2027-01-25, did not.
- Kept from the old plan: migrations in the image, images built by CI, security headers, the restore check, the `web` rate limit, the alerts. Not used: the deploy script, the systemd timer, the upload to Azure, Caddy's HTTPS setup.
- **The limit of `web` stays at 1,200 a minute.** The question was open for the load test; on one person's computer nobody shares that bucket.
- Found while rewriting: the Postgres image is 930 MB to download and 4.2 GB unpacked, and TimescaleDB is not used before stage 3; the daily facts task looks back 7 days only; Compose starts nothing without `SEC_USER_AGENT`; the CI job builds no image for Apple Silicon. All in the spec.
- Open: the licence, the systems the install command supports, whether the SEC answers GitHub's machines, and how stages 4, 6 and 7 work without a server.
- Files changed: PRD (goals, scope, release plan, risks, open questions), TRD (sections 1, 2, 7, 10, 11 and 12), ADR-014 (dated update), `launch.md`, `web-pages.md`, STATUS.md.

## W8b-1, step 2: a release for the user's own computer (2026-12-22)

- Approved (Savya): the plan, including deleting `ops/deploy.sh` and `ops/systemd/`.
- **Compose no longer requires `SEC_USER_AGENT`; the worker still does.** This reverses a choice of week 2, when Compose refused the whole project without it. Pages need no address, and only the worker talks to the SEC. Cost: a developer who forgets it sees `make up` fail at `worker-io`, not at once.
- **The workers of a release are behind a profile, `updates`.** Rejected: starting them always and letting one fail without an address, because `up --wait` then reports a failed start for an app that works. It also saves their memory.
- **Documents of a release are in a named volume, not in `./data/raw`.** On Linux a host folder belongs to the host's user and the image's user, uid 10001, cannot write to it. Tested: a new volume belongs to root too, unless the image has the folder, so the Dockerfile makes it.
- **`restart: on-failure:5`, not `unless-stopped`.** On a laptop the app should not start with Docker and run all day.
- **A project name of its own, `marketlens-app`.** With the name of the development stack an installed release on Savya's laptop would have used the development database.
- **Each platform is built on a machine of its own and started once before it is pushed.** Rejected: emulating arm64 on amd64, which is slow, and proves less. The tag for both is made last, so it never exists for one platform only.
- Caddy's HTTPS settings stay in the Caddyfile: they are off unless `SITE_ADDRESS` is set.

## W8b-1, step 3: the database file of a release (2026-12-22)

- Approved (Savya): the plan, the new script `scripts/release_database.py`, and deleting `ops/backup.sh`.
- **The finished file is checked, not the database.** Everything it is refused for (private strings, empty tables, an old revision, unparsed filings) and the recorded counts are read from the dump as SQL text, in one pass over 408 MB. So the check covers what people download, also what no table shows, such as comments. Rejected: queries on the database beside the dump, which need a shared snapshot to be about the same data; `ops/backup.sh` did that.
- **A refusal leaves no file, and removes the one of an earlier run**, so an old file cannot be uploaded by mistake.
- **It names what it found, never the value**, because its output may be pasted somewhere.
- **Without `SEC_USER_AGENT` it refuses**: it could not look for the address.
- **zstd 15.** 52.8 MB instead of 82.8, for about 40 seconds on the laptop at each release. It restores in 5 seconds.
- **One JSON beside the dump, and the checksum in its own file**, in the format `shasum -c` reads, so the install command needs neither Python nor `jq`.
- Lost with `ops/backup.sh`: a backup that includes the job history. Everything else in the database can be built again from the SEC.

## W8b-1, step 4: the install command (2026-12-22)

- Approved (Savya): the plan, the new file `ops/install.sh` and the new CI job `install`.
- **One Bash script, for Bash 3.2, with nothing but Docker and curl.** macOS has no newer Bash, and no `jq`. Everything is in functions that the last line starts, so half a download does nothing.
- **All files come from the release**, not from `main`: what is installed is what was tested, and one setting points a test at other files.
- **The database is restored under another name and renamed when it is complete.** A restore stopped halfway leaves tables without rows, which looks like an installed database. A restore in one transaction was not tried: the rename also covers a computer that is switched off.
- **A question to the database that fails ends the script.** Bash ignores `set -e` inside `$(...)`, so the first draft would have taken "no answer" for "has data" and made an empty app. Found by reading it again; a test holds it.
- **Passwords come from a fixed amount of random bytes.** Reading `/dev/urandom` until there are enough hung for ever where the signal for a closed pipe is ignored, which is what Python passes to its children. Found by a test.
- **A release has its own network range, 172.30.51.0/24.** Corrects step 2: Docker keeps the range of a stopped stack reserved, so an installed release could not even start on a laptop with the development stack stopped.
- **TimescaleDB's usage reports are off in a release.** Its image has them on. The development stack is unchanged.
- **Compose does not notice a changed Caddyfile** in a mounted path, so an update removes the Caddy container first if the file differs.
- No script to start and stop the app: `COMPOSE_FILE` is in its `.env`, so plain `docker compose` commands work in the folder.
- **`!reset` and `!override` are written in every service, not in a shared block** (2026-12-23). Found by the first CI run of the PR, on Compose 2.38.2: it ignores them in a block that `<<` merges in, so the Python services kept `build`. Read with eight versions from 2.20.3 to 5.0.1: all ignored them, and all read the corrected file right. The laptop's 5.6.1 reads both right, so nothing showed there. The job `install` could not see it, because it builds the images first.
- **The upload of an image is tried up to five times, and one failed image does not stop the others** (2026-12-23, approved). Both runs of the first tag, `v0.2.0-rc.1`, failed at `docker push` with "unknown blob", once for arm64 and once for amd64. Docker (read in the source of 28.0.4) asks the registry for each layer right after uploading it, gets "not found" from GHCR, and tries every error again but this one and a few that cannot get better. The first guess, that two uploads to one package collide, was wrong: the second failure came before the other upload had begun. The step was run with a stand-in for Docker; whether it is enough on GHCR shows at the next tag.
- **A new tag instead of moving the old one:** a run uses the workflow of its tag, and a tag that moves means two things.

## W8b-1: the trial release v0.2.0-rc.2 (2026-12-23)

- **The retry was needed.** Three of the four image uploads failed with "unknown blob", seven times in all, and one needed four attempts. The limit is ten now, so that a worse day does not stop a release.
- **The installer gives a connection 10 seconds.** `release-assets.githubusercontent.com` has four addresses, and from the laptop's network one of them (three tries of three) does not answer. curl then waited 30 seconds before it tried the next, for each file and with nothing on the screen. With the limit it moves on after 5. Six downloads of one small file: 30 s each before, 5 s each after. A limit of 4 seconds was faster still, but may be too short for a slow connection.
- The installer now says that it downloads. The very first download, of the script itself, is the user's own `curl` and has no such limit.
- No third trial: the changed installer was run on the files of `v0.2.0-rc.2`, and goes out with `v0.2.0`.

## W8b-1, step 5: updates when the app opens (2026-12-23)

- Approved (Savya): the plan, the new files `workers/app_update.py`, `api/routers/status.py` and `web/components/data-status.tsx`, and that a starting worker clears unfinished jobs.
- **Due after 20 hours, not 24.** Changed while building: with 24, a person who opens the app at the same time every morning gets an update every second day.
- **Only running steps hold an update back, not the jobs for one company's figures.** Those can be left over from a closed app, and the update would wait an hour for them.
- **A fourth new file, `ingestion/updates.py`, which the plan did not name.** The API and the workers both read the state of the updates and may not import each other. In `db/` it broke the import contract, because it needs the task names of `core/`.
- **No row for an update as a whole.** It is read from the rows of its steps, so there is no new table and no migration. The price is a rule in code, and a check that starts nothing leaves only a log line.
- **Discover gives up after three companies in a row without an answer.** Before, a computer without internet recorded a successful update. One company that fails alone is still only listed.
- **Clearing at the start is not crash recovery.** It is right because a release has one worker per queue and everything stops together. A task that dies while its worker lives is still not handled.
- **The page asks for the state from the browser and `/v1/status` is never cached.** The pages are cached for five minutes, so "updating now" would be wrong most of the time.
- **The development copy never updates by itself**, so `make up` sends nothing to the SEC. `make run-task TASK=update_if_due` does the same by hand.

## W8b-1, step 6: does the SEC answer GitHub's machines (2026-12-23)

- Approved (Savya): the plan, the new files `scripts/sec_check.py` and `.github/workflows/showcase.yml`, and the contact address as a GitHub secret.
- **The result: 10 of 10 machines were answered** (two runs by hand, 2026-12-23, 06:24 and 06:27 UTC; nine on Azure, one on AWS, seven regions). By the rule, GitHub refreshes the demos and a refused day gets one more machine. Both runs were at the same time of day, which the rule did not want; the daily refresh runs at about that time, so step 7 is planned without waiting for a run during the US working day.
- **The test decides who starts the daily refresh, not how it is built.** The refresh will be one command that runs on GitHub or on the laptop, so a refusal costs no work.
- **Ten machines, and the rule fixed before the result.** The jobs of five past runs were in two clouds and nine regions, so one answer says little. The rule is in `launch.md` 7.1.
- **The secret is the address alone, and settings errors no longer show values.** GitHub hides only exact copies of a secret, and pydantic shortened a mistyped value in the middle, so parts of it stayed readable. The same error could print the database password. Found by trying it before writing the workflow.
- **A refusal is logged with the title of the SEC's page.** Its two kinds of 403 looked the same in our logs, and only one of them is our mistake. Only the title: the page can name the computer's address.
- **Tests hold the workflow's rules:** no pull request trigger, the secret in one step only, read-only rights, one machine at a time.
- **Ruled out:** a proxy or a browser's User-Agent to get around a refusal, and the laptop as a GitHub runner (GitHub advises against it for public repositories).

## W8b-1, step 7: the showcase site (2026-12-23)

- Approved (Savya): the plan, the folder `web/showcase/`, the script `scripts/showcase.py`, GitHub's actions `upload-pages-artifact` and `deploy-pages`, and the companies AAPL, AMZN, GOOGL, MSFT and NVDA.
- **The pages are made by a second Next app with the components of the first**, so a demo cannot look better than the app. The heads of two pages became components for it. Its build runs in CI on the test data, so a change that breaks it is seen in the PR.
- **The list of companies stands in the script only.** It limits the throwaway database to them, and the pages show what the API has.
- **Sections have their kind in the address, not their Item.** An address that ends in `II.1A` looks like a file to a plain web server.
- **The addresses of the database and of Redis never come from `.env`.** The script changes data, and `.env` names the real database.
- **The pages are checked as files before they are handed over**, and the old ones are replaced only then. A failed Next build leaves its old output in place, and a second build reuses old answers of the API, both without a word; so the build starts from nothing.
- **The second start asks the site itself** whether the first one worked, not GitHub. That needs no further rights, and it also helps when the publishing failed.
- **One job for data and pages, not two.** The step with the npm packages is not given the contact address, but it runs on the same machine. Two jobs would be stricter and would have to hand the database over as a file; for an address that opens nothing, that is not worth it. To be opened again if the workflow ever gets a secret that does.
- **The numbers on the start page are written by hand, with their date.** The five companies of the showcase cannot measure the fifty of the app. They need a look at every release.

## W8b-1, step 8: the load test (2026-12-23)

- Approved (Savya): the plan, the new file `load/locustfile.py`, Locust in a dependency group of its own, and the setting `API_PROCESSES` with 1 as its default.
- **The result: at 50 requests a second the p95 is 22 ms for the pages and 16 ms for the API; the target is 200 ms.** On a MacBook Air M4 with Locust on the same machine and no network in between; say so wherever it is quoted. Conditions and first visits: `launch.md` 10.1.

| Round (the middle one of three) | p95 before, one process | p95 after, two processes |
|---|---|---|
| Pages, 50 a second | 22 ms (22, 44, 19) | 32 ms (36, 32, 21) |
| API, 50 a second | 16 ms (16, 21, 16) | 15 ms (18, 15, 14) |
| API, 200 a second | 200 ms (200, 210, 120) | 8 ms (34, 6, 8) |
| API, 200 a second, shorter rounds a few minutes later | 9 ms (32, 9, 9) | 7 ms (7, 7, 9) |

- **Do not quote "from 200 to 8 ms".** The last row is the same setup and does not repeat it. Two processes were better or equal in all six pairs of rounds; how much better is not stable.
- **The default stays at one process.** At the target's rate a second one brings nothing, and an installed app has one user, who would pay 110 MB of memory for it.
- **The rounds with one and with two processes ran in turns,** so that a warm laptop or something else running on it could not favour one of them.
- **Visitors wait a random time.** With Locust's `constant_throughput` 50 visitors click in the same instant, and the same app shows a p95 of about 290 ms. Caddy's log showed it: 99% of the requests arrived in bunches, against none with random waits.
- **Tried as the reason for the waiting at 200 a second, and rejected:** too few kept database connections. 15 instead of 5 changed nothing that could be told from chance. The real reason was not found; the target does not need it.
- **Two processes share one rate limit:** 400 quick requests with a limit of 120 got exactly 120 answers, and both processes had worked.
- **A stopped app keeps the answers of Next.js on disk** (252 of them), so "first visit" had to be measured with new containers too.
- **The lock file was made with uv 0.11.29,** CI's version. The laptop's newer one writes another revision number into it.

## W8b-1, step 9: the video and the first release (2026-12-23)

- Approved (Savya): the plan (`launch.md` 11.1), MIT as the licence in the name "Savya Raj", a silent video made by a script, and the new workflow `release-check.yml`.
- **The licence is for the code.** The text and the figures of the filings are the companies' and the SEC's. None of the 119 packages in the two images stands in its way.
- **The video is filmed by a script,** not recorded by hand. It shows the real app and real answers: the API scene runs the command it shows, and only the port differs. A still moment is one picture, so a minute in full HD is 3.4 MB.
- **It is a file on the site,** not on YouTube: the showcase loads nothing from other sites. The browser loads it only when somebody presses play. Git keeps every version of it, so it should be replaced rarely.
- **The start page shows the short install command only for a real release.** A trial is never GitHub's "latest", so its command has to name it. The rule is in the code, so the second PR changes one line.
- **A release is a pre-release first, and the latest one only after its test.** `release-check.yml` starts when a release is published, and does what a visitor does: it installs with the public command before anything of the repository is on the machine. It runs the browser tests of that release, not those of the newest commit.
- **`shell: bash` in that workflow is needed.** Without it GitHub does not use `pipefail`, and a failed download in `curl ... | bash` would count as a success.
- **Not chosen:** a voice or music, a video that is made again by itself, and the video as a file of the release (the page would then depend on another site).

## The redesign (2026-12-23)

- Approved (Savya): the whole prompt, as the plan: a new look for the app and the showcase, the page `/filings`, charts drawn by hand, new files and folders inside `web/`. On the branch `web-redesign`, merged only after step 9. No new package, and nothing under `src/` changes.
- **The branch starts from `main`.** Its PR #20 has the content of `week-8b1-release` (compared: no difference), although git does not list that branch as merged.
- **Each colour is written once, with `light-dark()`.** Rejected: a block for `.dark` and the same block again for the system's setting, which would drift apart. The build turns it into variables, so browsers without `light-dark()` get it too (read in the compiled file).
- **Two states for the theme, not three.** Switching back to the system's own theme forgets the choice, which means following the system again.
- **A control's edge is `#7F859C` (light) and `#646B86` (dark):** 3.7:1 on the page and 3.4:1 on a band. The hairline colour of the prompt has 1.3:1 and stays decoration.
- **Tailwind's own colours, sizes, radii and shadows are switched off,** so a class outside the design does nothing instead of slowly bending it.
- **Source Serif 4 without its axis for optical size:** 51 KB instead of 122 KB, and it is used at 16 to 26 px only.
- **The mark is one drawing in one colour pair.** Of four drafts, the two with a label and a number in each row looked like a face at 64 px, and the outline like a list icon.
- **The receipt is one element, filled by events on the document.** Values carry a short JSON in `data-receipt` (about 200 bytes; what is usual is left out). Rejected: the native `popover` with one element per value, which a table of 150 values pays for 150 times, and which cannot stay open while the pointer goes into it.
- **It follows `pointermove`, not `pointerover`.** `pointerover` also fires when a table scrolls under a resting mouse, and then receipts would pop up by themselves.
- **The panel is above the value.** Below it would cover the rows that are read next.
- **The words of a derived value count quarters, not months:** a quarter of Costco has 12 or 16 weeks. They also say that the filing has the longer period and not this figure, because that is what a reader finds there.
- **Numbers are not blue.** They are in the colour of text, with a thin underline in the film colour; the accent is left for the one that is marked.
- **"Read it here" depends on what the page has loaded.** The company page knows its filings; the comparison does not load any, so its receipts lead to sec.gov only.
- **Charts place everything along the width in percent.** Rejected: a `viewBox`, which stretches the text with the chart, and measuring in the browser, which shows nothing without a script.
- **The reports of a company are a small table, year by quarter.** All 50 companies have one report per fiscal period (checked: none twice, none without a period), so nine years fit in nine rows. The list before had 32.
- **Amounts in words keep one decimal place:** "$19.0 billion", not "$19 billion" beside "$61.2 billion".
- **The name of a unit is said once,** in the corner of a table ("In millions of dollars"). Only rows in another unit carry their own. This halved the height of the table.
- **No `loading.tsx` around the first content.** It would send 200 before `notFound()`, and hide the content without JavaScript. Skeletons are only where the browser loads something.
- **The metric of the financials page is chosen by links,** not by a click on the row. It works without JavaScript, has an address, and leaves the values their own links.
- **"A scale for each" is offered only when it helps:** when the smallest company is under a tenth of the largest. It is a way to look and not a choice of data, so it is not in the address.
- **The points of the comparison are named by the company's name,** not the ticker. Otherwise a screen reader's list of links has six times "NVDA", and so has a test that looks for the one link to the company.
- **A 429 shows a countdown, but its button works at once.** A blocked button would be right for us and wrong for a visitor whose limit was lifted earlier.
- **Lists have their day, sector or year at the left,** spanning the rows. The first try, a grey band per day, was more band than list: most days have one or two filings.
- **The palette is a native `<dialog>`** (the browser keeps the focus inside and closes it on Escape) with a combobox and a grid. Rejected: a list of 150 entries, three for each company.
- **The reader recognises headings by their look only** and says so to nobody: a short line without a digit or a full stop, with a sentence after it. It is set semibold and not announced as a heading, because it is a guess.
- **Search in a filing marks with the CSS Custom Highlight API.** Rejected: wrapping each match in `<mark>`, which changes the text that React manages and is slow for 1,000 matches. A browser without it still jumps from match to match.
- **"Around January 31".** The SEC has one day for the end of the fiscal year, but NVIDIA's year ends on the last Sunday of January. Next to "ended Jan 25, 2026" the plain date looked like a mistake of ours, so it says "around" when the years we have ended on other days.
- **The five weakest points of the app's pages, found in the pictures and fixed:** the date above; the search of the reader was wider than its text; the details of a filing began lower than the sections; "(no text here)" broke in the middle; and the chips of the comparison took three rows on a phone.
- **The film is anchored to the lens,** so the line in the lens and the place under it always agree. On a phone only the film moves; the lens would cover the search.
- **The lens and the two views of the window are radio buttons with `:has(:checked)`.** They work without JavaScript.
- **The lens shows a line only when its figure equals the stored value.** A report that is worded otherwise loses the place, and the page still builds.
- **"Follow one number" ends in an open receipt.** Otherwise nobody sees one without pointing at a number.
- **Known mistakes of Deere say "since fiscal 2022".** Found on the way: the 10-K for fiscal 2026 (`0001104659-26-138268`) ends at the same sentence, so the gap in `STATUS.md` has one more year (FY2022 to FY2026).
- **The video is the new design,** filmed on a throwaway copy that was built from this branch: 63 s, 3.0 MB. Its first picture is an AVIF of 57 KB instead of the JPEG of 111 KB. It exists in the light theme only: a second file of 3 MB would need another exception in the check before a commit, and would double what every clone carries.
- **The five weakest points of the showcase, found in the pictures and fixed:** half of a wide screen was empty under the five steps, and the first lacked the accession number; the mistakes were the quietest part; the window was 1,700 px tall on a phone; nothing showed the full app; the misses in the fields of 100 were too small.
- **A mistake that only the production build showed:** a company and a metric chosen quickly after each other lost the company, because the second change started from an old address. Fixed.
- **The controls of Financials are in the row of the tabs on a large screen.** They stood above the chart and pushed the table, which is the point of the page, to the lower edge of a laptop's screen. At 1440 × 790 six of its rows are now visible without scrolling. Rejected: the chart below the table, because then a row that is chosen changes something out of sight.
- **A shade behind small text on the light film, and nowhere else.** Measured on the pixels, that text had a contrast of only 3.0 where a bright line of the film ran behind it. Rejected: a shade behind the whole column, which hid the film on a phone, and a shadow around the text, whose edge can be seen.
- **In a low window the bars scroll away.** At 400% zoom three bars left 35% of the reader for its text; now it is 57%, and more on all other pages. The bar at the bottom stays, so every place can still be reached.
- **A value with the keyboard's focus is scrolled into view by us.** Browsers are content with a part of it, and put a value that was out of sight behind the fixed first column. Gone through with the keyboard, both ways, on eight combinations of page and size (about 1,300 stops): every one is fully visible.
- **The Tab key skips what cannot be seen,** such as the passages of the lens that are not chosen. Before that, the focus was lost after the first receipt of the start page, and most of the page could not be reached with the keyboard.
- **The theme is also set by the switch.** Next.js builds the page for an unknown company in the browser, where the script in `<head>` never runs, so a visitor with the dark theme got a white page. The production build did it too.
- **The comparison says that it needs JavaScript.** It showed grey boxes for ever. Its server may not ask for what a visitor chose (`web-pages.md` 2), so it leads to the pages of the companies.
- **Points of the comparison that lie close together stay smaller than 24 px.** Their place is the information, which WCAG 2.5.8 allows, and the table below has the same links.
- **A small loss takes only the room it needs.** The first rule let every axis end at a round number, so Amazon's loss of $2.7 billion in fiscal 2022 pulled the comparison of the start page down to -$50 billion, and a quarter of it was empty.
- **Measured on the final build, 2026-12-23**

| What | Result | Target |
|---|---|---|
| LCP of the start page (412 px, 1.6 Mbit/s, 150 ms, processor four times slower) | 0.80 s in both themes | under 2.5 s |
| CLS | 0.009 light, 0.008 dark | under 0.05 |
| JavaScript, compressed | 162 KB, of which at most 31 KB is ours (with Next's link and the helper for class names) | 60 KB of our own |
| The finished showcase in a browser, all pages | 44 pages, 133 jumps inside pages, 42 links to other sites: no dead link, no console error, no request to another site | the same |
| Contrast on the film, six widths from 320 to 1920 px, both themes, three places of the lens; the worst hundredth of the pixels around the letters | small text 4.56, headline 4.50 | 4.5 and 3 |
| Values in tables that get the keyboard's focus | 1,304 stops, every value fully visible | all |
| Sideways scrolling at 320, 375, 768, 1024 and 1440 px, with and without JavaScript | none, 18 addresses | none |
| The start page in both themes and six pages of the app in WebKit, the engine of Safari (macOS 15.7), at 1440 and 390 px; used there: the receipt, the search, the find, the lens, the theme | the same as in Chromium, no script error | the same |
| End-to-end tests | 27 of 27 through Caddy on the production build; 25 of 27 on `next dev`, without the two that need Caddy | |

## The rebuild (2026-12-24)

- Approved (Savya): a second prompt, as the plan: the same product with the structure, the pace and the scroll-driven pipeline of <https://tessera.atharv.site/>. It replaces the redesign above wherever they differ. Kept from it: the receipt, the charts, the reader, the palette, the tests. No new package, and nothing under `src/` changes.
- **Learned from the running site, written in our own code.** Tessera's frontend is not public and its repository has no licence. Heights, timings and the way things follow the scroll were measured in a browser. Its code, pictures, drawings, mascot, name and sentences are not used. Cal Sans and Figtree are free under the OFL.

**The first screen**

- **The film is photographed by a camera in our own script.** A flat pattern of pages looked like wallpaper. The camera stands at an angle, is sharp in one band only and has a lamp behind the film. Bright pages lie only where no words stand.
- **The window's film is CSS over the last state.** A script that builds the scene step by step would show an empty window until it runs, and for ever without JavaScript.
- **The receipt in it is the real one,** also on a phone. A drawn receipt for the film gives way to it when the film ends.
- **Glass with 17% to 10% white, not 36% to 26%.** Our film is darker than a sky: with more white, "Compare" on it has less than 4.5:1.
- **The film is as high as the largest window** (`100lvh`), not `100svh`. On a phone the bar of the browser goes away while scrolling, and the ground showed below the film.
- **An own sign for the code instead of GitHub's logo,** because the logo has rules of its own.
- No strip of film in the footer: the prompt wants the film in the hero and the share image only.

**The sections**

- **Drawings are made of their number:** 72 sheets for 721,276 figures, 100 drawers, 152 doors. A filing cabinet of microfiche drawers instead of a plate with cubes, because it says what is counted.
- **Four straight strips from the lens, at an angle.** Right-angled arms would be Tessera's.
- **Numbers on the cards are set in Figtree.** The digits of Cal Sans that are equally wide have too much space between them.
- **The fourth mistake is JPMorgan's quarterly reports,** whose discussion is missing in all 24. It is the largest gap in the sections.
- **The lines that show a mistake are copied word for word into one dated file.** Three of the four companies are not on the site, so the build cannot ask for them.
- **The list of mistakes has no timer.** The bar of the open entry is an animation, and its end opens the next one. So the bar and the change can never disagree, and a pause stops both.
- **The papers on the desk are opaque,** not 80% white with a blur. Text through glass was hard to read. Below 1024 px they lie in a row to swipe.
- **Sections are up to 1920 px wide,** because the original fills a wide screen too. **The large name is "marketlens"** with less negative spacing than the original's (-0.04em), and its size follows from its own width, so ten letters fit.
- **Three columns of links, not four,** and no strip of figures twice: everything in the footer leads somewhere.
- "Two ways in" shows operating cash flow, because revenue is already in the first screen and in the sentence.

**The pipeline**

- **One set of elements for both forms.** The stylesheet decides whether it is a stage or a list, and the script reads the answer. Rejected: two versions, of which one is hidden, which doubles the page and can drift apart.
- **`--front` is written only on the few elements that draw.** On the whole section, the browser looked at all of its elements in every frame.
- **Everything is a multiple of one unit** that follows the height of the window. With fixed sizes the cards were cut off on a small laptop and lost on a large screen.
- **The prompt's list of steps was checked against the code and corrected:** an amended report is not listed, but its figures count; what is left out has its number and its reason. "We ask" and "See the rule" are our own words.
- **An example stands on a card only as long as the stored value belongs to it.** What it is compared with is not in the API, so it was read in the filings and is written down with the number of the filing.

**The app**

- **A bar with a drawer below 1024 px,** also on a tablet: a sidebar of 256 px would take a third of it.
- **The newest revenue of every company on the first page.** It was only a table of names. Ten comparisons with fixed addresses bring it, so the rule for the server holds (`web-pages.md` 2). No small charts there, because every chart needs its table on the page.
- **Bars of sheets only where there is room for the names too.** At 1280 px, a common laptop, they cut the names of the companies.
- **The older bars of a chart are stacks of sheets, the newest is solid.** The newest year is no longer known by its colour alone, and the charts look like ours.
- **The controls of Financials are in the row of the tabs, and its chart is lower:** nine rows of the table are in the first view at 1440 × 900.
- **Shared parts look at the width of the content, not of the window.** Beside a sidebar the two differ.
- **No small charts, no logos, no scores.** The ticker stands on a tile where others have a logo.

**Access**

- **In a low window the receipt stands beside its value and is as wide as that side is free.** At 200% zoom it covered the value that had the focus. With a fixed share of the window it still did, for values in the middle.
- **A list that a search opens is no stop for the Tab key.** Chrome makes every box that scrolls a stop when nothing in it can have the focus. The list closed at once, and the focus was nowhere. Found because the check now reports a lost focus instead of ending there.
- **Text that is typed before the scripts arrive is kept** (`useEarlyText`). React would clear the field.
- **What is cut off in the window and on the papers moves for the keyboard only,** so everything with the focus can be seen.

**Speed**

- **`content-visibility` only for "Measured, not promised" and the three sections after the pipeline.** Measured on a phone's page with a processor four times slower: the first paint takes 148 ms instead of 200, and the work until the page is loaded 399 ms instead of 580. For all sections (another run) it was 116 instead of 226, and 351 instead of 621. But Safari has no scroll anchoring: a wrong height above the reader moves the page under them. While scrolling it costs about 3 of 470 frames.

**Laid beside pictures of the original, and fixed because of it.** Start page: the numbers on the cards were too heavy; the paper in front, "The check", was half empty, so it now lists the figures too, each with the name it was taken from; the window with the mistakes was too tall. App: the first page was only a table; the columns of the filings collided on a tablet; the focus ring of the search was too heavy; the titles in the reader had the wrong face; the company table and the smallest charts were cut off on a narrow screen.

**A test that failed twice under load was not a fault of the reader.** Against `next dev`, all browsers of the tests are one visitor to the API, and a second run within a minute reaches its limit of 120 requests (`web-pages.md` 7).

**Measured on the final build, 2026-12-24** (MacBook Air M4)

| What | Result | Target |
|---|---|---|
| Frames while scrolling through the pipeline, 1440 × 900 | median 16.7 ms, slowest 16.8; processor four times slower: median 16.7, slowest 33.3, 0.8% over 20 ms | close to 60 a second |
| Frames through the whole page on a phone's screen, processor four times slower | median 16.7 ms, 99 of 100 under 16.8, slowest 33.4 | the same |
| LCP of the start page (412 px, 1.6 Mbit/s, 150 ms, processor four times slower) | 1.08 s in both themes; 0.80 s before the rebuild | under 2.5 s |
| CLS | 0.000 | under 0.05 |
| JavaScript, compressed | 172 KB, of which at most 40 KB is ours (with the helper for class names and parts of Next's link) | 60 KB of our own |
| The whole start page | 499 KB light, 539 KB dark | |
| The finished showcase in a browser | 44 pages, 133 jumps inside pages, 49 links to other sites: no dead link, no console error, no request to another site | the same |
| Contrast on the real pixels, both themes, 1440 and 375 px; the first screen at five widths | about 5,400 texts of the showcase and 8,300 of the app: none below its limit. Not counted: the number under the lens, which the lens shows itself, and two lines in the faded end of a paper | 4.5 and 3 |
| Places that get the keyboard's focus, at 1440 × 900, 375 × 812 and at 200% zoom | about 3,000, each with a visible outline, and every value in view | all |
| Sideways scrolling at 320, 375, 768, 1440 px and at 200% zoom | none | none |
| End-to-end tests | 32 of 32 through Caddy on the production build; 30 of 32 on `next dev`, without the two that need Caddy | |

## The product (2026-12-24)

Savya's third prompt for the branch `web-redesign`: "from a good-looking demo to a real product". Somebody who has never heard of MarketLens should find a company they know, read its newest
figures at once, see where a number comes from and trust it, within a minute, without anything that jumps, flashes or loads visibly. The rules are in `web-design.md`, `web-pages.md` and
`launch.md` 7.2; here is what was open, and what we chose.

**The data of the public site**

- **All 50 companies replace the five (Savya).** With five, the site was a demo of the app; with 50 it is the product, and installing the app is for those who want all reports since 2019. The size is
  no reason against it: 223 MB of the 1 GB that GitHub Pages allows.
- **A company that fails keeps yesterday's data, and the sixth failure stops the day.** With 50 companies one of them will fail sooner or later, and a site that then stays old for all of them would be worse than one
  line that says "Not refreshed today". What the failed attempt had already stored is taken out again: a new report without its figures would look like a mistake of ours.
- **A 403 stops everything at once.** It means that the SEC refuses the machine and not the company. Asking 49 more times would be rude and would not help.
- **A report that was read in part is no failure.** JPM's quarterly reports are always `partial`; as a failure, JPM would never be refreshed.
- **The companies are refreshed one after another.** Only so is it clear which one failed. It is slower than all at once; how much, only a real run will show.
- **One data file for each company, loaded when it is needed.** With all figures in the page, `/` would have several megabytes. The file also has the first lines of each section of the annual report, for the window on
  the first screen.
- **`sitemap.xml` is compared with the finished pages** by `scripts/showcase.py`. A list that is made separately is wrong after the first new kind of page.

**Finding a company**

- **`/companies` exists on the public site only.** The app's first page is the same list already.
- **"xyz" is the ticker of Block,** so the site answers with Block and not with "Nothing found".
- **ConocoPhillips has no other name.** "Conoco" is the start of its own name and is found anyway.
- **What is typed stands behind the `#` of the address** and is written there 0.3 s after the last key, or at once when something is clicked. In front of the `#` it would be sent to GitHub with every
  reload. Next.js throws away a page change that has begun when the address is changed after it, so a quick click after typing was lost at first.
- **No field has the focus by itself on `/companies`.** On a phone the keyboard would cover the list that the page is about.

**The dashboard**

- **The table is in billions of dollars, sorted by revenue.** So six metrics fit beside the names without sideways scrolling, and all numbers of a column have the same digits after the point.
- **The metric is a part of the path on `/compare` and a parameter on `/dashboard`.** The first has a finished page for every metric, which the script checks and a search engine finds; the second is one page.
- **"Remove all" beside the chips** was not in the prompt. As a stranger I wanted to compare Coca-Cola with Walmart, and had to remove five companies one by one.
- **The pointer does not ask again for a file that failed.** The message with its button would go away from under it. A click asks again.
- **The sidebar stands below the header there,** so that every page of the site has the same header in the same place.

**Motion**

- **View Transitions through React's `<ViewTransition>`,** which the React inside Next.js 16.5.3 has. Next.js's own switch for it is not needed. Browsers without it change the page at once.
- **The new page begins 70 ms after the old one begins to leave.** With both at once the texts can be read on top of each other; one after the other takes twice as long.
- **Back is handled by us.** React animates a page change only when it begins it, and Next.js takes Back from the browser at once. A line of script in the page hears the event first and hands it on inside a transition. The
  places of the pages are kept in `sessionStorage`, one for each entry of the history.
- **A click during a page change goes to what lies under the pointer.** The browser shows pictures of the page for that time, and no click reaches anything behind them. So a press ends the change, and its click is sent
  again to what is there. Ending it with `skipTransition()` would be simpler, but React writes that into the console as an error.
- **Charts glide by script and not by CSS.** Lines, names and the axis have to arrive together, and the points of a line are no property that CSS can animate.
- **The theme is kept at the click.** It was written in the first frame of the fade, so somebody who left the page at once lost it. Found by a test on the production build.
- **Fonts are `optional`.** With `swap` the text changes in front of the reader on every first visit. The price: on a slow first visit the page keeps the fallback, which has the same width.

**The receipt**

- **It stands beside its value.** Above and below are the rows that people read next.
- **Where it must cover something, it covers the labels of other values.** At 1280 × 720 every place around a value of a company page has something in it. All of it counted the same, and 42 of 108 receipts lay on
  the sentences or on their own label, in the app also on the name of the company. Now the name, the sentences and the value's own label come first: 0 of 108 on the site, 0 of 108 in the app, in six window sizes.
- **In the window of the first screen, on a phone, it has no "What is this?".** With it the buttons were below the edge of the window. The full receipt has it.
- **Numbers per share keep the digits of their row** (0.30, 0.375): cutting them to two would change them.

**What people see of us**

- **The pictures for shared links are JPEG,** made with `sharp`, which Next.js brings along. As PNG such a picture has 820 KB; as JPEG the largest of the 50 has 78.
- **A company that is known by its ticker is named once in titles:** "AMD", not "AMD (AMD)".
- **A printed page lists its filings with their addresses.** A link cannot be clicked on paper.
- **"Report a mistake" is a link to a GitHub issue,** because a form would need a server.

**Found late: the app's health check asked the API for data.** Docker asks `/healthcheck` every ten seconds and takes any answer, also a 404. Since the not-found page has a search, that 404 loaded the list of companies. In
CI the server runs before the database has data. In a rehearsal it remembered an empty list of companies for five minutes, and 20 of 34 browser tests failed. The address has an answer of its own now (`web/app/healthcheck/route.ts`). It was
found only by a rehearsal of the CI job with its small test data; `next dev` with all 50 companies never showed it.

**The review.** A separate agent got the prompt, the checklist and the running site, and had not seen the work. It found no wrong value, period, unit or accession number, but 17 other things. All
are fixed. The most important ones:

- **`/companies/APPLE` said that we do not have Apple.** An address may be a name as well, so the not-found page now asks the same search and says "Did you mean: Apple". "aple" is found too, and "-" or "..." find nothing instead of everything.
- **On a phone, the table of all 18 metrics had its own frame to scroll in,** and more than half of it was out of sight. It has its full height now. The fixed header is gone there, so each group repeats the periods.
- **The video showed the old app.** It is filmed again, with a script, on the production build with all 50 companies.
- **Two of the five colours for lines were too dark on the dark theme.** They have a contrast of 3 to 1 or more now, against the page and against a card, and the test for readers with a colour deficiency still passes.
- **An address with six companies, or with one that we do not have, lost them without a word.** A line says now what is left out and why.
- **The lens of the first screen lay over the table without JavaScript,** where nobody can move it away. There it is hidden.

Two wishes of the reviewer as a stranger are built as well: "Newer: Q3 FY2027" beside the switch for years and quarters, and an answer when the CSV file is saved.

**Not done, and why**

- **"apple revenue" and "health care" find nothing.** The search finds companies by ticker and by name. The names of metrics and sectors in it would be a second kind of search; the sectors have their own filter.
- **The browser tests of the public site do not run in CI yet** (`npm run e2e:showcase`). They expect all 50 companies, and the test data of CI has seven, so their place is `showcase.yml`, between the check of the
  pages and publishing. Left for the next step, because a test that fails there by chance would stop the site from refreshing: first they should pass on GitHub's machine a few times.
- **The daily run with 50 companies was not measured on GitHub.** Only a real run shows its time.

**Measured, 2026-12-24** (MacBook Air M4; before: the rebuild with five companies)

| What | Before | After | Target |
|---|---|---|---|
| Pages; files; size | 47; 303; 22 MB | 473; 2,498; 223 MB | under 300 MB |
| Building the pages | 38 s | 42 s; 16 to 24 s with the cache | under 5 minutes |
| `/`: HTML compressed (and not) | 105 KB (770) | 82 KB (637) | under 150 KB |
| `/`: JavaScript, fonts, pictures, compressed | 175, 91, 202 KB | 206, 91, 189 KB | |
| `/`: height on a phone, 375 × 812 | 24.3 screens | 13.9 screens | 14 |
| `/companies/NVDA/`: HTML, JavaScript, fonts | 24, 160, 41 KB | 24, 187, 41 KB | |
| `/compare/`: HTML, JavaScript, fonts | 15, 166, 41 KB | 19, 192, 41 KB | |
| `/dashboard/`: HTML, JavaScript | | 52, 196 KB | |
| LCP on a simulated phone (1.6 Mbit/s, 150 ms, processor four times slower): `/`, a company, the dashboard | | 1,072, 700, 784 ms | 2.5 s |
| CLS, the same three pages | | 0.0000 | 0.05 |
| First picture after a refresh, the same three pages, also with a processor four times slower | values behind grey boxes for 4 to 5 s | equal to the finished page, to the pixel | all values readable |
| Layout shift after a click, the largest of all rows of the table in `web-design.md` 5 | | 0.0028 | 0.02 |
| Longest task after a click | | none over 50 ms | 50 ms |
| `/` of the app, empty and full cache | | 118 to 420 ms, 24 to 34 ms | |
| 470 pages in a browser | | no error, no dead link, no request to another site | the same |
| Tests | 235 unit, 32 browser | 360 unit, 34 browser (app), 28 browser (public site); 2,729 Python | |

The JavaScript has grown by 26 to 31 KB: the search with its names, the chart that changes in place and the page changes are new.

## 2026-12-24: What the site says about itself

Savya looked at the finished start page and asked for these changes.

- **"What it does not do yet" is gone, and nothing takes its place.** It spoke of things that nobody had asked for, and made a finished product look unfinished. The advice line stays in the footer.
- **"What it gets wrong" became "What we refuse to show".** The old section listed four errors that are still in our data. A visitor who reads that first doubts every number. The new one shows what the checks
  stop. It covers all 240 values that are left out, by rule: 62 differences of two figures that do not fit, 28 below their own quarters, 148 with a tag that means something else, 2 below zero.
- **The cases were read in the data and not in our notes.** The resolver ran over the stored facts of all 50 companies, read-only, and gave the same 26,345 values and the same 240. GE's fourth quarter of 2022 at
  minus 12.1 billion, which `xbrl-facts.md` names, is no longer such a case: a later filing has that quarter. Its research spending is one (808 for the year, 1,269 for nine months, in millions).
- **Known errors are not hidden, they moved.** They stand where somebody would rely on the value: in the receipt of Visa's dividend of fiscal 2021, above Deere's Item 7, at JPMorgan's quarterly reports.
  "Known mistakes" is gone from both dashboards, the sidebar, the footer, the about page and the pipeline.
- **"Compare them all" is one chart.** Choosing companies and sorting is the work of the dashboard. The table beside the chart also showed other companies than the chart did.
- **Three measurements are on the start page,** because nobody found the page with all seven.
- **The seventh card was missing in builds that do not ask the SEC:** their `SHOWCASE_REFRESHED` is an empty text, and `??` lets that through.
- **The test count is the number that passed,** 2,728, without the one that is known to fail.
- **The frosted search blurred nothing, in either theme.** The name of the header for page changes switched it off. The film of the light theme is out of focus anyway, so only the dark one showed it.
- **One test of the app pressed Tab before the page was there.** The chart below the field arrives 70 to 100 ms after it, and on a fast run there was nothing to go to. The test waits for the chart now.

**Measured again:** the start page has 13.2 phone screens (13.9 before), 86 KB of HTML (82) and 202 KB of JavaScript (206), compressed; LCP on a simulated phone 1,080 ms, the dashboard 772, a company 700; CLS 0.
13,619 values on 473 pages equal the API's answers, 0 wrong; 470 pages opened in a browser without a problem; 108 receipts, none covers what it must not.

## 2026-12-24: The reader on the first screen

- **The opening plays on every visit again.** The brief had asked for its last state after a refresh, so the number was marked and its receipt open from the first moment. Savya found the earlier way better:
  a plain table, and then the lens comes. The values are still there in the first picture. The headline types itself only once in a session, because a text that vanishes at every refresh is in the way.
- **A character, but our own.** Savya likes the small creature on Tessera's page that looks at the pointer. Ours is the logo with a magnifying glass: it says what the product does, and the lens comes out of its hand.
- **At the right end of the window,** so it looks across the table at the number that it shows.
- **It moves only when the visitor does.** An endless movement would need a pause button.
- **Found by its test:** the empty places of the text above lay over it and took its clicks.

**Later the same day: the first reader was wrong, and the lens is gone.** With a smile, paws and a magnifying glass it was a cartoon, and it did too much. Savya wants it to appear from behind the
window and nothing else, and no number marked. So the lens, the receipt that opened by itself and the button "Play it again" are removed. The new figure was chosen from twelve drawings on the real film:
lines looked like a beehive, flat shapes like a ghost of an old game, dots lost their eyes on the dark film. Frosted glass belongs to the window it stands behind. Only its eyes still move, with the pointer.

## 2026-12-24: A ruler instead of the strip of film

- **Savya did not like the strip of film in "What we refuse to show"** and asked for exactly the ruler and the movement of Tessera's "What we threw away". So the measures and times are the ones measured on that
  page: 8 lines for each entry, a mark of 26 px, 5 seconds, words that move 8 px in 250 ms. The code, the words, the colour and the slip of paper are ours. The likeness is wanted.
- **Two differences stay:** the list waits while the pointer is on the slip, and it has a pause button, because WCAG 2.2.2 asks for a way to stop what moves by itself.
- **The dimmed words are a little darker than there** (62% and not 55%), so that they have 5.1:1 in the light theme.
- **Found on the way:** the light on the strip of film never filled. Its animation changed the size of a background picture that it did not have, and the test only asked whether an animation runs. The test
  measures the width of the mark now.

## 2026-12-24: The dotted reader, and a chosen company that nobody could see

- **The reader is made of dots now, and sits at the left above the search of the window.** Savya chose "L big dots" from the twelve drawings, instead of the glass one that Claude had picked. It is drawn from
  the number of dots in each row (`components/reader.tsx`). A thin ring in the colour of the dots goes around each eye: on the dark film the gaps between the dots are as dark as the eyes.
- **The arrow keys put a company behind the title of its sector.** The title stays at the top of the list while it scrolls, and `scrollIntoView` takes a row below it for visible. Both lists of companies had
  the fault, in the app too. They have a `scroll-padding` of the height of the title now, so the first company of a sector also shows the title.
- **Its test goes through the whole list, down and up,** and asks what lies on top of the chosen row. It fails on the build of before, at Alphabet.

## 2026-12-24: Less haze, and drawings that move as things do

- **The first screen has no white veil over its window any more.** Savya: "too much haze". The film still goes over into the page, but behind the window.
- **"Compare them all" is gone from the start page.** The dashboard opens with the same chart. In its place are five measured cards of `/how-it-is-built`, "Computed from filings, not typed by hand"; "Measured, not
  promised" at the end of the page went away, because it showed three of the same cards. The headline follows the one that Savya named from Tessera, and says "from filings", because that is what is true here.
- **The case in "What we refuse to show" is a window that runs out of the page** and no slip of paper in the middle of it. The values moved to its left, because the right side fades.
- **Every drawing moves in its own way.** Before, all parts dropped or grew on arrival and went up 5 px under the pointer, also a drawer, which can only slide. Rejected: a library for motion or physics. The curve of
  a free fall is a cubic Bézier exactly, and the rest is a way along an edge of the room.
- **What is hidden is cut off by the outline of the part's own block.** That is exact for a part that goes along one of its edges, and needs no second drawing.
- **The comparison lost its small form** (`small`, `address="none"`), which only the start page used.

## 2026-12-24: One search on the first screen, the command, and real glass

- **The large search is gone from the first screen, and the command that installs the app is in its place.** The search in the header finds the same 50 companies. Savya asked for the command as Tessera shows it: one
  line, its end faded out, a button that copies it. The search inside the window stays, because it filters the tree there.
- **It says for whom it is:** macOS and Linux, with Docker. "What it installs" leads to the whole command, the script and the needs. Windows has no command, because it is not supported (`launch.md`).
- **"The same frosted look in both themes" meant the same material and not the same colour.** Claude had painted one blue over the film in both. The glass now takes its colour from the film.
- The soft dark patches behind the small words on the film are gone too; the letters have a dark edge instead.

## 2026-12-24: No double exposure between two pages

- **Filmed frame by frame, the page changes had four faults:** both pages could be read at once, the mark in the bar was seen twice, a page with another frame (the dashboard) and the footer cut without any fade, and a link to a
  far place jumped 13 screens in one frame.
- **Now the old page is gone before the new one begins** (140 ms, then 360 ms). It takes 0.5 s and not 0.3 s, but the new page can be used from the first moment.
- **React animates only the outermost of what comes or goes.** So `(pages)/layout.tsx` and `dashboard/layout.tsx` are a `<Page>` too.
- **The ticker does not fly any more:** it stands before the name in a table and behind it in a title, so the two crossed on the way.
- **A far place on the same page is shown like another page.** Scrolling there would run through the pipeline and all drawings.
- **The list of a search slides open and does not grow.** While it grew from 97%, an arrow key measured a smaller list and scrolled a few pixels short: 1 of 12 runs of the test for the arrow keys showed it.

## 2026-12-24: The first screen does not repeat the header

- "Open the dashboard" and "See all 50 companies" are gone from the first screen: the header has both, and on a phone its menu. Savya asked for it. More of the table can be seen.

## 2026-12-24: The arrangement of Tessera

- **Savya asked for a one-to-one copy of the look of Tessera:** its fonts, the size of its window, its sidebar and its dashboard. The measures were taken from its pages at 1440 × 781, 768 and 375 px. The code, the words, the drawings, the
  colour and the reader are ours.
- **One serif less.** Tessera has Cal Sans, Figtree and a monospace. The text of a filing is in Figtree now, and the axes of the charts are in the monospace.
- **Every page but the start page stands beside the sidebar.** So `/dashboard` moved into the frame of the other pages. The header of the showcase is the bar of the film only.
- **Search takes the place of Tessera's GitHub button.** To find a company is what this site is for; GitHub is in the footer of the start page and on the about page.
- **The two charts show what is true here:** the largest companies by revenue, and how the figures were obtained (reported, or derived from two longer periods). Tessera's show tasks that passed or failed; an equivalent would be the 240 refused
  values, which have their own part on the start page.
- **The comparison and the table of all companies stay below the overview,** so nothing that the dashboard could do is lost.
- **The companies stand in the script of the layout and not in every page:** the sidebar on 470 pages had made the site 32 MB larger.

## 2026-12-24: The drawings are built once and then stand still

- **Savya: "the motion graphics are really weird. Can't you just do a simple thing?"** Filmed beside Tessera's, ours had two faults. They were complete from the start and then squashed or wobbled, while his begin with an empty ground and are filled piece by
  piece. And the pointer undid them: with the mouse on the first card the sheet went back into the tower, and its callout pointed at nothing.
- **Now one rule for all nine:** piece by piece, in order, once. The falls, the bounce, the dashes that ran for ever, the blinking dot and all answers to the pointer are gone, about half of the code with them.
- **A callout appears with the thing that it names.** The rule "labels are there from the start" holds for the number and the words of the card; the callouts are part of the drawing.
- **They wait for half of the card and not for a fifth of it:** before, most of the motion was over when the drawing came into view.
- **On `/how-it-is-built` no drawing had ever started,** because the script that watches for them was on the start page only. It is on both now, and a test looks at every drawing of both pages.

## 2026-12-24: The pieces of the drawings come out under the pointer

- **Savya: "But now nothing is moving at all. Please see Tessera's website properly."** The entry before this one went too far: with every answer to the pointer gone, a drawing was dead after two seconds. All ten drawings of Tessera were filmed again, at rest and with a
  pointer on eleven places of each. Three things keep them alive: dashes that run, a ring that goes out from the important piece, and the piece under the pointer that stands out, is named, and lets the others fade.
- **Now ours do the same, with one difference:** a piece does not only rise by 5 px. It slides out along an edge and goes back in, as Savya asked on Dec 23: a bundle out of its stack, a drawer out of its cabinet, a strip of companies out of its field.
- **What made it weird before stays gone:** the pointer moves the one piece that it is on and not the whole drawing, the callout goes with its sheet, and nothing bounces.
- **One listener for the page and not one for each piece** (`lib/point.ts`), and the drawers of a cabinet are one drawing that is used a hundred times.

## 2026-12-24: Every sector has a page

- **Savya: "The individual sector page should open something more useful compared to this, just a small div box."** A click on a sector only filtered the table at the end of the dashboard. On the public site it now opens a page of its own, `/sectors/[sector]`.
- **Towers and a list, and not a second table:** the drawing shows the sizes at a glance, the list has every value with its receipt, and they mark each other. A loss has no tower but an empty place.
- **No sum for a sector and no share of it:** the companies' fiscal years end on different days, and ours are not all companies of the sector.
- **Texts about the companies are new here.** They say what a company does and how to read figures, never how a company is doing. Each product was looked up in the newest annual report.
- **A value from an earlier year is not compared.** It is one of 300: Broadcom's net income ends with FY2024 in our data, while its other figures are from FY2026. The cause is in the data code and is not looked into yet.
- **The app keeps its filter:** it has the same sidebar, but its dashboard is made on request, and 11 more pages would ask the API for more.

## 2026-12-24: The sidebar glides, the search has no remnant, and the graphs move as on Tessera

- **Savya: "solve this properly, the transition too", "the search bar leaves a shadow behind", "the graphs should exactly replicate tessera website, the motion graphics and everything".**
- **The narrow sidebar was 80 px too short for its icons,** so one was cut in half, and it changed its width in one frame. It is 48 px wide now, because then an icon stands at the same place as in the whole one: nothing but the edge has to move. A name appears beside an icon at once; before, only the slow `title` of the browser had it.
- **The remnant in the search was the title of the sector before,** pushed half out by the next one. That happens with every title that stays at the top, so they scroll with their companies now, also in the field of a page.
- **The graphs are drawn on a canvas, square by square.** His were measured: 60 frames of the start, and the strength of the squares in each row. The SVG of before could only be moved as a whole or uncovered; his bars are shaded anew at every height.
- **Not taken over:** his blue, because indigo is our colour in every chart and drawing; and that his bars start again when the sidebar is folded, which looks like a mistake.
- **Two tests changed:** "nothing moves" counts only what moves in time, because the soft edges of the sidebar follow the scroll position; and the test of the app's sidebar waits until it has arrived.

## 2026-12-24: The ends of the lines in the comparison

- **Savya, with a picture of the names beside the lines: "fix these issues properly, make the website look poorly build".** The way from a line to its name was made of pieces that did not meet: dots, a gap, and a short dash that could be bent. The points cut their own line with an edge in the colour of the card. The grid ran on behind the names.
- **Now one unbroken thin way from the last point to the name.** It is pale and has no point at the end, so it does not look like a value. The plot is wider too: half of the last period counts as room for the names.
- **Names in a crowd move as little as possible together** (`spread` in `lib/chart.ts`): before, all of them were pushed down and the last one lay on the line of zero. The test of that function has the new places.
- **New colours for the five lines,** green instead of olive. Every pair is still far enough apart for the common kinds of colour blindness (9.1 dark, 9.6 light; 8 is the aim), a little less than before (12.4 and 13.5). The names at the lines say it without colour.

## 2026-12-24: Logos

- **Savya: "I think we should also add the company logos", then "Download and add them".** This replaces the rule "no logos" of the first design.
- **The 50 files come from Wikimedia Commons,** which lists 49 as free of copyright and NVIDIA's under the Apache licence. They are still trademarks. We use them only beside the name of the company, say on the about page that we are not connected with it, and leave them out of our licence (`web/lib/logos/SOURCES.md`).
- **Copies on our own site,** because no page asks another site for anything. They are cleaned: no scripts, comments or links in them, and a test checks that.
- **White tiles in both themes.** Coloured versions for dark mode would change the logos, and many owners do not allow that.
- **Long words become a letter in small tiles** (six companies), not the ticker as first planned: the ticker stands beside the tile already.
- **The largest net incomes and the newest reports of the dashboard** have the symbol where a rank and the form stood. The form now stands in the line below the name.

## 2026-12-24: The window of the start page becomes the dashboard

- **Savya: "Make the home page-to-dashboard transition even smoother."** Filmed frame by frame it had three faults: the screen was empty for a moment between the two pages, which is hard to miss from a dark film to a white page; the mark was seen twice, because it has other proportions on the two pages; and the theme button flew across the headline.
- **Now it is one movement.** The window grows until it is the next page, and on the way back the page becomes the window again. That is also what it means: the window is a look into the dashboard. It counts for every page that is opened from the start page.
- **Nothing flies over it.** The bar of the film, the sidebar and the foot belong to their pages and are covered or uncovered with them. This replaces the gliding parts of the bar.
- **The still moment after the click went from 117 to 50 ms** (with a processor four times slower from 433 to 200 ms). For a change of pages the browser styles every element again, and most of the 10,000 of the start page are far below the screen: they are left out while the page goes. The place of the window is written only for the pictures of the change, because on the root of the page it cost another 35 ms.
- **The graphs of the dashboard begin when the page has arrived.** Before, the first bars had risen before anyone could see them.
- **Two tests changed.** "Each page goes before the next one comes" begins far below the window now, where that still holds, and the name of the sidebar is checked between two pages that both have it. A new test measures the way out and back.

## 2026-12-24: The track of the response times can be explored

- **Savya, with a picture of the track: "make this more interactive".** Before, pointing at it only played its beginning again.
- **It answers with what was measured.** The load test wrote down three times for the pages: half had answered after 8 ms, 95 of 100 after 22 ms, 99 of 100 after 41 ms. Between them only "at least" is known, so it says that and does not estimate. A test compares the three with `launch.md` 10.1.
- **The mark follows from left to right only.** With the exact place under the pointer it ran away from a pointer that rested on it.
- **It is a slider for the keyboard and a screen reader,** because the two other times are not in the words of the card.

## 2026-12-24: Installing has a page of its own

- **Savya asked whether "Install" in the sidebar should lead to the start page.** No: every other place there is a page, and the jump lost the sidebar and the reader's place. "Install" in the sidebar and in the footer now opens `/install`.
- **The start page keeps a short part** with the command, the video and the way to that page. "What it installs" under the command of the first screen still goes down to it.
- **Nothing on the page is from memory.** The commands, the folder, the port and what it needs are in `web/showcase/lib/install.ts`, and a test compares them with `ops/install.sh`.
- **Removing says that the images stay in Docker.** `docker compose down -v` does not delete them, and the one of Postgres takes 4.2 GB.

## 2026-12-24: A new set of icons

- **Savya: "Redesign each and every icon that is present in the dashboard so that it looks aesthetically pleasing", then, after a preview, "check the homepage too and redesign the icons there too".** The old ones were thin empty outlines with sharp corners, and looked as if they came from different sets.
- **A dark line with one soft part in the colour of the film.** The colour ties them to the mark and to the graphs of the dashboard. A set that is all filled was too heavy for a list of 19 places, and a set of lines alone is what we had.
- **All at once, in the site and in the app,** because they share the icons and two styles beside each other look like a mistake. The ten steps of the pipeline are drawn new too.
- **They keep their sizes.** The empty edge of the grid is cut off, so the drawings are larger without moving a word.
- **Places and figures have different icons now:** bars for the metrics, a table for the figures of a company.
- **The test of the sidebar's button** looks at the direction of its arrow, because the new icon has no pane that changes its width.

## 2026-12-24: A new mark, the lens among the pages

The old mark, three lines in a blue tile, looked like a menu button and showed neither a lens nor a report. Savya chose the new one from eighteen
drawings: three pages that make room for a round lens. It has one colour and no tile, like the name beside it, and four pieces, so it is still clear
at 16 px. The colour is lighter in dark mode, because without a tile the old blue could not be seen there. Nobody has checked it against registered
trademarks.

## 2026-12-24: The icons are only lines

Savya: "remove the colour inside all of the icons". The soft part is gone from all of them, in the site and in the app; the drawings stay. The icon of the
open place in the sidebar was bright through that part, so now its line takes the colour of the film.

## 2026-12-24: A report to read in place of a CSV file

- **Savya: "How can a user tell what the thing is that is written in the CSV file?"** Nobody can: it was 300 rows without a word about them. "Download report" gives a PDF that says what it shows, how to check a number and what each figure means, and then has the figures by sector. Every number is a link to its filing. Each sector has a report of its own.
- **It is made with the pages, not in the browser** (`web/showcase/lib/pdf.ts`, `report.ts`, `app/report/`). So it needs no JavaScript, and visitors load nothing for it. We write the PDF ourselves, about 300 lines, because a package for it would be a new dependency.
- **A value of an older year says so below the number,** as on the dashboard.
- **"Download JSON" stays** for programs, and "Download as CSV" stays on the financials of a company, where the table beside it says what is in it.

## 2026-12-24: The dark film shows the filings too

- **Savya: "When I am changing it to dark mode, those appear just as mere dots. That isn't good."** The dots were larger than the lines of the reports, so the headline promised filings and the picture had none. The dark film is now the negative of the light one: the same camera, the same pages, and letters that glow. Savya saw it as a preview first.
- **It gets its light by a curve, not by darkening the light picture:** darkening made the pages grey and hid the lines. Behind the headline, the command and the small words below it the light is lower.
- **The picture of the other theme is loaded after the page.** Filmed on a slow connection, the first change of the theme showed an empty ground for about 0.4 s. It costs at most 146 KB on a computer and 47 KB on a phone, when nothing else is loading.

## 2026-12-24: One blue for the mark

- **Savya: "use this shade of blue rather than the one that you have. The one that you have right now looks like a lighter shade of purple."** The mark had a lighter blue in the tab and on dark pages, first `#aab6ff` and then `#5b74ff`. Now it is `#2a3fb8` everywhere.
- **In the tab and on dark pages this blue is a tile, with the mark in white.** The bare mark in this blue has a contrast of 1.3 on a dark tab and 1.9 on a darker one, so it would hardly be seen.

## 2026-12-25: A new video, with sound

- **Savya: "Get an aesthetic-looking video with the necessary sound effects … Do not show the subtitles as a bar on the bottom."** The old one was a silent walk through the app with a line of text at the bottom, and it still had the old mark. The new one tells one story: a number, the page it comes from, and the way between them.
- **It shows this site and not the installed app.** The site is what a visitor can open at once. The app appears as its command.
- **The site in it is real.** The built pages run in a browser whose clock is moved by a sixtieth of a second for each picture, so the search, the receipt and the charts move as they do for a visitor. The page of the report is NVIDIA's text from our database, set anew, with its table in columns.
- **The sound is made by a script,** music and effects, from sine waves and noise. Nothing is borrowed, so there is no licence to keep. It has -16 LUFS and a true peak of -1.5 dB. It was checked by measuring only.
- **7.5 MB instead of 2.8.** It has 60 pictures a second, and hundreds of small pages move in it. It loads only when somebody plays it.
- The scripts stay in `scratch/video/` as before, so they are not in the repository.

## 2026-12-25: A voice for the video

- **Savya chose the version with the voice.** The picture is the same; only the sound changed. The file has 7.7 MB.
- **The voice is made on the laptop** with Kokoro-82M (Apache-2.0, so it may be used in public), voice `af_heart`: American, because most visitors are expected from the US, and the one with the best grade in the model's own list. Nobody had to record anything.
- **Each line ends before its scene does.** The voice is at least 12 dB above the music while it speaks; together they have -16 LUFS. It was checked by measuring only.
- **The tools are not in the repository** and the app does not need them. They are on Savya's laptop in `~/Desktop/marketlens-video`: `voice/narrate.py` speaks the lines, `mix.sh` puts them into the film.
