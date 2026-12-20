# MarketLens status

Where we are now. Read this first in every session; update it at the end of every step. The long history (parser rounds, scores, W3b build notes, every known gap in full) is in `docs/status-archive.md`; read that only when a task needs it.

## Now

**W5a is done** (2026-12-20) on branch `week-5a-read-api`: 16 commits on top of `origin/main`, nothing pushed, waiting for Savya's review. Spec: `docs/specs/read-api.md` (with "How it works" and 12 interview questions); every decision: `docs/decision-log.md`, "W5a".

**What was built**

| Step | What | Commit |
|---|---|---|
| S0 | Baseline. The local database was empty, so it was rebuilt with the existing targets (50 companies, 6,860 filings, 1,593 documents, 721,276 facts) | none |
| S1 | Spec, and the v0.2a/v0.2b split in the decision log; schemathesis in the dev group | `44392c7`, `1fb40e5` |
| S2 | Migration `0006`: `filing_sections`, `filings.parse_status`, `filings.item_statuses` | `80f0707` |
| S3 | `ingestion/sections.py`: store one filing's sections and statuses in one transaction | `08ff326` |
| S4 | `marketlens.parse_sections` on the `cpu` queue, third link of the nightly chain; `worker-cpu`; `make parse-sections` with a process pool | `6530666` |
| S5 | Backfill of every downloaded filing, and the checks below | no code |
| S6 | One engine and one Redis client per process, `/ready`, cursors, ticker lookup, rate limit, cache headers, problem JSON for every error | `d4709d2` |
| S7 | Companies, filings and section windows | `6316e2b` |
| S8 | Financials and compare | `0d5e008` |
| S9 | Schemathesis over every public route, the OpenAPI snapshot, `make openapi`; three fixes to the test setup | `598e42b`, `a229cef`, `91e63c6`, `7509e47` |
| S10 | p50 and p95 before and after the engine fix; no index was needed | no code |
| S11 | TRD, PRD, decision log, README, spec appendices, this file | the `docs:` commits at the end of the branch |

**Numbers**

- Tests: `make test` 2,415 passed, 1 strict xfail (DE FY2025 Item 7, a known miss), coverage 99.60%. Before this week: 2,184 passed, 1 strict xfail, coverage 99.30%. `make lint` is clean.
- Backfill: 1,593 filings in 124.5 s with 8 processes (686 s of CPU), 0 failures, 3,915 sections, 256 million characters. `filing_sections` takes 114 MB with its indexes (`pg_total_relation_size`). Largest section: 962,324 characters (Southern Company, 10-K FY2018, Item 7).
- A second full run changed nothing: the MD5 over every column of every row, ids included, is the same. All 3,915 texts equal their slice of `visible_text`.
- Coverage cross-check: on the 1,541 filings that were on disk in October, 388 of 392 10-Ks (99.0%) and 1,126 of 1,149 10-Qs (98.0%), exactly as recorded then. With the 52 filed or fetched since: 394 of 398 (99.0%) and 1,171 of 1,195 (98.0%). The misses are the same: RTX and VZ FY2018 and FY2019 (by reference) and every JPM 10-Q.
- Latency on the running stack, 200 sequential calls per route, milliseconds. "Before" is the same code with the old engine per request:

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

**Deviations, and why**

- *Coverage cross-check:* the prompt's two totals are for October's files. Costco's 10-K of 2026-10-07 was filed before the cutoff I first used but downloaded today, so the comparison goes by file date, not filing date.
- *Filings that failed after their download are retried* by the next parse run, after new and stale ones (the prompt named only those two groups).
- *Filing lists show 10-K and 10-Q unless `form=8-K` is given:* the 5,267 8-Ks have no document or sections here.
- *The rate limiter lets requests through when Redis is down*, and logs it.
- *`years` counts back from each company's own latest year with data* for the metrics and period asked for.
- *Two extra small modules*, `api/caching.py` and `api/lookups.py`, and the test helper `tests/api_seed.py`.
- *Coverage now traces greenlets* (`pyproject.toml`): without it, lines after an awaited query counted as missed although they ran.
- *TRD:* no last close on the profile, no chunk anchors yet (both as the prompt says), and `make reprocess` is replaced by `make parse-sections`, which finds stale rows itself.

**Unfinished, or for you to decide**

