# ADR-013: Own Item parser instead of edgartools or a paid API

- **Status:** Accepted (the parser is not written yet; the evidence below is from the labels and a baseline run)
- **Date:** 2026-10-04
- **Deciders:** Savya

## Context

Retrieval, citations and the year-over-year risk diff all start from the Items of a filing: Item 1A to compare risk factors, Item 7 to
answer MD&A questions, each with exact boundaries so a citation can open the passage. The PRD asks for Items 1A and 7 from at least 95%
of 10-Ks, and "own the hard parts" is one of its principles. Filing HTML is inconsistent. Of the 392 downloaded 10-Ks, 73 (19%) have an Item 1A under
2,000 or an Item 7 under 3,000 characters (a line pointing elsewhere, or content incorporated from Exhibit 13), and 31 have no Item
headings in the body: Morgan Stanley has no "Item N" text at all, and GE, Intel and McDonald's have only an index at the end.

## Options considered

| Option | Strengths | Why not chosen |
| --- | --- | --- |
| **Own parser with a named-section fallback** (chosen) | Output is a slice of one text space with offsets, so citations are reproducible; labelled fixtures give an honest measure; no new dependency | We write and maintain it; its boundaries for title-found sections are judgement calls |
| **edgartools** | Mature; handles cross-reference indexes (GE) and found MS, GE and JPMorgan sections that headings alone miss | Returns its own text, with no offsets into a stable text space that I found (unverified: only `.text()` was used); 22 extra packages (pandas, numpy, pyarrow, lxml); opaque rules; the PRD says to own this part. Kept as the coverage baseline |
| **Paid filing APIs** | No parsing work | Not evaluated (unverified). Cost, and data and uptime we do not control |
| **LLM reads the filing** | Handles any layout | Cost and latency per filing; `llm_assisted` is kept in the schema but not built in v0.1 |

## Decision

Write `ingestion/parsers/items.py` as a pure function, `parse_items(document: bytes, form_type)`, specified in `docs/specs/item-parser.md`.

- **One text space.** `visible_text(document)`; each section is `visible_text[char_start:char_end]`. Tables are plain cell text.
- **Headings by Item number**, not title; contents and page headers skipped; 10-Q codes carry the Part (`I.2`, `II.1A`); a heading that
  names several Items gives its body to the lowest.
- **Named-section fallback** for 10-K Items 1A and 7 and 10-Q Item I.2, as `parse_method = section_title`. No rule is built from one filer's wording.
- **Pointers and by-reference Items** return no valid section; a by-reference filing has no MD&A until its Exhibit 13 is fetched.
- **Strict coverage**, per form, misses listed by company. 10-K target 95%; 10-Q `I.2` reported with no target.
- **No LLM** in v0.1.

## Consequences

**What this makes possible**
- **Citations that point at the text.** Offsets let the API highlight a passage and a test recompute it.
- **A measured, honest metric** against 132 expected labels on 30 filings, with by-reference filings visible as misses.

**What it costs**
- **Code and labels to maintain:** a 275-line spec, an 887-line label file, and a parser.
- **Judgement in the fallback.** Where a title-found section ends (GE before "Other Financial Data") is a reading, so those tests are loose.
- **No MD&A for by-reference filings** (RTX, Verizon FY2018) until Exhibit 13 is fetched.
- **The fallback depends on titles.** A filer that names its MD&A differently is a miss until the rule is widened.

## Evidence

- **Verified:** the 132 labels are consistent with the fixtures (205 tests, and five hand-made faults in the labels were each caught).
  The offline baseline `make baseline` runs edgartools 5.60.0 on the 30 fixtures: 18 have no disagreement with the labels, 12 have 22 in
  all (missing 3, length 4, start 5, end 9, one body for a pointer). It misses Intel's and McDonald's Item 7 and ConocoPhillips' Item 1, returns
  1,762 characters for GE FY2018's Item 7 and 59 for ConocoPhillips' Item 8, and reads 590,527 characters for JPMorgan's Item 8 where I labelled a pointer.
- **Not verified:** the parser does not exist, so no coverage figure is measured. About 81% of 10-Ks and 92% of 10-Qs by headings alone
  is from my line scanner, not a parser. The baseline's disagreements are not adjudicated: some may be mistakes in my labels, and I
  have not changed any because of them. Nothing here compares edgartools' offsets, cost or runtime beyond 0.2 to 7 s per filing.

## Revisit when

- Measured 10-K strict coverage stays under 95% after the fallback and the misses are not by-reference filings.
- The baseline disagreements show that the labels, not the library, were wrong in many places.
- The LLM layer exists, and `llm_assisted` boundaries for the remaining misses are cheaper than widening the title rules.
- Maintaining the parser costs more than adopting edgartools for parsing only and keeping our fetching and storage.
