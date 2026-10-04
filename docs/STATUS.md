# MarketLens status

Where we are now. Read this first in every session; update it at the end of every step.

## Now

- **Week:** 3 of 19 (TRD section 12), step 1 and its follow-ups done. **Branch:** `week-3-parser`, from the merged `main` (PR #2 merged).
- **Pending before `items.py`** (approved 2026-10-05):
  1. **Index check: done** (2026-10-05). 9 of the 11 GE, INTC and MCD labels agree with the filer's index to the page; INTC 7 (takes in Intel's 7A page 33) and MCD 7 (index span 3-33) are kept, with notes. GE FY2022 Item 7 rewritten to end at `OTHER FINANCIAL DATA`. `index_pages` on the 11 labels.
  2. **Baseline, again: done** (2026-10-05). 32 disagreements on 29 labels, 0 unlocated: 17 are page furniture before our heading, 15 are layouts edgartools reads differently (decision log). No label changed.
  3. **Pointer-layout fixtures (CVX, ETN, DE): next.** One recent 10-K each: Chevron FY2025 (0000093410-26-000078, `cvx-20251231.htm`), Eaton FY2025 (0001551182-26-000007, `etn-20251231.htm`), Deere FY2025 (0001104659-25-122321, `de-20251102x10k.htm`), all in `data/raw`, compressed like the existing 30 (about 0.67 MB); watch Deere against the 30 s budget. First check `heading_scan` output for the three across all years, and add the oldest year as a fixture too where its layout differs from the newest. `selection.yaml` entries with measured evidence like the existing ones. Labels under the current rules, 5 per filing: 1A via heading; 7 via section_title from the MD&A title heading to the heading the spec 4.6 table names (add rows for these layouts); 7A pointer if its content sits inside Item 7; 8 present, `required: false` if the statements are their own block; Item 1 by reading. Anchors cut from `visible_text`, verified by the label tests, `show_boundary` contexts in the report. Tests derive fixture and label counts from the manifest and labels, not hard-coded numbers. Commits: (1) documents, manifest, selection entries and fixture tests; (2) labels, tests and docs.
  4. **LIN Item 8: done** (2026-10-05), Item 8 heading to Item 9 heading; MSFT 8 and LIN 8 stay `held: true` until Savya's spot-check.
  5. **Goal:** zero held labels and zero `anchors: body`. Now: 0 `anchors: body`; 2 held (MSFT 8, LIN 8), waiting for Savya.
- **Numbers (2026-10-05, after the pending steps 1, 2 and 4):** 967 unit tests pass and 163 are expected failures (`test_item_parser.py`, until `items.py` exists); lint and mypy clean. Integration not re-run since fe285af, where `make test` gave 1,261 passed (312 integration), coverage 99.73%, CI green. ADRs 001, 002, 008 and 013 are written.
- **Then:** Savya writes `src/marketlens/ingestion/parsers/items.py` against `docs/specs/item-parser.md`; Claude then reviews it (CLAUDE.md).

## Done

