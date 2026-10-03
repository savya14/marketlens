# MarketLens status

Where we are now. Read this first in every session; update it at the end of every step.

## Now

- **Week:** 2 finished and merged (PR #2); 3 not started (TRD section 12). **Branch:** `week-3-parser`, from the merged `main` (checked 2026-10-03).
- **Next step:** the Item parser spec and failing tests (`ingestion/parsers/` is empty; `items.py` is written by Savya).
- **Numbers:** 739 tests pass, coverage 99.7%, lint and mypy clean. ADRs 001, 002 and 008 are written; 013 (Item parser) is due in Week 3.

## Done

- **W1 (merged, PR #1):** uv, ruff, mypy and pre-commit scaffold; Docker and Compose with Postgres 16 (pgvector 0.8.6, TimescaleDB 2.30.2) and Redis; Settings and logging; Alembic; `companies` table; 50-company `universe.yaml`; CI.
- **W2 (merged, PR #2):** EDGAR client with a shared Redis token bucket and disk cache; company sync (50 companies, XOM replaced by MPC); `filings` table (migrations 0002, 0003); discover found 6,676 filings; download fetched 1,541 10-K and 10-Q documents (5.99 GB) with 0 failures and idempotent re-runs; Celery `io` worker and opt-in beat (profile `scheduler`); 30 compressed parser fixtures (7.04 MB, in git); ADR-008.

## Open decisions and known issues

- **8-K use in v1** is an open PRD question. 5,130 8-Ks are discovered but not downloaded; `--forms` enables them.
- **Fiscal year and period** are NULL until the W3 parse step reads the cover-page XBRL tags. Add a CHECK on `fiscal_period` once real values are known.
- **Rate limit** is not proven across OS processes, and no real 403 or 429 has been seen; those rules are a guess.
- **CI time** is 2m44s to 3m05s per run; the suite takes about 90 s locally.
- **Production volume:** Compose bind-mounts `./data/raw`; the production VM needs its own override (Linux user ids).
- **Beat gap:** with `acks_late`, a crashed worker's task is skipped until the next schedule because its lock is still held.
- **Not handled:** co-registrant filings, predecessor CIKs, 10-K/A amendments. No `job_runs` yet: failures are in `filings.error`.
- **redis is pinned** below 6.5 for kombu; lift when kombu supports redis 8.
- **Housekeeping:** the W1 and W2 boxes in TRD section 12 are not ticked.

## Week 3 hard cases (fixtures in `tests/fixtures/filings/`)

- **MS:** no Item headings in any year (3 mentions, no Item 1A). Hardest case for a heading-based parser.
- **INTC, GE, MCD:** cross-reference layout (MCD switched between FY2018 and FY2019).
- **VZ and RTX FY2018:** the smallest 10-Ks (0.64 and 0.57 MB), by reference to an annual report; RTX cites Exhibit 13.
- **SO:** one filing for several registrants.
- **MA:** names Items about 200 times inside its text.
- **BRK-B:** two eras of layout. **PM:** the "wrap" 10-K with an Item index and by-reference phrases.
- **JPM, BAC, WELL:** over 15 MB each. Target: Items 1A and 7 found in 95% of 10-Ks. Expected labels per fixture are not written yet.

## Next prompt

```
Week 3, step 1: the Item parser spec and failing tests (TRD section 12, W3). Read CLAUDE.md and
docs/STATUS.md first. I write ingestion/parsers/items.py myself, so do not implement it. Then:
1. Write the spec: public interface, output for 10-Ks and 10-Qs, behaviour on documents without
   Item headings (MS), cross-reference layouts (INTC, GE, MCD), by-reference 10-Ks (VZ, RTX FY2018)
   and multi-registrant filings (SO), and how the 95% coverage metric for Items 1A and 7 is counted.
2. Write expected Item labels for the 30 fixtures and failing tests that use the filing_documents fixture.
3. Say which parts you are unsure of. Plan first.
```
