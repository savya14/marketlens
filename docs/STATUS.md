# MarketLens status

Where we are now. Read this first in every session; update it at the end of every step. The long history (parser rounds, scores, W3b build notes, every known gap in full) is in `docs/status-archive.md`; read that only when a task needs it.

## Closed on 2026-12-26

**`v0.2.1` is the latest release, and no more features are planned** (Savya, 2026-12-25). Everything below was written before that. It explains the code; its
"Next prompt" sections and open steps are not a plan any more.

- **Released:** PR 22 (the new design with 50 companies) and PR 23 (the release build, and a pipeline section that the browser moves by itself).
- **Tested as a visitor gets it:** GitHub's release check passed on Linux. On a MacBook Air M4, `v0.2.0` was installed from GitHub (154 s) and updated to `v0.2.1`
  (135 s): the five counted tables kept their row counts, all 50 companies open, 34 of 34 browser tests pass, and the app is refused from the laptop's network address.
- **The public site** shows the new design and refreshes itself every day.
- **Known and left as it is:** when one task's process is killed and its worker lives on, the task is not repeated at once and its lock stays until it expires
  or the worker restarts.

## The project in short

For a session that knows nothing yet. Details are in the documents named here.

**What it is:** a research app for US stocks built on SEC filings. Every number and every passage links to the filing it came from. It never gives investment advice. The goal since 2026-12-20 is to match StocksBrew's features in seven stages (PRD 1, 4 and 8); what stays ours is proof: sources, and published quality numbers.

**How the parts fit:** SEC EDGAR → Celery workers (discover, download, parse, figures) → Postgres → FastAPI `/v1` → Next.js pages → Caddy, all in Docker Compose. Redis carries the queue, the locks and the SEC rate limit.

