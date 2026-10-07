# MarketLens status

Where we are now. Read this first in every session; update it at the end of every step.

## Now

- **Week:** 3 of 19 (TRD section 12), step 1 and its follow-ups done. **Branch:** `week-3-parser`, from the merged `main` (PR #2 merged).
- **Pending before `items.py`** (approved 2026-10-05):
  1. **Index check: done** (2026-10-05). 9 of the 11 GE, INTC and MCD labels agree with the filer's index to the page; INTC 7 (takes in Intel's 7A page 33) and MCD 7 (index span 3-33) are kept, with notes. GE FY2022 Item 7 rewritten to end at `OTHER FINANCIAL DATA`. `index_pages` on the 11 labels.
  2. **Baseline, again: done** (2026-10-05). 32 disagreements on 29 labels, 0 unlocated: 17 are page furniture before our heading, 15 are layouts edgartools reads differently (decision log). No label changed.
  3. **Pointer-layout fixtures (CVX, ETN, DE): done** (2026-10-05). Chevron, Eaton and Deere FY2025 10-Ks, 0.67 MB compressed (33 fixtures, 7.71 MB). `heading_scan` shows the same shape in every year of all three, so no older year was added. Item 7 ends from the filer's own evidence: Chevron's Financial Table of Contents (MD&A pages 35-60), Deere's FY2019 pointer (pages 22-32, then the statements of consolidated income). 7A targets are inside Item 7. Test counts are derived from the manifest and labels.
  4. **LIN Item 8: done** (2026-10-05), Item 8 heading to Item 9 heading; MSFT 8 and LIN 8 checked by Savya and cleared.
  5. **Goal:** zero held labels and zero `anchors: body`. Reached (2026-10-05): 0 `anchors: body`, 0 held. ETN FY2025 Item 7 ends before `FORWARD-LOOKING STATEMENTS` (Savya).