1. **The branch `week-5-chunking`** (yours, local, never pushed) also has a migration `0006`, a `FilingSection` model and an `ingestion/sections.py`. It cannot be merged after this one. I did not touch it. When W5 starts, take its W5 plan text and delete it.
2. **Your uncommitted README rewrite** is still uncommitted. The README commit on this branch edits the old text; I added the same facts to your draft, and the draft before my edits is in `scratch/savya-readme-draft.md`.
3. **`sic`, `industry` and `exchange` are null for all 50 companies:** the company sync never fills them ("a later enrichment step"). The API returns them as null; W8a's company page will want them.
4. **The nightly chain has not run against the live SEC with its new third step.** `parse_sections` ran through `worker-cpu`, but only after the backfill, so it found nothing to parse; discover and download ran as `make` commands, not as tasks. The chain's order is covered by tests. Resume at `make run-task TASK=daily_filings`.

**Read these first, in this order**

1. `docs/specs/read-api.md`
2. `src/marketlens/db/models/filing_section.py` (with `alembic/versions/0006_create_filing_sections.py`)
3. `src/marketlens/ingestion/sections.py`
4. `src/marketlens/workers/tasks.py`
5. `src/marketlens/api/deps.py`
6. `src/marketlens/api/pagination.py` (then `rate_limit.py`)
7. `src/marketlens/api/routers/filings.py`
8. `src/marketlens/api/routers/financials.py`

**To push after your review**

```bash
git push -u origin week-5a-read-api
```

```bash
gh pr create --base main --head week-5a-read-api --title "W5a: stored filing sections and the public read API" --body-file scratch/pr_body.md
```

```bash
gh pr merge week-5a-read-api --rebase --auto
```

### Where the plan stands

