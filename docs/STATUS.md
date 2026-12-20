# MarketLens status

Where we are now. Read this first in every session; update it at the end of every step. The long history (parser rounds, scores, W3b build notes, every known gap in full) is in `docs/status-archive.md`; read that only when a task needs it.

## Now

- **W5a is in progress** (2026-12-20) on branch `week-5a-read-api`, nothing pushed. Spec: `docs/specs/read-api.md`, steps S1 to S11. Done: S0 baseline, S1 spec, S2 schema (migration `0006`), S3 storage (`ingestion/sections.py`), S4 pipeline (the `parse_sections` task on the `cpu` queue, `worker-cpu`, `make parse-sections`), S5 backfill (numbers in the decision log), S6 API foundations, S7 company and filing endpoints, S8 financials endpoints, S9 contract tests and the OpenAPI snapshot. **Resume at S10** (measure p50 and p95 on the running stack, then S11, the documents).
- **Plan re-sequenced (2026-10-12):** the public launch comes right after the web Ask page; auth, API keys, watchlist and the MCP server come after launch; risk changes and the classifier come after those. The order is in TRD section 12 and the reasons in the decision log. A read-API unit, **W5a**, is new, and the public launch, **W8b**, absorbs the old W18.
- **Week 4 is done** (W3 follow-up and W3b); the branch `week-4-xbrl` and the pre-push fixes of 2026-10-09 are in `docs/status-archive.md` ("Now"). **Next: W5** (chunker with property tests, batch embedding job, `chunks` table with HNSW and full-text indexes, `section_kind`, dense and sparse search). Hybrid search is Savya's to write; Claude reviews it and suggests tests. After W5 comes W5a.
- **Numbers:** `make test` 2,184 passed, 1 strict xfail (DE FY2025 Item 7, a known miss); `make lint` clean; coverage 99.3%; mypy strict on `src/`. ADRs 001, 002, 008, 013 and 014 are written.
- **Data in the database:** 50 companies; 1,541 10-K and 10-Q documents (6 GB); 699,117 XBRL facts; 25,607 `metrics_resolved` rows (21,453 reported, 2,381 `fy_minus_9m`, 1,773 `ytd_difference`); 1,541 of 1,542 filings labelled with fiscal year and period; 10 values hand-checked against the printed statements.
- **Item parser frozen** (Savya, 2026-10-08): no more parser changes. Coverage: 10-K 99.0% (388 of 392; Item 1A 100%, Item 7 99.0%), 10-Q 98.0% (1,126 of 1,149; the only miss left is JPM, no MD&A title). Known misses: DE FY2022 to FY2025 Item 7 (cut at the MD&A's own forward-looking statements heading, about 30,000 characters short), INTC 10-Q I.2 (12 of 23 end early), MCD FY2023 Item 7 (+2,144). Clean held-out scores: fresh 3, 2 of 4; fresh 2 (scored once before its fix), 5 of 6. Details and scopes: archive.

## Done

- **W1 (PR #1):** uv, ruff, mypy, pre-commit; Docker and Compose (Postgres 16 with pgvector 0.8.6 and TimescaleDB 2.30.2, Redis); Settings; Alembic; `companies`; 50-company `universe.yaml`; CI.
- **W2 (PR #2):** EDGAR client (shared Redis token bucket, disk cache); company sync; `filings` table; discover found 6,676 filings; download fetched 1,541 documents with 0 failures and idempotent re-runs; Celery `io` worker and opt-in beat; 33 compressed parser fixtures; ADR-008.
- **W3:** Item parser (`docs/specs/item-parser.md`), 132 expected Item labels, per-Item status, coverage scripts, edgartools baseline, ADR-013; contents-page nesting tiebreaker; frozen 2026-10-08.
- **W3b / week 4:** XBRL facts (`docs/specs/xbrl-facts.md`): `financial_facts`, `metrics_resolved` (a table), `job_runs`, fiscal labels on `filings`, `concept_map.yaml` (18 metrics), stock splits (`config/splits.yaml`, migration `0005`), `POST /v1/admin/ingest` and the jobs endpoints behind a static admin token that fails closed.

## Open before deployment (must be done in W8b at the latest)

- **Alert on failed `job_runs`** (and on `concept_choice_changed`). An unlisted stock split fails that company's facts job and stops its data until someone adds the split; nothing tells anyone yet.
- **Predecessor/successor CIK mapping**, and a check that flags any universe company with no new 10-Q or 10-K in 120 days (XOM reorganised under a new CIK; it was already replaced by MPC, so nothing is stale today).
- **Caddy must not route `/v1/admin/*`**; admin routes are off unless `ADMIN_TOKEN` is set (until W7c).
- **Docker images are not rebuilt:** the running `api` and `worker-io` carry older code; `make up` rebuilds them. The CI runner is pinned to `ubuntu-24.04` (GitHub moves `ubuntu-latest` to Ubuntu 26 on 19 October 2026); upgrade deliberately.

## Requirements the API must meet (W5a)

- Balance-sheet metrics have no stored Q4 row: the quarterly series must serve the FY instant as Q4.
- Every `shares_outstanding` value is returned with its count date: `financial_facts.period_end` of the row's first source fact (the cover date for a cover count); the row's own `period_end` is the fiscal period end.
- 10-Q section codes are `I.2` and `II.1A`: retrieval filters use `section_kind`, never `item_code`.

## Known gaps in the data (full list with causes in the archive)

- Sum-to-year check fails for 13 company-years of 2,454 (mixed vintages after recasts at GE, MS, MCD, MPC, MRK, PM, BAC; rounded sources at CSCO). A later filing re-printing only some periods of a year is the main cause. The recast test (`RECAST_TOLERANCE` 5%) is a heuristic.
- Dividends per share: Visa FY2021 (0.32) is wrong and unchecked; the floor rule wrongly drops NEE FY2019 (1.25) and FY2020 (1.40); LLY and COP 2019 pass only because they are no longer checked.
- Rounded sources with no override possible: CSCO dividends paid, PG R&D, NVDA dividends paid (immaterial).
- Coverage per metric is complete (50 of 50) for revenue, net income, operating cash flow, total assets, equity and cash; the thinnest are R&D (29) and gross profit (24). `uv run python scripts/facts_coverage.py` lists who is missing.
- Not handled: co-registrant filings, predecessor CIKs, 10-K/A amendments (their facts are stored, the filings are not discovered); by-reference filers (RTX, VZ) have no MD&A until Exhibit 13 is fetched; 8-K use in v1 is an open PRD question (5,130 discovered, not downloaded).
- Rate limit is not proven across OS processes, and no real 403 or 429 has been seen.
- Follow-up, not built: let a series use two concepts where they agree within 0.5% on two shared periods, to win back rows lost to one concept per company.

## Next prompt

```
Read CLAUDE.md and docs/STATUS.md first. W1 to W4 are merged; the plan was re-sequenced on
2026-10-12 (TRD section 12: W5, then W5a read API, W6, W7, W7b, W8, W8b public launch).
Next is W5 (TRD section 12): the chunker with property tests, the batch embedding job, the chunks
table with HNSW and full-text indexes and the section_kind column (mapped from item_code, copied
onto chunks), dense and sparse search. Write the plan for W5 first and wait for my approval before
any code. retrieval/ hybrid search is mine to write (CLAUDE.md), so for that module only review
my code and suggest tests. hypothesis for the property tests is a new dependency: ask. Throwaway
checks in scratch/<n>.py, no inline heredocs, no sed -i (the hook blocks both). Use the Edit tool.
Do not build ahead of W5.
```