- **Numbers (2026-10-05, after parser stage 1):** `make test` with Docker up: 1,504 passed and 29 strict expected failures (the stage-2 cases in `test_item_parser.py`, plus BAC Item 7's title); coverage 99.78%, `items.py` 100%; lint clean, with mypy strict on `src/` and non-strict on `tests/` and `scripts/`. ADRs 001, 002, 008 and 013 are written.
- **Item parser** (Claude implements it, Savya's decision 2026-10-05, overriding the earlier "Savya writes items.py" rule; CLAUDE.md says so):
  - **Stage 1, done** (2026-10-05): Items found by their "Item N" headings (spec 3, 4.1 to 4.5, 4.7). Headings are blocks that begin with "Item N" (`visible_text_and_blocks`). 21 fixtures pass both fixture tests (BAC except its Item 7 title); all 33 are well formed and parse in 1.1 s or less (10 s for all). Run the parser tests with `--runxfail` to see every real result.
  - **BAC FY2020 Item 7's title** (Savya, 2026-10-05): `Section.title` is the heading as printed, company name included; the label says so and passes. Chunk headers, filters and the UI take the Item's name from `item_code` (the W5 `section_kind` mapping), never from the title (spec 2).
  - **Coverage after stage 1** (`scripts/item_coverage.py`, 2026-10-05, all downloaded filings): 10-K 304 of 392 covered (77.6%; 78.4% without the 4 by-reference filings), Item 1A found 92.1%, Item 7 77.6%; 10-Q I.2 967 of 1,149 (84.2%). The heading scan reached 81.4% and 91.7%: the parser misses some filings the scan covers. Misses: 10-K GE, INTC, MS 8 each and MCD 7 (no headings; title fallback), ETN 8, JPM 8, DE 7 and CVX 4 `pointer` plus CVX 4 and SO 7 `not_found` (pointer layout; title fallback), NEM 8 and COST 7 Item 7 (parser misses: NEM's heading block carries "(dollars in millions ...)" and fails the 150-character title rule), RTX 2 and VZ 2 `by_reference`; 10-Q GE, INTC, JPM, MS 23 each and SO 3 (title fallback), BAC 23, LIN 23, NFLX 23, NEM 16, PLTR 2 (parser misses: the contents page ends in Part II and the body has no PART I heading, so its Item 2 is read as Part II).
  - **Stage 2, step 1a, 10-Q Part tracking** (2026-10-05): a PART heading counts until the numbers restart; otherwise Form 10-Q's titles decide. 10-Q 1,038 of 1,149 (90.3%): BAC, LIN, NFLX and PLTR recovered (BAC's I.2 runs from its body MD&A heading to Item 3, the statements after it). Left: GE, INTC, JPM, MS 23 each, NEM 16, SO 3.
  - **Step 1b, title length** (2026-10-05): the 150-character test stops at a note in brackets ("(dollars in millions ...)"); the title itself stays as printed. Newmont and Costco's Item 7 headings had such notes. Coverage now equals the heading scan: 10-K 319 of 392 (81.4%; 82.2% without by-reference), Item 1A 92.1%, Item 7 81.4%; 10-Q 1,054 of 1,149 (91.7%). Every miss left is a title-fallback layout (10-K GE, INTC, MS 8 each, MCD 7, CVX 8, ETN 8, JPM 8, DE 7, SO 7; 10-Q GE, INTC, JPM, MS 23 each, SO 3) or by reference (RTX 2, VZ 2).
  - **Outliers read with `scripts/show_section.py`** (2026-10-07): MCD and PG 10-Q I.2 (60% and 61% of the document), PLTR 10-K 1A (54%) and VZ FY2018 Item 1 (57%) are real boundaries, each from its Item heading to the next (MCD prints its risk factors inside Item 2; Palantir's risk factors are 272,562 characters). COP's 10-Q of 2021-05-06 has I.2 right; its order break is II.1A: the body's "Item 1A. Risk Factors There have been no material changes ..." is 144 characters, shorter than the contents entry with its dot leaders (151), so the longest-wins rule picked the contents entry and the order check rejected it. A real stage-1 weakness for short Items (II.1A only, not required); fixed on 2026-10-07: contents lines (a title followed by dot leaders or only a page reference) are left out before the longest-span comparison. COP's II.1A is now its 144-character statement, no filing has Item order broken, coverage unchanged. All 332 found sections under 300 characters are 10-Q II.1A statements ("no material changes ...", "see Part I, Item 1A of our Form 10-K"); none is required (the floors make that impossible) and none is a contents line.
  - **Label rule** (Savya, 2026-10-07): an embedded Item ends a section only if adjacent; nested stays in. MS FY2018 1A now ends at Selected Financial Data, MCD FY2019 7 at SELECTED FINANCIAL DATA (pages 23-24 are Item 5 material, so Item 6 is adjacent). Nested, unchanged: INTC 7 (7A block), GE FY2018 7 (Mine Safety Disclosures), DE FY2025 7 (SELECTED FINANCIAL DATA). Per-company median check: 10-K 10 sections (7A at AAPL, AVGO, META, NFLX; PG 2019 Item 1; PM's wrap 10-K 1A), 10-Q 166 (165 of them II.1A, whose size moves with the news, and ETN's short 2019 Q1 MD&A); none read so far is a wrong boundary. Outliers: sections over 40% of their document, 10-K 144 (Item 8 134, 1A 7, 1 2, 7 1), 10-Q 419 (I.2 298, II.1A 121), mostly normal for those Items; Item order broken in 1 filing (COP 10-Q 2021-05-06).
  - **Stage 2, next:** the section-title fallback (4.6) for the 13 fixtures marked `NEEDS_TITLE_FALLBACK`; their xfail marks are strict, so they fail once stage 2 makes them pass.

## Done

- **W1 (merged, PR #1):** uv, ruff, mypy and pre-commit scaffold; Docker and Compose with Postgres 16 (pgvector 0.8.6, TimescaleDB 2.30.2) and Redis; Settings and logging; Alembic; `companies` table; 50-company `universe.yaml`; CI.
- **W2 (merged, PR #2):** EDGAR client with a shared Redis token bucket and disk cache; company sync (50 companies, XOM replaced by MPC); `filings` table (migrations 0002, 0003); discover found 6,676 filings; download fetched 1,541 10-K and 10-Q documents (5.99 GB) with 0 failures and idempotent re-runs; Celery `io` worker and opt-in beat (profile `scheduler`); 30 compressed parser fixtures (7.04 MB, in git); ADR-008.
- **W3 step 1 (Item parser spec):** `docs/specs/item-parser.md`; `parsers/models.py`, `parsers/text.py` (tested) and a stub `parsers/items.py`; 132 expected Item labels (now 96 present, 7 pointer, 9 by reference, 20 not labelled; first cut was 94/9/9/20); `test_item_labels.py` (205 passing); `test_item_parser.py` (160 expected failures); `tests/helpers.py`; ADR-013; `make baseline` (edgartools, group `baseline`); the plan is now 19 weeks with W3b.
- **W3 follow-ups (5 commits):** (1) `scripts/show_boundary.py FIXTURE ITEM`; (2) per-Item status (`found`, `pointer`, `by_reference`, `combined`, `not_found`) in `ParseResult`, status derived, structured `ParseWarning`s; (3) the label rule (status is the truth, `required` is what the parser must find), JPM and NVDA Item 8 `present, required: false`, `unresolved` renamed `not_labelled`; (4) the anchor convention: `via: heading` labels use the Item heading and the next Item heading as anchors, a section starts at its own heading and runs to the next one, exact offsets in the tests, optional `start_delta` and `end_delta` (none written); (5) `scripts/heading_scan.py`, which prints 73 of 392 10-Ks and 95 of 1,149 10-Qs as misses, as the spec says.

## Decisions made

Calls Claude made without asking, under the rule that only label changes no agreed rule settles, deletions outside scratch/, schema or API changes and anything touching the remote need Savya first (2026-10-07). One line of reasoning each.

- 2026-10-07: held-out labels live in `tests/fixtures/filings/heldout_items.yaml`, keyed by accession number, because the documents are not fixtures (they stay in data/raw); CI checks the file's form, the anchors were checked against the documents by hand.
- 2026-10-07: the held-out set is 10 sections, one per filer plus GE's FY2020 10-K and Q2 2022 10-Q, from years outside the 19 labels, picking a year where the filer prints the pages where it can (CVX, DE, JPM, GE, INTC, MCD), so the end rests on the filer's own evidence.
- 2026-10-07: GE FY2020 Item 7 ends at OTHER FINANCIAL DATA although GE's index gives Item 7 page 43, where that heading starts: the five-year performance graph is Item 5 material, as in the other GE years.
- 2026-10-07: JPM FY2022 Item 7 keeps its forward-looking statements (page 154), and ETN FY2021 Item 7 ends before them: JPMorgan's own range includes page 154, Eaton's statement is a disclaimer for the whole report (the ETN FY2025 rule).

## Open decisions and known issues

- **By-reference filings (RTX, VZ) have no MD&A** until Exhibit 13 (or the annual report) is fetched. They count as coverage misses.
- **8-K use in v1** is an open PRD question. 5,130 8-Ks are discovered but not downloaded; `--forms` enables them.
- **Fiscal year and period** are NULL until W3b reads the cover-page XBRL tags. Add a CHECK on `fiscal_period` once real values are known.
- **Coverage not measured:** headings alone reach 81.4% of 10-Ks and 91.7% of 10-Qs (`scripts/heading_scan.py`, not a parser; run it with the stack up); the fallback is meant to close the gap. The 73 10-K misses: no headings or an index 31 (GE, INTC, MS 8 each, MCD 7), a pointer Item 7 38 (JPM 8, SO 7, CVX 8, ETN 8, DE 7), by reference 4 (RTX 2, VZ 2); a perfect fallback tops out at 99.0%. CVX, ETN and DE have one fixture each since 2026-10-05. The fixtures give 24 of 27 10-Ks and 5 of 6 10-Qs by construction.
- **Strict xfail marks** in `tests/unit/test_item_parser.py`: 13 fixtures for stage 2 (ETN joined when its Item 7 stopped being held), the coverage test and two small-page title tests. Remove each when it passes (strict marks fail loudly then). Two small-page tests had shortened headings and were corrected; the rest ran unchanged.
- **edgartools baseline:** 15 boundary disagreements on 12 labels (`make baseline`, 2026-10-05, page furniture allowed on both sides of our start), all layouts edgartools reads differently; listed in spec section 6. No label changed for them.
- **Held labels: none** (2026-10-05). ETN FY2025 Item 7 ends before `FORWARD-LOOKING STATEMENTS` (Savya): that section's first sentence makes it a disclaimer for the whole 10-K. Savya checked MSFT Item 8 and LIN Item 8: both start at the titled ITEM 8 heading, with the furniture before it staying with the previous section, and end at the ITEM 9 heading. No label is in the body convention. GE FY2022 Item 7 is cleared: it ends at `OTHER FINANCIAL DATA`, outside Item 7 by GE's own index (2026-10-05). MS Q1 2019 I.2 start is cleared and its end is now the next heading (no delta). MSFT 1, 1A, 7 and 7A start at their titled headings (spec 4.2). Every other `section_title` label has heading anchors and exact tests. Use `scripts/show_boundary.py FIXTURE ITEM`.
- **Labels are my reading**, not parser output. Spot-check ms-10k-2019-02-26, intc-10k-2026-01-23, so-10k-2023-02-16, vz-10k-2019-02-15, ma-10k-2024-02-13, and the newest boundaries: ms-10q-2019-05-03, ge-10q-2024-04-23, jpm-10q-2019-11-04, cop-10k-2021-02-16, and the pointer-layout labels cvx-10k-2026-02-24, etn-10k-2026-02-26, de-10k-2025-12-18 (Items 7 and 8; Deere's Item 7 now takes in SUPPLEMENTAL CONSOLIDATING DATA, which FY2019 placed after the notes).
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
- **SO:** several registrants; Item 7 heading, then Item 7A heading, then the MD&A. **JPM:** Items 7, 7A, 8 are pointers; its Q3 2019 10-Q has no MD&A title (`required: false`). **CVX, ETN, DE FY2025:** the pointer layout; Item 7, 7A, 8 headings are short pointers and the MD&A is elsewhere (7 by title, 7A pointers, 8 `required: false`); ETN's Item 7 ends before its forward-looking statements.
- **MA, WELL:** Item headings repeated as page headers and mentioned in the text. **MSFT:** "PART I Item 1A" page headers.
- **PLTR:** Item 7A heading in reversed words. **LLY:** Item 7 title split. **COP:** combined "Items 1 and 2". **BAC:** company name inside the Item 7 heading.
- **BRK-B, PM:** two layouts; the "wrap" 10-K. **JPM, BAC, WELL:** 16 to 21 MB each (time budget 30 s per filing).

## Next prompt

```
Week 3, Item parser stage 2: the section-title fallback (spec 4.6). Read CLAUDE.md and
docs/STATUS.md first. Stage 1 (Item headings) is done; the 13 fixtures in NEEDS_TITLE_FALLBACK in
tests/unit/test_item_parser.py need 10-K 1A and 7 and 10-Q I.2 found by their titles, ending at
the headings the spec 4.6 table names, and the stage-1 parser misses in STATUS (10-Q Part
tracking, NEM's long heading block) need fixing. Claude's stage-2 plan is in the conversation of
2026-10-05; if I have approved it, implement it. Plan first: the functions, their order, which
tests should pass, and the coverage expected from scripts/item_coverage.py.
Small typed functions, docstrings naming the spec section. Run tests with --runxfail. Use the Edit
tool for file changes. Commit locally; I push.
```