- **v0.2 is split in two (2026-12-20):** v0.2a "Data site, public", live by 2027-01-25: W5a (done), **W7b (next)**, W8a, W8b-1. v0.2b "Filing answers", before the midsems on 2027-03-03: W5, W6, W7, W8, W8b-2. Auth, API keys, watchlist and the MCP server come after that, then risk changes and the classifier. Order: TRD section 12; reasons: decision log.
- **Data in the database:** 50 companies; 1,593 10-K and 10-Q documents, all parsed into 3,915 sections; 5,267 8-Ks (listed, not downloaded); 721,276 XBRL facts; 26,345 `metrics_resolved` rows. 462 MB in all.
- **Item parser frozen** (Savya, 2026-10-08): no more parser changes. Coverage: 10-K 99.0%, 10-Q 98.0% (the only 10-Q miss is JPM, no MD&A title); now a SQL query (`read-api.md` 3.4). Known misses inside found sections: DE FY2022 to FY2025 Item 7 (cut at the MD&A's own forward-looking statements heading, about 30,000 characters short), INTC 10-Q I.2 (12 of 23 end early), MCD FY2023 Item 7 (+2,144). Details and scopes: archive.

## Done

- **W1 (PR #1):** uv, ruff, mypy, pre-commit; Docker and Compose (Postgres 16 with pgvector 0.8.6 and TimescaleDB 2.30.2, Redis); Settings; Alembic; `companies`; 50-company `universe.yaml`; CI.
- **W2 (PR #2):** EDGAR client (shared Redis token bucket, disk cache); company sync; `filings` table; discover found 6,676 filings; download fetched 1,541 documents with 0 failures and idempotent re-runs; Celery `io` worker and opt-in beat; 33 compressed parser fixtures; ADR-008.
- **W3:** Item parser (`docs/specs/item-parser.md`), 132 expected Item labels, per-Item status, coverage scripts, edgartools baseline, ADR-013; contents-page nesting tiebreaker; frozen 2026-10-08.
- **W3b / week 4:** XBRL facts (`docs/specs/xbrl-facts.md`): `financial_facts`, `metrics_resolved` (a table), `job_runs`, fiscal labels on `filings`, `concept_map.yaml` (18 metrics), stock splits (`config/splits.yaml`, migration `0005`), `POST /v1/admin/ingest` and the jobs endpoints behind a static admin token that fails closed.
- **W5a (branch `week-5a-read-api`, not merged yet):** stored sections (`filing_sections` with `section_kind`, `parse_status`, `item_statuses`, migration `0006`), the nightly `parse_sections` task on `worker-cpu`, the public read API (8 routes and `/ready`), Schemathesis contract tests and the OpenAPI snapshot.

## Open before deployment (must be done in W8b-1 at the latest)

- **Alert on failed `job_runs`** (and on `concept_choice_changed`). An unlisted stock split fails that company's facts job and stops its data until someone adds the split; nothing tells anyone yet.
- **Predecessor/successor CIK mapping**, and a check that flags any universe company with no new 10-Q or 10-K in 120 days (XOM reorganised under a new CIK; it was already replaced by MPC, so nothing is stale today).
- **Caddy must not route `/v1/admin/*`**; admin routes are off unless `ADMIN_TOKEN` is set (until W7c).
- **Trusted client address (W7b):** `client_ip` in `api/rate_limit.py` uses the socket address, so behind Caddy every visitor would share one bucket. Make it read the header Caddy sets, and only from Caddy.
- The CI runner is pinned to `ubuntu-24.04` (GitHub moves `ubuntu-latest` to Ubuntu 26 on 19 October 2026); upgrade deliberately.

## Rules the code now follows (keep them)

- Balance-sheet metrics have no stored Q4 row: the quarterly series serves the FY instant as Q4, with `served_from: "FY"`.
- Every `shares_outstanding` value is returned with its count date: `financial_facts.period_end` of the row's first source fact (the cover date for a cover count); the row's own `period_end` is the fiscal period end.
- 10-Q section codes are `I.2` and `II.1A`: retrieval filters (W5) use `section_kind`, never `item_code`.
- After a deliberate change to an endpoint: `make openapi`, and commit `tests/contract/openapi.json`.

## Known gaps in the data (full list with causes in the archive)

- Sum-to-year check fails for 13 company-years of 2,454 (mixed vintages after recasts at GE, MS, MCD, MPC, MRK, PM, BAC; rounded sources at CSCO). A later filing re-printing only some periods of a year is the main cause. The recast test (`RECAST_TOLERANCE` 5%) is a heuristic.
- Dividends per share: Visa FY2021 (0.32) is wrong and unchecked; the floor rule wrongly drops NEE FY2019 (1.25) and FY2020 (1.40); LLY and COP 2019 pass only because they are no longer checked.
- Rounded sources with no override possible: CSCO dividends paid, PG R&D, NVDA dividends paid (immaterial).
- Coverage per metric is complete (50 of 50) for revenue, net income, operating cash flow, total assets, equity and cash; the thinnest are R&D (29) and gross profit (24). `uv run python scripts/facts_coverage.py` lists who is missing.
- Not handled: co-registrant filings, predecessor CIKs, 10-K/A amendments (their facts are stored, the filings are not discovered); by-reference filers (RTX, VZ) have no MD&A until Exhibit 13 is fetched; 8-K use in v1 is an open PRD question (5,267 discovered, not downloaded).
- Rate limit is not proven across OS processes, and no real 403 or 429 has been seen.
- Follow-up, not built: let a series use two concepts where they agree within 0.5% on two shared periods, to win back rows lost to one concept per company.
- Company profiles: `sic`, `industry` and `exchange` are null for all 50 companies, because the company sync writes only name, sector and fiscal year end. The SEC submissions payload has SIC and exchange. W8a's company page will want them.

## Next prompt

```
Read CLAUDE.md and docs/STATUS.md first. W1 to W4 are merged; W5a (stored sections and the public
read API) is on week-5a-read-api and must be merged before this starts. The v0.2 launch was split
on 2026-12-20 (TRD section 12): the data site goes live by 2027-01-25 in the order W7b, W8a, W8b-1.
Next is W7b, the frontend setup. Read docs/adr/014-nextjs-frontend.md, docs/specs/read-api.md
sections 4 and 5, and tests/contract/openapi.json. Scope: the web/ scaffold (Next.js App Router,
TypeScript strict, Tailwind, shadcn/ui defaults), eslint, Vitest and one Playwright smoke test; types
generated from tests/contract/openapi.json with openapi-typescript, and a check that they are
current; the web Compose service and the web CI job; Caddy routes (/v1/* and /health to api, the rest
to web, never /v1/admin/*); client_ip trusting Caddy's forwarded address, and only Caddy's. One page
is enough: a list of companies from GET /v1/companies, to prove the whole path. The pages themselves
are W8a; deployment is W8b-1. Write the plan for W7b first and wait for my approval before any code.
Only the packages approved in ADR-014: ask for anything else. web/ talks only to /v1 and shares no
code with Python. Throwaway checks in scratch/<n>.py, no inline heredocs, no sed -i (the hook blocks
both). Use the Edit tool. Do not build ahead of W7b: no Ask, no auth, no chunks.
```
