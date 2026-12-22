# MarketLens status

Where we are now. Read this first in every session; update it at the end of every step. The long history (parser rounds, scores, W3b build notes, every known gap in full) is in `docs/status-archive.md`; read that only when a task needs it.

## Now

**The plan after v0.2 changed on 2026-12-20:** the goal is now to match StocksBrew's features in seven stages (PRD sections 4 and 8, TRD section 12, decision log). W8b-1, the public launch, is still next, with the same scope and date.

**W8b-1 is in progress** on branch `week-8b1-launch`. Plan approved 2026-12-21: `docs/specs/launch.md` (section 11 is the order of work); decisions: `docs/decision-log.md`, "W8b-1". Code steps done: 1 (the `api` image carries `alembic/` and `alembic.ini`, so `docker compose run --rm api alembic upgrade head` works; the API's worker count will come from uvicorn's own `WEB_CONCURRENCY`, set in step 2); 2 (`docker-compose.prod.yml`: images from GHCR by `RELEASE`, only Caddy published, over IPv4; restart, log rotation, Caddy's volumes. Started on the laptop as a separate project with local images: 200 through Caddy, 2 uvicorn workers, the API at 247 MiB). 3 (the Caddyfile: HTTPS for the names in `SITE_ADDRESS`, `www` to the bare domain, security headers also on Caddy's own errors, JSON access log, `SITE_NOINDEX`; both variables are required on the VM. Checked over HTTPS with Caddy's own certificates, not Let's Encrypt's; 8 browser tests pass). 4 (the CI `build` job: on a `v*` tag, after the three gates, both images to GHCR. Its scripts ran on the laptop with a stand-in for the push; GitHub runs it at the first tag). 5 (`ops/deploy.sh <tag>`, with `--no-migrate` to go back by hand. Run for real on the laptop in a throwaway clone: 3 good releases, a missing image, broken pages after a migration, a container that never starts, each back on the old release. Not yet run on Linux). 6 (`ops/backup.sh`, its systemd timer, `make restore-check FILE=...`, and the steps to restore on the VM in launch.md 13. A real dump of the laptop's database is 83 MB and restores with all 758,499 rows, in about 10 s by the VM's steps. Azure and Discord were a stand-in, and the timer has not run on Linux). 7 (a 404 answered to `web` is not counted, `api/rate_limit.py`. Through Caddy with the limit set to 60: 300 made-up filings gave 300 plain 404s and left the bucket full). 8 (`workers/operator_alerts.py`: `alert_jobs` hourly and `alert_stale_filers` daily, to `ALERT_WEBHOOK_URL` of `worker-io`. A real worker container reported a job that failed, once, and sent again what a webhook that was down had refused; Discord was a stand-in). Next: step 9, the load test. The backup unit runs as a user `marketlens` in `/opt/marketlens`, so the VM's admin user gets that name. After the first tag, Savya sets both GHCR packages to public, or the VM cannot pull them. For the VM set-up (step B): `data/raw` must belong to uid 10001, the image's user, or the workers cannot write to it on Linux.

**W8a (the data site's pages) is merged** (PR 11, 2026-12-20). Design: `docs/specs/web-pages.md`; decisions and measurements: `docs/decision-log.md`, "W8a". W7b (PR 10) is merged, and `web` is a required check on `main` next to `lint` and `test`.

**What was built**

| What | Where |
|---|---|
| `sic`, `industry` and `exchange` filled by the company sync | `ingestion/company_master.py` |
| A rate limit of its own for the `web` container (1,200 a minute), known by its socket address only | `limit_for` in `api/rate_limit.py`, `docker-compose.yml` |
| Where paragraphs start: stored per section (migration `0007`), served per window | `ingestion/sections.py`, `api/routers/filings.py` |
| Typed API client for the server and for the browser; `/v1` forwarded by `next dev` only | `web/lib/api/`, `web/next.config.ts` |
| Landing page, company page, financials, compare, filing viewer, not-found page | `web/app/`, `web/components/`, `web/lib/` |
| 5 Playwright tests through Caddy beside the smoke test; 62 Vitest tests | `web/tests/` |

**Checked**

- `make test`: 2,475 passed, 1 strict xfail (DE FY2025 Item 7, a known miss), coverage 99.6%. `make lint`, eslint, typecheck, Vitest and `types:check` are clean.
- The browser tests pass through Caddy on the full local database, and on CI's test data (throwaway containers, `next dev`). The `web` CI job passed on the PR.
- Local database: migrated to `0007`, all 1,593 filings parsed again. All 3,915 sections have their paragraph starts; an MD5 over every other column is the same as before, ids included. All 50 companies have `sic`, `industry` and `exchange`.
- With the `web` bucket kept empty for over five minutes: a page in the cache still shows its data, also after its five minutes when every refresh gets a 429; a page not in the cache shows the error page with a 500, without the cause, and works again seconds later; a visitor's own `/v1` calls are not affected.
- The pages on a 375-pixel phone: wide tables scroll inside their frame, the page does not.

**For you to decide or do**

1. **Any other copy of the database** (the laptop's is done) needs `make migrate`, `make sync-companies` and `make parse-sections ARGS="--all"` (5 minutes on the laptop), in that order.
2. **Choose a price source before stage 3** (it must allow public display), with a monthly budget. Nothing in W8b-1 waits for it.
3. **Your README rewrite** is still uncommitted and untouched; neither version mentions `web/` or `make site-up` yet.
4. **ESLint 9 is no longer supported upstream** (npm says so on install), but the plugins in `eslint-config-next` 16.5.3 do not accept ESLint 10. Upgrade when they do. Node 22 ends in April 2027.
5. Still open from W5a: the local branch `week-5-chunking` (take its W5 plan text, then delete it), and the nightly chain has not run against the live SEC with its third step (`make run-task TASK=daily_filings`).

**Read these first, in this order:** `docs/specs/web-pages.md`, `web/lib/api/server.ts`, `web/lib/api/browser.ts`, `web/app/companies/[ticker]/page.tsx`, `web/components/financials-table.tsx`, `web/app/filings/[accession]/page.tsx`, `web/lib/paragraphs.ts`, `paragraph_starts` in `src/marketlens/ingestion/sections.py`, `web/tests/e2e/pages.spec.ts`.

### Where the plan stands

- **v0.2 is split in two (2026-12-20):** v0.2a "Data site, public", live by 2027-01-25: W5a, W7b and W8a (done), **W8b-1 (next)**. v0.2b "Filing answers", before the midsems on 2027-03-03: W5, W6, W7, W8, W8b-2. These are stages 1 and 2. Stage 3 (v0.3), before the campus drive in July 2027: prices and the stock page (W13a, W21), risk changes (W9, W10), about 500 companies (W20), the full eval (W19). After that: My stocks (4), Explore (5), calls and agents (6), the whole market and paid plans (7). The classifier is a side track. Order: TRD section 12; reasons: decision log.
- **Data in the database:** 50 companies; 1,593 10-K and 10-Q documents, all parsed into 3,915 sections; 5,267 8-Ks (listed, not downloaded); 721,276 XBRL facts; 26,345 `metrics_resolved` rows. 462 MB in all.
- **Item parser frozen** (Savya, 2026-10-08): no more parser changes. Coverage: 10-K 99.0%, 10-Q 98.0% (the only 10-Q miss is JPM, no MD&A title); now a SQL query (`read-api.md` 3.4). Known misses inside found sections: DE FY2022 to FY2025 Item 7 (cut at the MD&A's own forward-looking statements heading, about 30,000 characters short), INTC 10-Q I.2 (12 of 23 end early), MCD FY2023 Item 7 (+2,144). Details and scopes: archive.

## Done

- **W1 (PR #1):** uv, ruff, mypy, pre-commit; Docker and Compose (Postgres 16 with pgvector 0.8.6 and TimescaleDB 2.30.2, Redis); Settings; Alembic; `companies`; 50-company `universe.yaml`; CI.
- **W2 (PR #2):** EDGAR client (shared Redis token bucket, disk cache); company sync; `filings` table; discover found 6,676 filings; download fetched 1,541 documents with 0 failures and idempotent re-runs; Celery `io` worker and opt-in beat; 33 compressed parser fixtures; ADR-008.
- **W3:** Item parser (`docs/specs/item-parser.md`), 132 expected Item labels, per-Item status, coverage scripts, edgartools baseline, ADR-013; contents-page nesting tiebreaker; frozen 2026-10-08.
- **W3b / week 4:** XBRL facts (`docs/specs/xbrl-facts.md`): `financial_facts`, `metrics_resolved` (a table), `job_runs`, fiscal labels on `filings`, `concept_map.yaml` (18 metrics), stock splits (`config/splits.yaml`, migration `0005`), `POST /v1/admin/ingest` and the jobs endpoints behind a static admin token that fails closed.
- **W5a (PR #8):** stored sections (`filing_sections` with `section_kind`, `parse_status`, `item_statuses`, migration `0006`), the nightly `parse_sections` task on `worker-cpu`, the public read API (8 routes and `/ready`), Schemathesis contract tests and the OpenAPI snapshot.
- **W7b (PR #10):** the `web/` app with types generated from the OpenAPI snapshot, one companies page, its image and Compose service, Caddy in front, the client address trusted from Caddy only, a Playwright smoke test and the `web` CI job.

- **W8a (PR #11):** the data site's pages: landing with company search, company page, financials, compare and the filing viewer; paragraph starts (migration `0007`), `sic`, `industry` and `exchange`, and a rate limit of its own for `web`.

## Open before deployment (must be done in W8b-1 at the latest)

- **A job whose process is killed stays `running`, and no alert sees it** (failed jobs, changed concepts and companies silent for 120 days are reported since step 8). For a facts job it also blocks the company: the refresh finds the row and queues no new job. Likeliest cause: out of memory on the 4 GiB VM. Proposed: `alert_jobs` also reports jobs that run for more than a day.
- **120 days gives about three false alerts a year** (COST nearly every October; the longest gap since 2019 is 132 days). Proposed: 135. The predecessor/successor CIK mapping moved to W20 (decision log, "W8b-1").
- **On the VM, check that Caddy sees visitors' real addresses.** On the laptop Docker Desktop hides them: everything from the host arrives as the network's gateway, so all of it shares one bucket. Linux normally keeps the address for IPv4; IPv6 can differ.
- **HTTPS and security headers** in the Caddyfile, and a memory limit for `web` after measuring it on the VM. On the laptop in W7b, with one page: 43 MiB after a start, 342 MiB after 2,000 views.
- **Real accession numbers can still empty the `web` bucket** (made-up ones no longer can). With the 5,267 8-Ks, which no page links to, there are 6,860 filing pages, each cached for five minutes: up to 1,372 calls a minute against a limit of 1,200. Cached pages keep working; others show the error page until it refills. The load test decides whether the limit can go to about 2,000 (`launch.md` section 8). Caddy has no rate limit of its own.
- The CI runner is pinned to `ubuntu-24.04` (GitHub moves `ubuntu-latest` to Ubuntu 26 on 19 October 2026); upgrade deliberately.

## Rules the code now follows (keep them)

- Balance-sheet metrics have no stored Q4 row: the quarterly series serves the FY instant as Q4, with `served_from: "FY"`.
- Every `shares_outstanding` value is returned with its count date: `financial_facts.period_end` of the row's first source fact (the cover date for a cover count); the row's own `period_end` is the fiscal period end.
- 10-Q section codes are `I.2` and `II.1A`: retrieval filters (W5) use `section_kind`, never `item_code`.
- After a deliberate change to an endpoint: `make openapi`, then `make web-types`, and commit `tests/contract/openapi.json` and `web/lib/api/schema.d.ts`.
- `X-Forwarded-For` is believed from Caddy's fixed address only, and Caddy never routes `/v1/admin/*` (the smoke test checks the second).
- The `web` server asks the API only for URLs from a fixed set (`web/lib/api/server.ts`); what a visitor's input decides is fetched by the browser (`browser.ts`).
- Financial values stay strings in `web/`: `Intl.NumberFormat` formats them exactly. Table columns are matched by fiscal year and period, never by position.

## Known gaps in the data (full list with causes in the archive)

- Sum-to-year check fails for 13 company-years of 2,454 (mixed vintages after recasts at GE, MS, MCD, MPC, MRK, PM, BAC; rounded sources at CSCO). A later filing re-printing only some periods of a year is the main cause. The recast test (`RECAST_TOLERANCE` 5%) is a heuristic.
- Dividends per share: Visa FY2021 (0.32) is wrong and unchecked; the floor rule wrongly drops NEE FY2019 (1.25) and FY2020 (1.40); LLY and COP 2019 pass only because they are no longer checked.
- Rounded sources with no override possible: CSCO dividends paid, PG R&D, NVDA dividends paid (immaterial).
- Coverage per metric is complete (50 of 50) for revenue, net income, operating cash flow, total assets, equity and cash; the thinnest are R&D (29) and gross profit (24). `uv run python scripts/facts_coverage.py` lists who is missing.
- Not handled: co-registrant filings, predecessor CIKs, 10-K/A amendments (their facts are stored, the filings are not discovered); by-reference filers (RTX, VZ) have no MD&A until Exhibit 13 is fetched; 8-K use in v1 is an open PRD question (5,267 discovered, not downloaded).
- Rate limit is not proven across OS processes, and no real 403 or 429 has been seen.
- Follow-up, not built: let a series use two concepts where they agree within 0.5% on two shared periods, to win back rows lost to one concept per company.
- The filing viewer shows plain text: tables keep one line per row but lose their columns, some headings of several cells break, and page numbers and "Table of Contents" lines stay in the text. The page links to the original.
- The SEC's industry names can be dated (Netflix is "Services-Video Tape Rental"), so the page says "SEC industry" and shows our sector first.
- Not built, left out of W8a on purpose: a chart on the financials page (PRD "Screens"; the library needs approval) and margins, growth and free cash flow (FR-4.2, a later step in the API).

## Next prompt

```
Read CLAUDE.md and docs/STATUS.md first. W8b-1, the public launch, is in progress on branch
week-8b1-launch; the site goes live by 2027-01-25. The plan is approved: docs/specs/launch.md (read
all of it; section 11 is the order of work) and the decision log entry "W8b-1". README.md has my
uncommitted rewrite: leave it alone, and never add it to a commit. Code steps 1 (migrations in
the api image), 2 (docker-compose.prod.yml), 3 (the Caddyfile), 4 (the CI build job), 5 (ops/deploy.sh), 6 (backups and restore), 7 (web's 404s not counted) and 8 (alerts) are done. Next
is step 9, the last code step: load/locustfile.py and locust as a dev package (approved), as launch.md
says. It also settles WEB_RATE_LIMIT_PER_MINUTE (section 8, "Still open"), so include made-up and real
accession numbers. Two proposals wait for my answer: alert on jobs that run for more than a day, and
135 days instead of 120 ("Open before deployment"). No memory limits until measured on the VM. One
commit, and tell me what you did and why. After it come steps A to F.
Steps A to F are mine: give me exact steps and commands, never ask for a secret in chat, and never push, open a PR or touch the
VM without my yes for that action. Throwaway checks in scratch/<n>.py, one script per step, no
inline heredocs, no sed -i; use the Edit tool. Do not build ahead of W8b-1: no Ask, no auth, no
chunking, no prices, no CIK mapping (moved to W20).
```