- **W1 (merged, PR #1):** uv, ruff, mypy and pre-commit scaffold; Docker and Compose with Postgres 16 (pgvector 0.8.6, TimescaleDB 2.30.2) and Redis; Settings and logging; Alembic; `companies` table; 50-company `universe.yaml`; CI.
- **W2 (merged, PR #2):** EDGAR client with a shared Redis token bucket and disk cache; company sync (50 companies, XOM replaced by MPC); `filings` table (migrations 0002, 0003); discover found 6,676 filings; download fetched 1,541 10-K and 10-Q documents (5.99 GB) with 0 failures and idempotent re-runs; Celery `io` worker and opt-in beat (profile `scheduler`); 30 compressed parser fixtures (7.04 MB, in git); ADR-008.
- **W3 step 1 (Item parser spec):** `docs/specs/item-parser.md`; `parsers/models.py`, `parsers/text.py` (tested) and a stub `parsers/items.py`; 132 expected Item labels (now 96 present, 7 pointer, 9 by reference, 20 not labelled; first cut was 94/9/9/20); `test_item_labels.py` (205 passing); `test_item_parser.py` (160 expected failures); `tests/helpers.py`; ADR-013; `make baseline` (edgartools, group `baseline`); the plan is now 19 weeks with W3b.
- **W3 follow-ups (5 commits):** (1) `scripts/show_boundary.py FIXTURE ITEM`; (2) per-Item status (`found`, `pointer`, `by_reference`, `combined`, `not_found`) in `ParseResult`, status derived, structured `ParseWarning`s; (3) the label rule (status is the truth, `required` is what the parser must find), JPM and NVDA Item 8 `present, required: false`, `unresolved` renamed `not_labelled`; (4) the anchor convention: `via: heading` labels use the Item heading and the next Item heading as anchors, a section starts at its own heading and runs to the next one, exact offsets in the tests, optional `start_delta` and `end_delta` (none written); (5) `scripts/heading_scan.py`, which prints 73 of 392 10-Ks and 95 of 1,149 10-Qs as misses, as the spec says.

## Open decisions and known issues

- **By-reference filings (RTX, VZ) have no MD&A** until Exhibit 13 (or the annual report) is fetched. They count as coverage misses.
- **8-K use in v1** is an open PRD question. 5,130 8-Ks are discovered but not downloaded; `--forms` enables them.
- **Fiscal year and period** are NULL until W3b reads the cover-page XBRL tags. Add a CHECK on `fiscal_period` once real values are known.
- **Coverage not measured:** headings alone reach 81.4% of 10-Ks and 91.7% of 10-Qs (`scripts/heading_scan.py`, not a parser; run it with the stack up); the fallback is meant to close the gap. The 73 10-K misses: no headings or an index 31 (GE, INTC, MS 8 each, MCD 7), a pointer Item 7 38 (JPM 8, SO 7, CVX 8, ETN 8, DE 7), by reference 4 (RTX 2, VZ 2); a perfect fallback tops out at 99.0%. CVX, ETN and DE have no fixture (23 of the 38). The fixtures give 21 of 24 and 5 of 6 by construction.
- **Remove the `xfail` mark** in `tests/unit/test_item_parser.py` when `items.py` works. The 40 small-page tests there have never run against an implementation.
- **edgartools baseline:** 32 boundary disagreements on 29 labels (`make baseline`, 2026-10-05): 17 page furniture before our heading, 15 layouts, listed in the decision log. Not adjudicated label by label.
- **Stale header line:** `expected_items.yaml` still says Morgan Stanley's Q1 2019 I.2 end "needs +466 and is held"; that has been out of date since the section_title anchors. Fix with the next labels commit.
- **Held labels, for Savya to check (`held: true`, not asserted by the parser tests):** MSFT Item 8 (rewritten under the running-header rule), LIN Item 8 (rewritten to Item 8 heading to Item 9 heading on 2026-10-05, 213,604 characters; no label is in the body convention now). GE FY2022 Item 7 is cleared: it ends at `OTHER FINANCIAL DATA`, outside Item 7 by GE's own index (2026-10-05). MS Q1 2019 I.2 start is cleared and its end is now the next heading (no delta). MSFT 1, 1A, 7 and 7A start at their titled headings (spec 4.2). Every other `section_title` label has heading anchors and exact tests. Use `scripts/show_boundary.py FIXTURE ITEM`.
- **Labels are my reading**, not parser output. Spot-check ms-10k-2019-02-26, intc-10k-2026-01-23, so-10k-2023-02-16, vz-10k-2019-02-15, ma-10k-2024-02-13, and the newest boundaries: ms-10q-2019-05-03, ge-10q-2024-04-23, jpm-10q-2019-11-04, cop-10k-2021-02-16.
- **`section_kind`** (design note, built in W5): 10-Q codes are `I.2` and `II.1A`, so retrieval filters must use a `section_kind` column, not `item_code`.
- **No 10-Q II.1A fallback:** the Part II risk factors of the MS and GE 10-Q fixtures stay not labelled.
- **Rate limit** is not proven across OS processes, and no real 403 or 429 has been seen; those rules are a guess.
- **CI runner:** both jobs in `.github/workflows/ci.yml` are pinned to `ubuntu-24.04`, because `ubuntu-latest` moves to Ubuntu 26 on 19 October 2026 (GitHub Actions annotation on PR #3's CI run, linking actions/runner-images issue 14748). Upgrade deliberately later, after checking the toolchain and the Postgres and Redis service containers on the new image.
- **CI time** is 2m44s to 3m05s per run, plus about 10 s for the label tests.
- **Production volume:** Compose bind-mounts `./data/raw`; the production VM needs its own override (Linux user ids).
- **Beat gap:** with `acks_late`, a crashed worker's task is skipped until the next schedule because its lock is still held.
- **Not handled:** co-registrant filings, predecessor CIKs, 10-K/A amendments. No `job_runs` yet (W3b): failures are in `filings.error`.
- **redis is pinned** below 6.5 for kombu; lift when kombu supports redis 8.

## Week 3 hard cases (labels in `expected_items.yaml`, table in the spec)

- **VZ, RTX FY2018 and FY2019:** Items 7, 7A, 8 are by reference: expected misses.
- **MS:** no Item headings at all. **INTC, GE (3 years), MCD:** Items only in an index at the end. All found by title.
- **SO:** several registrants; Item 7 heading, then Item 7A heading, then the MD&A. **JPM:** Items 7, 7A, 8 are pointers; its Q3 2019 10-Q has no MD&A title (`required: false`).
- **MA, WELL:** Item headings repeated as page headers and mentioned in the text. **MSFT:** "PART I Item 1A" page headers.
- **PLTR:** Item 7A heading in reversed words. **LLY:** Item 7 title split. **COP:** combined "Items 1 and 2". **BAC:** company name inside the Item 7 heading.
- **BRK-B, PM:** two layouts; the "wrap" 10-K. **JPM, BAC, WELL:** 16 to 21 MB each (time budget 30 s per filing).

## Next prompt

```
Week 3, pending step 3 before items.py: the CVX, ETN and DE pointer-layout fixtures. Read CLAUDE.md
and docs/STATUS.md first. Start with heading_scan output for the three across all years and say
which oldest years differ in layout; then plan the fixtures and labels as STATUS item 3 says and
wait for my approval. Change no label beyond what STATUS says is approved. Use the Edit tool for
file changes. Commit locally; ask before pushing.
```

When `items.py` is written:

```
Week 3, step 2: review my Item parser. I wrote src/marketlens/ingestion/parsers/items.py against
docs/specs/item-parser.md; the tests are tests/unit/test_item_parser.py and test_item_labels.py.
The result is ParseResult(form_type, items, warnings, parser_version): one ItemResult per code with
a status, structured ParseWarnings, status derived. A heading section starts at its own heading.
Read CLAUDE.md and docs/STATUS.md first. Do not rewrite or fix the parser. Run the tests and tell me
which fail and why, review the code for bugs and edge cases, say where it departs from the spec,
and suggest tests I am missing. Then measure strict coverage over all downloaded 10-Ks and 10-Qs in
data/raw with a throwaway script (not committed): overall and per company, for both forms, with the
by-reference filings listed separately. Plan first.
```
