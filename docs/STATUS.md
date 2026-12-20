# MarketLens status

Where we are now. Read this first in every session; update it at the end of every step. The long history (parser rounds, scores, W3b build notes, every known gap in full) is in `docs/status-archive.md`; read that only when a task needs it.

## Now

**W7b (frontend setup) is done** (2026-12-20) on branch `week-7b-frontend`, not pushed, waiting for Savya's review. Design: `docs/specs/web-setup.md`; decisions: `docs/decision-log.md`, "W7b". W5a is merged (PR 8); its full report is in the archive.

**What was built**

| Step | What | Commit |
|---|---|---|
| 1 | Spec and decisions | `d7e6314` |
| 2 | `client_ip` reads `X-Forwarded-For` only from an address in `TRUSTED_PROXY_IPS`; Uvicorn with `--no-proxy-headers` | `1404e70` |
| 3 | `src/marketlens/ui/` removed; `web/` scaffold: Next.js 16, strict TypeScript, Tailwind 4, the shadcn/ui table and theme | `2e6c7e4`, `c81073c` |
| 4 | `web/lib/api/schema.d.ts` from the OpenAPI snapshot, `make web-types`, `npm run types:check` | `98fef8f` |
| 5 | Companies page, typed `apiGet`, error page, 8 Vitest tests | `d7c1c01` |
| 6 | `web` image and Compose service on the `edge` network | `16addc6` |
| 7 | Caddy on `http://localhost:8080` (`make site-up`, `make site-down`) | `dca43c8` |
| 8 | Playwright smoke test, `tests/seed_compose.py`, the `web` CI job | `5ecae0c` |
| 9 | TRD, ADR-014, specs, this file | the last `docs:` commit |

**Checked**

- `make test`: 2,435 passed, 1 strict xfail (DE FY2025 Item 7, a known miss), coverage 99.6%. `make lint`, eslint, typecheck, Vitest and `types:check` are clean.
- The `web` CI job's steps, rehearsed from a clean clone with `.env.example` and empty volumes: passed. With the admin rule removed from the Caddyfile the smoke test fails (503 instead of 404). The job has not run on GitHub yet.
- 20 spellings of the admin path through Caddy (`%61dmin`, `%2F`, `//`, `..`, upper case): none reaches the API's admin routes.
- A forged `X-Forwarded-For` never changes the bucket, through Caddy or straight to the API.
- The page makes one API call per five minutes however often it is viewed. With the API down it still serves from its cache; with an empty cache it shows the error page with a 500, without the cause.
- Memory of the `web` container on the laptop: 43 MiB after a start, 342 MiB after 2,000 page views (20 at a time, 4.6 s). Image 436 MB. Caddy: 14 MiB.

**For you to decide or do**

1. **Before W8a: the API's rate limit and server-rendered pages.** All calls from the `web` container share one bucket of 120 a minute. One cached page is fine; a crawler on the filing viewer is not. Choices are in the W8a prompt below.
2. **After the CI job has run once:** add `web` to the required checks of the `protect main` ruleset (today `lint` and `test`).
3. **Your README rewrite** is still uncommitted and untouched; neither version mentions `web/` or `make site-up` yet.
4. **ESLint 9 is no longer supported upstream** (npm says so on install), but the plugins in `eslint-config-next` 16.5.3 do not accept ESLint 10. Upgrade when they do. Node 22 ends in April 2027.
5. Still open from W5a: the local branch `week-5-chunking` (take its W5 plan text, then delete it), and the nightly chain has not run against the live SEC with its third step (`make run-task TASK=daily_filings`).

**Read these first, in this order:** `docs/specs/web-setup.md`, `ops/caddy/Caddyfile`, `client_ip` in `src/marketlens/api/rate_limit.py`, the `edge` network in `docker-compose.yml`, `web/lib/api/client.ts`, `web/app/page.tsx`, `web/tests/e2e/smoke.spec.ts`, the `web` job in `.github/workflows/ci.yml`.

### Where the plan stands