| Part | State | Read |
|---|---|---|
| Ingestion: filings, sections, XBRL figures for 50 companies | Built | `docs/specs/item-parser.md`, `xbrl-facts.md` |
| Public read API and its contract tests | Built | `docs/specs/read-api.md` |
| Website: dashboard, all filings, company, financials with charts, compare, filing viewer | Built; new design released as `v0.2.1` (`launch.md` 11.2) | `docs/specs/web-pages.md`, `web-design.md` |
| Install command, images for Intel and Apple Silicon, database file | Built, released as `v0.2.0` | `docs/specs/launch.md` 2 to 4 |
| Updates when the app opens, and the age of the data on every page | Built | `launch.md` 5 |
| Showcase site and its daily refresh | Built and public since 2026-12-23 with five companies: <https://savya14.github.io/marketlens/>; with all 50 since 2026-12-25 | `launch.md` 7.2 |
| Load test | Done: p95 22 ms (pages) and 16 ms (API) at 50 requests a second | `launch.md` 10.1 |
| Video, licence, a test of every release | Built (PR #20) | `launch.md` 11.1 |
| First release `v0.2.0` | Public, the latest release since 2026-12-25 | `launch.md` 11.1 |
| Search over filings, Ask with cited answers, evaluation | Not started (stage 2) | TRD 12, W5 to W8 |
| Accounts, prices, My stocks, Explore, calls, agents | Not started (stages 3 to 7) | PRD 8 |

**Decided, not to be opened again without Savya:** no server and no paid service; the item parser is frozen; Savya writes the hybrid search and the risk matcher, Claude only reviews them; the crash-recovery design in `scratch/` is not approved.

**Two copies on one computer, never mixed up:** the development copy is the Compose project `marketlens` (`make up`), with the real database in the volume `marketlens_pgdata`. An installed release is `marketlens-app`, with its own volumes and network range.

**A release:** a tag `v*` on `main` makes CI build and push the images; then `gh release create` with the six files named in `launch.md` 2. Savya runs every push, PR, merge, tag and release.

## Now

**The plan after v0.2 changed on 2026-12-20:** the goal is now to match StocksBrew's features in seven stages (PRD sections 4 and 8, TRD section 12, decision log). W8b-1, the launch, keeps its date, but since 2026-12-22 not its scope (below).

**There is no server (Savya, 2026-12-22).** The full app runs on the user's own computer in Docker, with a ready-made database, and a free showcase site on GitHub Pages has a video and three demos that refresh themselves. Do not ask for a VM, Azure, a paid domain or any paid service. Savya had decided this on 2026-12-20, it was not written down, and the launch plan of 2026-12-21 was wrongly built around an Azure VM; `docs/specs/launch.md` is rewritten and the decision log says what changed ("W8b-1: no server").

**W8b-1, the launch, is in progress**. The architecture is approved; each code step still needs its own short plan and a yes. Order of work: `launch.md` section 11. Steps 1 (these documents), 2 (the release files), 3 (the database file), 4 (the install command), 5 (updates when the app opens, PR #16) and 6 (does the SEC answer GitHub's machines, PR #17) are done and on `main`. The trial release `v0.2.0-rc.2` is out and installs; it does not have step 5.

**The answer of step 6: yes, 10 of 10 machines** (two runs by hand, 2026-12-23 06:24 and 06:27 UTC; nine on Azure, one on AWS, seven regions), and the logs show no address. So GitHub refreshes the demos, and a refused day tries one more machine (`launch.md` 7.1). Both runs were in the middle of the night in the US, about when the daily refresh will run (05:17 UTC). Savya wants to make one more run during the US working day; nothing waits for it.

**Step 7, the showcase site, is done and public (2026-12-23, PR #18):** <https://savya14.github.io/marketlens/>, on the plan approved that day (`launch.md` 7.2). `make showcase` restores the release's data into throwaway containers, asks the SEC for what is new of AAPL, AMZN, GOOGL, MSFT and NVDA, builds 25 pages with the components of `web/`, checks them and puts them into `dist/showcase/marketlens/`; with `ARGS=--no-update` it asks the SEC nothing. `showcase.yml` does the same every day and publishes from `main` only. **Checked on the laptop** with a stand-in for the SEC: one good run and five kinds of failure, each of which kept the old pages; every page in a browser, also at 375 pixels. 2,672 Python tests (1 strict xfail), 74 Vitest and 6 browser tests pass, coverage 99%. **Run on GitHub (2026-12-23, by hand on the branch):** green in 1 min 39 s; the SEC answered, there was no new filing, the same pages were built as on the laptop (compared by name), and the address is hidden in the log. **The live site, checked in a browser the same day:** 25 pages, no dead link, no error, also at 375 pixels. **Not checked:** a refresh started by the clock, the second start of a day, and a new filing on its way through.

**Still to come for step 7:** three days in a row on which the site refreshes itself (`launch.md` 12). **One is done:** 2026-12-24, started seven hours late by GitHub (12:23 UTC instead of 05:17); the second start of that day stopped early, as it should. Runs by hand do not count.

**Step 8, the load test, is done (2026-12-23):** `make load-test` (`load/locustfile.py`), on the plan approved that day. **At 50 requests a second the p95 is 22 ms for the pages and 16 ms for the API; the target is 200 ms** (MacBook Air M4, Locust on the same machine, no network in between). None of 102,427 answers failed. The one fix is the setting `API_PROCESSES`, 1 by default: a second process only helps far above the target, and how much was not stable, so "from 200 to 8 ms" must not be quoted. Table and conditions: `launch.md` 10.1. Checked on the laptop: 2,696 Python tests pass (1 strict xfail), coverage 99%, 74 web unit tests, lint. The browser tests were not run again, because nothing in `web/` changed; CI runs them.

**Step 9, the last one of W8b-1, is in progress:** the video and the first release `v0.2.0`, on the plan approved on 2026-12-23 (`launch.md` 11.1). **Its first PR is merged** (PR #20): the MIT licence, the video of the full app on the showcase's start page (57 s, 3.4 MB, made by a script), an install command that wraps, `release-check.yml`, which installs every published release on a clean Linux machine, and the version 0.2.0. Checked on the laptop: the start page at three widths in Chrome with the video playing, all 25 pages without a dead link, the steps of `release-check.yml` on the public `v0.2.0-rc.2`; 2,703 Python tests (1 strict xfail), coverage 99%, 76 Vitest, lint. **On GitHub (2026-12-23):** `release-check.yml` is green on `v0.2.0-rc.2`, installed on clean Linux amd64 in 69 s, and the video plays on the live site. **Rows 2 to 6 of the second table in 11.1 are done (2026-12-25):** the real update, the database file, the tag, the pre-release `v0.2.0`, and its test: installed from GitHub on the laptop (200 s, 152 of 152 pages, 9 of 9 browser tests) and on Linux amd64 (72 s, 9 of 9). **Row 7 is done too:** it is the latest release. **Next is row 8,** the second PR, which moves the showcase to `v0.2.0`; it is ready on the branch `week-8b1-v0.2.0`, and Savya pushes and merges it. Checked: 2,703 Python tests (1 strict xfail), coverage 99%, 76 Vitest, lint, and the start page in Chrome at three widths. **Not checked:** the update inside an installed `v0.2.0` with a real address for the SEC. Step 8 is merged (PR #19).

**Step 2, checked on the laptop** with both images built for arm64, as a throwaway project with test data: the site is healthy without an SEC address, refused from the laptop's network address, all 8 browser tests pass; with `updates` and no address only `worker-io` fails; with an address both workers run and share documents in the volume. 2,515 tests pass, coverage 99%. The CI jobs `build` and `release-images` ran on GitHub with `v0.2.0-rc.2`.

**Step 3, checked on the laptop:** `make release-database` made a trial file from the real database (52.8 MB, 758,447 rows, 62 s), wrote nothing to it, and `make restore-check` passes. The release of step 2 ran on that file as a throwaway project: all 152 pages tried answer 200 (every company, its financials, its newest report) and all 8 browser tests pass. 2,534 tests pass, coverage 99%. The trial file is in `dist/`, not in Git; it is attached to `v0.2.0-rc.2`. **Not checked:** the file on an amd64 computer.

**Step 4, checked on the laptop** with local images and the trial file: the installer was killed during the restore and finished when run again (25 s without downloads); a third run changed nothing; an update kept a changed row and took a new Caddyfile; it also runs in Debian (arm64). The steps of the CI job `install` ran here in a copy of the project. 2,564 tests pass, coverage 99%. The CI job `install` passed on GitHub's amd64 machine (2026-12-23).

**The trial release `v0.2.0-rc.2`, checked on the laptop (2026-12-23):** its public install command, with both of our images and all files from GitHub: 324 s, all rows, 152 of 152 pages answer 200, all 8 browser tests pass, refused from the laptop's network address; run again it changes nothing; stop, start and delete work. One of the four addresses of GitHub's download server does not answer from the laptop's network, which cost 30 s a file; with a limit on connecting the same install took 123 s, and a second run 6 s instead of 157. That change is in the next release, not in `v0.2.0-rc.2`. **Not checked:** the released images on an amd64 computer (CI started each once), a first install without Postgres, Redis and Caddy already there, and an update from one published release to another.

**Step 5, checked on the laptop (2026-12-23)** with a stand-in for the SEC, on throwaway copies of the release: the site is up after 20 s and a made-up new filing is on its page after 150 s; opened again it asks for nothing; closed or killed during an update, it finishes the update when opened again; offline it says that the update did not finish. The table is in `launch.md` 5.5. 2,611 Python tests pass (1 strict xfail), coverage 99%; 67 Vitest and 9 browser tests pass. **Run against the live SEC (2026-12-23, started by Savya on the development copy):** `make run-task TASK=update_if_due` took about 90 s, and every step succeeded. The SEC's lists of all 50 companies had one new filing that we track, an 8-K of DE, and it is in the database. **Not checked:** a new 10-K or 10-Q on the way through the live chain; there was none that day.

**Step 6, checked on the laptop (2026-12-23):** the steps of `showcase.yml` on clean Linux with a stand-in for the SEC, in five situations (`launch.md` 7.1). 2,635 Python tests pass (1 strict xfail), coverage 99%. On GitHub it ran the same way (above).

What the old plan built, and what became of it:

| Built | Now |
|---|---|
| `alembic/` in the `api` image; the CI `build` job on a `v*` tag; `docker-compose.prod.yml` | Kept, and changed for a user's computer in step 2 |
| Security headers in the Caddyfile | Kept. Its HTTPS part is not used |
| `make restore-check`; the dump in `ops/backup.sh` | Kept for the release's database file, changed in step 3 |
| A 404 answered to `web` is not counted; `workers/operator_alerts.py` | Kept |
| `ops/deploy.sh`, `ops/systemd/`; the Azure upload in `ops/backup.sh` | Deleted in steps 2 and 3 |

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

- **v0.2 is split in two (2026-12-20):** v0.2a "Data site", released by 2027-01-25: W5a, W7b and W8a (done), **W8b-1 (in progress)**. v0.2b "Filing answers", before the midsems on 2027-03-03: W5, W6, W7, W8, W8b-2. These are stages 1 and 2. Stage 3 (v0.3), before the campus drive in July 2027: prices and the stock page (W13a, W21), risk changes (W9, W10), about 500 companies (W20), the full eval (W19). After that: My stocks (4), Explore (5), calls and agents (6), the whole market and paid plans (7). The classifier is a side track. Order: TRD section 12; reasons: decision log.
- **Data in the database:** 50 companies; 1,593 10-K and 10-Q documents, all parsed into 3,915 sections; 5,268 8-Ks (listed, not downloaded); 721,276 XBRL facts; 26,345 `metrics_resolved` rows. 462 MB in all.
- **Item parser frozen** (Savya, 2026-10-08): no more parser changes. Coverage: 10-K 99.0%, 10-Q 98.0% (the only 10-Q miss is JPM, no MD&A title); now a SQL query (`read-api.md` 3.4). Known misses inside found sections: DE FY2022 to FY2026 Item 7 (cut at the MD&A's own forward-looking statements heading, about 30,000 characters short), INTC 10-Q I.2 (12 of 23 end early), MCD FY2023 Item 7 (+2,144). Details and scopes: archive.

## Done

- **W1 (PR #1):** uv, ruff, mypy, pre-commit; Docker and Compose (Postgres 16 with pgvector 0.8.6 and TimescaleDB 2.30.2, Redis); Settings; Alembic; `companies`; 50-company `universe.yaml`; CI.
- **W2 (PR #2):** EDGAR client (shared Redis token bucket, disk cache); company sync; `filings` table; discover found 6,676 filings; download fetched 1,541 documents with 0 failures and idempotent re-runs; Celery `io` worker and opt-in beat; 33 compressed parser fixtures; ADR-008.
- **W3:** Item parser (`docs/specs/item-parser.md`), 132 expected Item labels, per-Item status, coverage scripts, edgartools baseline, ADR-013; contents-page nesting tiebreaker; frozen 2026-10-08.
- **W3b / week 4:** XBRL facts (`docs/specs/xbrl-facts.md`): `financial_facts`, `metrics_resolved` (a table), `job_runs`, fiscal labels on `filings`, `concept_map.yaml` (18 metrics), stock splits (`config/splits.yaml`, migration `0005`), `POST /v1/admin/ingest` and the jobs endpoints behind a static admin token that fails closed.
- **W5a (PR #8):** stored sections (`filing_sections` with `section_kind`, `parse_status`, `item_statuses`, migration `0006`), the nightly `parse_sections` task on `worker-cpu`, the public read API (8 routes and `/ready`), Schemathesis contract tests and the OpenAPI snapshot.
- **W7b (PR #10):** the `web/` app with types generated from the OpenAPI snapshot, one companies page, its image and Compose service, Caddy in front, the client address trusted from Caddy only, a Playwright smoke test and the `web` CI job.

- **W8a (PR #11):** the data site's pages: landing with company search, company page, financials, compare and the filing viewer; paragraph starts (migration `0007`), `sic`, `industry` and `exchange`, and a rate limit of its own for `web`.

## Open after the first release

- **The numbers and the release on the showcase's start page are written by hand:** `MEASURED` in `web/showcase/app/page.tsx` and `RELEASE` in `scripts/showcase.py`. For a real release the page shows the short install command by itself.
- **The SEC was asked from GitHub's machines at night in the US only** (10 of 10 answered). A run during the US working day is still to come; since step 7 a run by hand asks from one machine, as part of a whole refresh.
- **A job whose process is killed while its worker lives stays `running`, and no alert sees it.** For a facts job it also blocks the company, until the app is opened again: since step 5 a starting worker closes such rows. Proposed, small: `alert_jobs` also reports jobs that run for more than a day. The full crash-recovery design (`scratch/crash_ownership_design.md`, revision 9; tests of an earlier version in `scratch/crash_design.md`) is not approved and not part of this launch; recommended: a much smaller version.
- **No new 10-K or 10-Q has come through the update chain from the live SEC yet** (on 2026-12-23 and 2026-12-25 there was none; the stand-in had one). When one comes, look at it on its page.
- **Offline, the page says "Updating now…" for about four minutes** before it says that the update did not finish: discover is retried first.
- **120 days gives about three false alerts a year** (COST nearly every October; the longest gap since 2019 is 132 days). Proposed: 135. The predecessor/successor CIK mapping moved to W20 (decision log, "W8b-1").
- **`v0.2.0-rc.2` is a trial**, a pre-release that the normal install command does not find; install it with `MARKETLENS_RELEASE=v0.2.0-rc.2`. The tag `v0.2.0-rc.1` made no release. Both GHCR packages are public.
- The CI runner is pinned to `ubuntu-24.04` (GitHub moves `ubuntu-latest` to Ubuntu 26 on 19 October 2026); upgrade deliberately.

## Rules the code now follows (keep them)

- Balance-sheet metrics have no stored Q4 row: the quarterly series serves the FY instant as Q4, with `served_from: "FY"`.
- Every `shares_outstanding` value is returned with its count date: `financial_facts.period_end` of the row's first source fact (the cover date for a cover count); the row's own `period_end` is the fiscal period end.
- 10-Q section codes are `I.2` and `II.1A`: retrieval filters (W5) use `section_kind`, never `item_code`.
- After a deliberate change to an endpoint: `make openapi`, then `make web-types`, and commit `tests/contract/openapi.json` and `web/lib/api/schema.d.ts`.
- `X-Forwarded-For` is believed from Caddy's fixed address only, and Caddy never routes `/v1/admin/*` (the smoke test checks the second).
- The `web` server asks the API only for URLs from a fixed set (`web/lib/api/server.ts`); what a visitor's input decides is fetched by the browser (`browser.ts`).
- `scripts/showcase.py` changes data, so its addresses come only from the containers it starts, never from `.env`. In `showcase.yml` only the step "Make the data" gets the secret, and no npm package is installed before it (tests hold both).
- Financial values stay strings in `web/`: `Intl.NumberFormat` formats them exactly. Table columns are matched by fiscal year and period, never by position.

## Known gaps in the data (full list with causes in the archive)

- Sum-to-year check fails for 13 company-years of 2,454 (mixed vintages after recasts at GE, MS, MCD, MPC, MRK, PM, BAC; rounded sources at CSCO). A later filing re-printing only some periods of a year is the main cause. The recast test (`RECAST_TOLERANCE` 5%) is a heuristic.
- Dividends per share: Visa FY2021 (0.32) is wrong and unchecked; the floor rule wrongly drops NEE FY2019 (1.25) and FY2020 (1.40); LLY and COP 2019 pass only because they are no longer checked.
- Sections: management's discussion ends too early in Deere's 10-Ks for FY2022 to FY2026 (the last one found on 2026-12-23), and it is missing in all 24 10-Qs of JPM, which have no such title. The item parser is frozen.
- Rounded sources with no override possible: CSCO dividends paid, PG R&D, NVDA dividends paid (immaterial).
- Coverage per metric is complete (50 of 50) for revenue, net income, operating cash flow, total assets, equity and cash; the thinnest are R&D (29) and gross profit (24). `uv run python scripts/facts_coverage.py` lists who is missing.
- Not handled: co-registrant filings, predecessor CIKs, 10-K/A amendments (their facts are stored, the filings are not discovered); by-reference filers (RTX, VZ) have no MD&A until Exhibit 13 is fetched; 8-K use in v1 is an open PRD question (5,267 discovered, not downloaded).
- Rate limit is not proven across OS processes, and no real 403 or 429 has been seen.
- Follow-up, not built: let a series use two concepts where they agree within 0.5% on two shared periods, to win back rows lost to one concept per company.
- The filing viewer shows plain text: tables keep one line per row but lose their columns, some headings of several cells break, and page numbers and "Table of Contents" lines stay in the text. The page links to the original.
- The SEC's industry names can be dated (Netflix is "Services-Video Tape Rental"), so the page says "SEC industry" and shows our sector first.
- Not built, left out of W8a on purpose: margins, growth and free cash flow (FR-4.2, a later step in the API).

## Next prompt

```
Read CLAUDE.md and docs/STATUS.md first; its section "The project in short" is the whole project on one page.
Then read docs/specs/launch.md: all of section 7, and sections 11 to 13. W8b-1, the launch, is in progress.
Steps 1 to 8 and the trial release v0.2.0-rc.2 are done and on main. The showcase site is public: https://savya14.github.io/marketlens/
Read every run of showcase.yml since 2026-12-23 07:17 UTC (`gh run list --workflow showcase.yml`): on how many days in a row has the
site refreshed itself by the clock (runs by hand do not count), did the second start of a day stop early, and did a new filing come
through? If a run failed, find the cause first. Check the live site with `node scratch/step7/live.mjs scratch/step7/shots-live`. Add
the results to launch.md 7.2, and to 7.1 if a run was made during the US working day (8 pm to 2 am India time).
We are at the end of step 9: v0.2.0 is the latest release. Check on GitHub whether the second PR (branch week-8b1-v0.2.0) is merged; if
not, give me the commands one at a time. If it is, check that the live start page shows the short install command, and tell me what of
launch.md section 12 is still open. The film of the app is made in scratch/step9/ (`film2.mjs` takes the pictures,
`encode.swift` makes the video; `scratch/step8/stack.sh up` starts the copy it films); `start.mjs` there checks the start page.
There is NO server and no paid service. Never ask me for a VM, Azure or a domain.
README.md has my uncommitted rewrite: leave it alone, and never add it to a commit.
One logical step per commit, single-line messages. Never push, open a PR or create a tag: give me the commands, one per block.
Never ask for a secret in chat, and never print or read out the contact address in .env. No SEC requests in tests,
and the real database (volume marketlens_pgdata) is only ever read. Throwaway checks in scratch/<n>.py, no inline
heredocs, no sed -i. Do not build ahead of W8b-1: no Ask, no auth, no chunking, no prices, no crash recovery, no
CIK mapping.
```

## The new design and the 50 companies (branch `web-redesign`, 2026-12-24)

**Built and checked, not pushed.** On Savya's three prompts: the redesign of 2026-12-23, its rebuild with the structure and the motion of <https://tessera.atharv.site/>, and "from a
good-looking demo to a real product". Step 9 is done (`v0.2.0` is the latest release, PR #21 is merged), and `main` is merged into the branch since 2026-12-25.

**What the public site is now:** all 50 companies (it had five), each with 18 metrics by year and by quarter and its newest 10-K and 10-Q; a dashboard; a list of all companies; a search that knows "Google", "BofA" and
typing errors; pages about the metrics, how it is built, and who made it.

| What | Where |
|---|---|
| The design and the motion: colours, fonts, the receipt of every number, charts, page changes | `web/app/globals.css`, `web/components/`, `web/lib/`; the rules are in `docs/specs/web-design.md` 1 to 9 |
| The app: `/` is a dashboard; a company has two sentences, years and quarters, CSV | `web/app/`; `web-design.md` 10, `docs/specs/web-pages.md` 6 |
| The public site | `web/showcase/`; `web-design.md` 11 to 15, `docs/specs/launch.md` 7.2 |
| Names that people use, and well-known companies that we do not have | `web/lib/company-names.ts`, `web/lib/companies-not-covered.ts` |
| The data of all 50, a company that fails, the check of the pages | `scripts/showcase.py`; `launch.md` 7.2 |

**Checked on the laptop, 2026-12-24:** 2,729 Python tests (1 strict xfail), coverage 99%; 431 unit tests of the pages; 103 browser tests: 34 of the app and 69 of the public site (`npm run e2e:showcase`). The 34
ran behind Caddy on the production build with the small test data of CI; two of them need Caddy ("every kind of answer carries the security headers" and "one origin serves the site and the API, and never
the admin routes"). `make showcase ARGS=--no-update` makes 484 pages, 261 MB, in 35 s and finds nothing wrong. Every page of the sitemap was opened in a browser: no error, no request to another site.
A separate agent, which had not seen the work, tested the finished site: 17 findings, no wrong number. All are fixed.
Choices, measured values and what was found: `docs/decision-log.md`, "The redesign", "The rebuild", "The product" and "What the site says about itself".

**Checked again after `main` was merged in, 2026-12-25:** 2,728 Python tests (1 strict xfail), coverage 99%, 431 unit tests, lint, 34 browser tests of the app and 69 of the public site.
`make showcase ARGS=--no-update` on the files of `v0.2.0`: 485 pages, 234 MB, 46 s; no page names the trial release. All 482 pages of the sitemap opened in a browser, phone and desk in
turn: no problem. Compared with `v0.2.0` nothing changes in `src/`, the migrations, the Compose files or the install command: `v0.2.1` is a release of `web/` only.

**First run of `showcase.yml` with 50 companies, 2026-12-25** (by hand on the branch, run 51697302988): **failed at the check of the pages**, which published nothing. The data was fine: 50 of 50
companies refreshed in 5 min 10 s, about 255 requests to the SEC (counted from the log), no new filing; the whole run took 6 min 23 s of its 20. The fault: `data/` in `.gitignore` also hid
`web/showcase/app/data/[file]/route.ts`, which makes the data files, so it was never committed and existed only on the laptop. Now only `/data/` at the top is ignored and the file is
in git. A fresh clone with this fix builds 485 pages and 50 data files, the same as here (52 s).
**The second run, with the fix, is green** (2026-12-25, run 51700778430): 5 min 6 s in all, 4 min 3 s of it for the data; 50 of 50 companies refreshed, about 255 requests, no new filing;
the site is 56 MB packed. It published nothing, as planned on a branch.

**Not checked:** a real iPhone, a screen reader, GitHub Pages itself with the new design, and Safari's and Firefox's page changes.

**Companies with gaps in our data,** found by comparing all 50 data files with the lists in the archive. The pages say so in one quiet row for each metric.

| Gap | Companies |
|---|---|
| No operating income | BAC, BRK-B, COP, CVX, GE, GS, JNJ, JPM, LLY, MRK, MS, NEM, WELL; ETN and TJX only until 2019 |
| No capex | BAC, JPM, MS, NEE, WELL; COP only until 2022; LLY only in quarters until 2022 |
| No management's discussion in the newest 10-Q | JPM: its quarterly reports have no title for it |
| Many metrics missing | BRK-B (10 of 18), V (7), JPM (6), GS and MS (5) |
| Quarters end with Q1 2026, although the report of Sep 30, 2026 is there | NEE, SO |

**To know before the merge**

0. **`v0.2.1` is prepared:** the version is set, all tests pass, and the update from `v0.2.0` was rehearsed (`launch.md` 11.2, with the order of the day).
1. **A release with the new design must follow at once.** The start page shows the new app, and its command installs the published release. As long as that is
   `v0.2.0`, people would see the new design and install the old one. The site refreshes itself at 05:17 UTC (10:47 am India time) from `main`.
2. **The numbers about the engineering** are in `web/showcase/lib/measured.ts`, the number of tests too (`TESTS`). After `v0.2.1` is installed and opened, `OPENED` there gets its number and day.
3. **What is known to be wrong is said at its place:** `DOUBTFUL` in `web/lib/receipt.ts` (Visa's dividend of fiscal 2021), `cutShort` in `web/lib/items.ts` (Deere's Item 7) and
   `KNOWN` there (JPMorgan's quarterly reports). When one of them is fixed, its note goes too. The four cases of "What we refuse to show" and their counts are in `web/showcase/lib/refused.ts`.
4. **A new company in `config/universe.yaml`** needs its name in `web/lib/company-names.ts`, and must leave `companies-not-covered.ts` if it is there. Tests say so.
5. **Your own words on `/about`:** the place is marked in `web/showcase/app/(pages)/about/page.tsx` ("SAVYA: YOUR OWN WORDS GO HERE"). Nothing is shown there until you fill it.
6. **The browser tests of the public site are not in a workflow yet.** Their place is `showcase.yml`, after the check of the pages; the decision log says why they wait.

**Sector pages (2026-12-24):** `/sectors/[sector]` on the public site, 11 pages (`web-pages.md`, `lib/sectors.ts`, `lib/sector-page.ts`, `components/sector-stage.tsx`). Open: Broadcom's net income is missing for FY2025 and FY2026 in the data.

### Next prompt for the new design

```
Read CLAUDE.md, then "The new design and the 50 companies" at the end of docs/STATUS.md and "The product" in docs/decision-log.md on the branch
`web-redesign` (or on `main`, if it is merged), and docs/specs/launch.md 11.2, the release v0.2.1. Look on GitHub which rows of its table are done
(PR, tag, CI, release, release-check.yml, showcase.yml) and tell me. Then go on with the next row. Rows 2 to 7 belong to one day, after that day's refresh of the
site: if the PR is merged and the release is not the latest one yet, that comes first. The texts of the PR and of the release are in scratch/v021/ of the main folder.
After row 7: write the results into launch.md 11.2 and STATUS.md, set OPENED in web/showcase/lib/measured.ts to v0.2.1 and its day, and RELEASE in
scripts/showcase.py to v0.2.1, as one small PR.
Never push, open a PR or create a tag: give me the commands, one per block. No new npm package. README.md in the main folder is mine: leave it alone.
```