- **v0.2 is split in two (2026-12-20):** v0.2a "Data site, public", live by 2027-01-25: W5a and W7b (done), **W8a (next)**, W8b-1. v0.2b "Filing answers", before the midsems on 2027-03-03: W5, W6, W7, W8, W8b-2. Auth, API keys, watchlist and the MCP server come after that, then risk changes and the classifier. Order: TRD section 12; reasons: decision log.
- **Data in the database:** 50 companies; 1,593 10-K and 10-Q documents, all parsed into 3,915 sections; 5,267 8-Ks (listed, not downloaded); 721,276 XBRL facts; 26,345 `metrics_resolved` rows. 462 MB in all.
- **Item parser frozen** (Savya, 2026-10-08): no more parser changes. Coverage: 10-K 99.0%, 10-Q 98.0% (the only 10-Q miss is JPM, no MD&A title); now a SQL query (`read-api.md` 3.4). Known misses inside found sections: DE FY2022 to FY2025 Item 7 (cut at the MD&A's own forward-looking statements heading, about 30,000 characters short), INTC 10-Q I.2 (12 of 23 end early), MCD FY2023 Item 7 (+2,144). Details and scopes: archive.

## Done

- **W1 (PR #1):** uv, ruff, mypy, pre-commit; Docker and Compose (Postgres 16 with pgvector 0.8.6 and TimescaleDB 2.30.2, Redis); Settings; Alembic; `companies`; 50-company `universe.yaml`; CI.
- **W2 (PR #2):** EDGAR client (shared Redis token bucket, disk cache); company sync; `filings` table; discover found 6,676 filings; download fetched 1,541 documents with 0 failures and idempotent re-runs; Celery `io` worker and opt-in beat; 33 compressed parser fixtures; ADR-008.
- **W3:** Item parser (`docs/specs/item-parser.md`), 132 expected Item labels, per-Item status, coverage scripts, edgartools baseline, ADR-013; contents-page nesting tiebreaker; frozen 2026-10-08.
- **W3b / week 4:** XBRL facts (`docs/specs/xbrl-facts.md`): `financial_facts`, `metrics_resolved` (a table), `job_runs`, fiscal labels on `filings`, `concept_map.yaml` (18 metrics), stock splits (`config/splits.yaml`, migration `0005`), `POST /v1/admin/ingest` and the jobs endpoints behind a static admin token that fails closed.
- **W5a (PR #8):** stored sections (`filing_sections` with `section_kind`, `parse_status`, `item_statuses`, migration `0006`), the nightly `parse_sections` task on `worker-cpu`, the public read API (8 routes and `/ready`), Schemathesis contract tests and the OpenAPI snapshot.
- **W7b (branch `week-7b-frontend`, not merged yet):** the `web/` app with types generated from the OpenAPI snapshot, one companies page, its image and Compose service, Caddy in front, the client address trusted from Caddy only, a Playwright smoke test and the `web` CI job.

## Open before deployment (must be done in W8b-1 at the latest)

- **Alert on failed `job_runs`** (and on `concept_choice_changed`). An unlisted stock split fails that company's facts job and stops its data until someone adds the split; nothing tells anyone yet.
- **Predecessor/successor CIK mapping**, and a check that flags any universe company with no new 10-Q or 10-K in 120 days (XOM reorganised under a new CIK; it was already replaced by MPC, so nothing is stale today).
- **On the VM, check that Caddy sees visitors' real addresses.** On the laptop Docker Desktop hides them: everything from the host arrives as the network's gateway, so all of it shares one bucket. Linux normally keeps the address for IPv4; IPv6 can differ.
- **HTTPS and security headers** in the Caddyfile, and a memory limit for `web` after measuring it on the VM.
- The CI runner is pinned to `ubuntu-24.04` (GitHub moves `ubuntu-latest` to Ubuntu 26 on 19 October 2026); upgrade deliberately.

## Rules the code now follows (keep them)

- Balance-sheet metrics have no stored Q4 row: the quarterly series serves the FY instant as Q4, with `served_from: "FY"`.
- Every `shares_outstanding` value is returned with its count date: `financial_facts.period_end` of the row's first source fact (the cover date for a cover count); the row's own `period_end` is the fiscal period end.
- 10-Q section codes are `I.2` and `II.1A`: retrieval filters (W5) use `section_kind`, never `item_code`.
- After a deliberate change to an endpoint: `make openapi`, then `make web-types`, and commit `tests/contract/openapi.json` and `web/lib/api/schema.d.ts`.
- `X-Forwarded-For` is believed from Caddy's fixed address only, and Caddy never routes `/v1/admin/*` (the smoke test checks the second).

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
Read CLAUDE.md and docs/STATUS.md first. W1 to W5a are merged; W7b (frontend setup) is on
week-7b-frontend and must be merged before this starts. The data site goes live by 2027-01-25: next
is W8a, the pages, then W8b-1, the deployment. Read docs/specs/web-setup.md, docs/specs/read-api.md
sections 4 and 5, the PRD's "Screens" and TRD section 12. Scope: the landing page with company search
and the latest filings; the company page with key financials; the financials table and compare; the
filing viewer with windowed text. Everything is public and anonymous. Write the plan first and wait
for my approval before any code. It must settle three things: (1) the rate limit for server-rendered
pages, because all calls from the web container share one bucket of 120 a minute: for example a
larger bucket of its own for that container, or letting the browser fetch the section text through
Caddy, where each visitor has their own; trusting a header from web is out unless I say otherwise;
(2) how local development reaches /v1 from the browser (through Caddy on 8080, or ALLOWED_ORIGINS);
(3) filling sic, industry and exchange, which are null for all 50 companies. A chart library and any
other package need my yes first; the shadcn CLI adds packages that are not approved (cn, shadcn,
tw-animate-css), so copy components in by hand. Values are decimal strings: never parse them to a
float for display. web/ talks only to /v1. Throwaway checks in scratch/<n>.py, no inline heredocs, no
sed -i. Use the Edit tool. Do not build ahead of W8a: no Ask, no auth, no deployment.
```
