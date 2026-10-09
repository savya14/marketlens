# Spec: `src/marketlens/ingestion/parsers/items.py`

Status: draft for implementation (W3). Source: TRD section 4 ("Item parser"), PRD FR-1.3 and its 95% acceptance,
ADR-001, ADR-013. Acceptance: `tests/unit/test_item_labels.py` (passes today) and `tests/unit/test_item_parser.py`
(expected failures until `items.py` exists) pass.

Claude implements `items.py`, in two stages (Savya's decision, 2026-10-05; CLAUDE.md). This spec, `tests/fixtures/filings/expected_items.yaml` and the tests are what you
write it against. Where this spec is a suggestion rather than a requirement, it says so. Every `ingestion/` path in
the docs means `src/marketlens/ingestion/`.

The parser reads one filing and returns the Items we index, each with its text and its place in the document. It is a
pure function: no database, no network, no LLM. Saving to `filing_sections` is a later task that wraps it.

## 1. What it extracts

| Form | Item codes | Meaning |
|---|---|---|
| 10-K | `1`, `1A`, `7`, `7A`, `8` | Business, Risk Factors, MD&A, Market Risk, Financial Statements (PRD FR-1.3) |
| 10-Q | `I.2`, `II.1A` | Part I Item 2 (MD&A), Part II Item 1A (Risk Factors) |

10-Q codes carry their Part, so the two Items 2 of a 10-Q (MD&A in Part I, unregistered sales in Part II) cannot be
confused and `item_code` is unique within a filing. 10-K codes are unchanged. Both lists are `ITEM_CODES` in `models.py`.

Required Items (`REQUIRED_ITEMS`): 10-K `1A` and `7`; 10-Q `I.2`. Parse status and coverage (sections 4.7 and 7) are about
these only.

## 2. Public interface

Three modules in `ingestion/parsers/`:

| Module | Holds |
|---|---|
| `models.py` | `Section`, `ItemResult`, `ParseWarning`, `ParseResult`, `VALID_MIN_CONFIDENCE`, `ITEM_CODES`, `REQUIRED_ITEMS` (written, tested) |
| `text.py` | `decode_document`, `visible_text`, `squash` (written, tested) |
| `items.py` | `parse_items`, `PARSER_VERSION` (Claude implements it, in two stages) |

```python
def parse_items(document: bytes, form_type: str) -> ParseResult: ...

@dataclass(frozen=True)
class Section:
    item_code: str                 # section 1
    title: str                     # heading text as printed, without "Item N.", e.g. "Risk Factors" (see below)
    text: str                      # == visible_text(document)[char_start:char_end]
    char_start: int                # 0-based index into visible_text(document)
    char_end: int                  # exclusive
    char_count: int                # == len(text) == char_end - char_start
    parse_method: "heading" | "section_title" | "llm_assisted"   # llm_assisted: not built in v0.1
    parse_confidence: float        # 0.0 to 1.0

@dataclass(frozen=True)
class ItemResult:                  # what the parser concluded about one Item code
    item_code: str
    status: "found" | "pointer" | "by_reference" | "combined" | "not_found"
    section: Section | None        # set if and only if status == "found"
    combined_into: str | None      # set if and only if status == "combined"

@dataclass(frozen=True)
class ParseWarning:
    code: "not_found" | "pointer" | "by_reference" | "combined" | "too_short" | "out_of_order" | "unreadable"
    item_code: str | None          # None for a warning about the whole document
    char_start: int | None         # where the candidate sat; both offsets or neither
    char_end: int | None
    confidence: float | None       # the candidate's score, when it had one

@dataclass(frozen=True)
class ParseResult:
    form_type: str                 # "10-K" or "10-Q"
    items: tuple[ItemResult, ...]  # one per code in ITEM_CODES[form_type], in that order
    warnings: tuple[ParseWarning, ...]
    parser_version: str            # PARSER_VERSION
    # derived (properties):
    sections: tuple[Section, ...]  # the found sections, ordered by char_start, not overlapping
    status: "ok" | "partial" | "unsupported"
```

`ItemResult`, `ParseWarning` and `ParseResult` refuse a malformed value with `ValueError` when they are built (a section on a
non-found Item, a found section with confidence under 0.5, `items` that are not one per code in order). That is a bug in the
parser, not a layout it cannot read. Ordering and overlap are not checked there; the tests check them.

`Section.title` is the heading as printed, whatever it says: Bank of America's Item 7 title begins with "Bank of America
Corporation and Subsidiaries", Palantir's 7A reverses the SEC's words. It is a record of the document, not a name. **Chunk
headers, retrieval filters and the UI take the Item's name from `item_code`** (through the `section_kind` mapping planned for
W5, TRD section 3: `1A` and `II.1A` are both "Risk Factors"), **never from `Section.title`**.

The status of an Item says what the parser concluded:

| Status | Meaning |
|---|---|
| `found` | A valid section: `parse_confidence >= VALID_MIN_CONFIDENCE` (0.5). The only status with a `section`. |
| `pointer` | The heading is there; its text points elsewhere **in this document** ("appears on pages 46-154", "Refer to the Market Risk Management section"). |
| `by_reference` | The heading is there; its content is **in an exhibit or the annual report, not in this document** ("incorporated herein by reference"). |
| `combined` | The Item shares a heading with a lower Item (4.1); `combined_into` names that Item. |
| `not_found` | No heading and no title match, or a candidate failed validation (4.7). |

What separates `pointer` from `by_reference` is where the content is, not the wording: a pointer may say "incorporated by
reference" about text that sits in Item 7 of the same document. The tests assert the status the labels name.

Warnings: every Item that is not `found` has at least one warning with its `item_code` and a `code` that says why: `pointer`,
`by_reference` and `combined` name themselves, `too_short` and `out_of_order` are the two failed validations (4.7), `not_found`
is everything else. `char_start` and `char_end` locate the candidate (the heading's body, or the rejected span) and
`confidence` is its score; both are None when the parser had nothing to point at. A warning about the whole document has
`item_code` None and code `unreadable`; one is enough to explain every `not_found` in a result that has no sections.

- `form_type` is exactly `"10-K"` or `"10-Q"`. Anything else (`"8-K"`, `"10-K/A"`, `""`) raises `ValueError`.
- An Item that is not found has status `not_found`, no section and a warning. A guessed section is worse than a missing one.
- A section is only ever returned as `found`, so its `parse_confidence` is at least `VALID_MIN_CONFIDENCE`. A pointer or a
  candidate that failed validation is a status and a warning, not a low-confidence section.
- Deterministic: the same bytes give an equal result.
- **The real parser never raises `NotImplementedError`, and never raises on odd input.** Empty, non-HTML or Item-less
  bytes return every Item `not_found`, an `unreadable` warning and `status == "unsupported"`. A layout it cannot read is a status, not an
  exception. (The stub raises, so `test_item_parser.py` is marked as an expected failure; delete the mark when the
  parser works.)

## 3. The text space

`parse_items` receives the **raw bytes of the primary document, exactly as downloaded**, with no preprocessing. Its
only text space is `visible_text(document)` from `text.py`:

1. Decode: UTF-8, or windows-1252 if the bytes are not valid UTF-8 (`decode_document`; it never raises).
2. Drop scripts, styles, the head, `display:none` elements and the inline XBRL header.
3. Block tags and table cells end a word; inline tags do not (`<b>Item</b><i>1A</i>` reads `Item1A`).
4. Collapse every run of whitespace, including no-break spaces, to one space and strip both ends.

The result is one `str`. Everything the parser returns is in it:

- `Section.text == visible_text(document)[char_start:char_end]`, so offsets are 0-based Python string (code point)
  indexes into that one string, and `char_end` is exclusive. A caller can recompute `visible_text` and slice.
- `text` is plain visible text. There is no Markdown and no heading markup: a table is its cell text in row order
  (`Revenue 100 Costs 60`). Markdown tables are `tables.py`'s job (TRD), not this module's.
- **A section begins at the start of its own heading.** `text` starts with `Item 1A. Risk Factors` (or, for a section found by
  title, with the title) and runs to the start of the next Item's heading, so the heading is inside `[char_start, char_end)`
  and page furniture before the next heading is too (4.3). `title` is still the heading text without `Item N.`.
- Sections are ordered by `char_start` and do not overlap: `earlier.char_end <= later.char_start` (equal when one Item's
  next heading is the next kept Item's own). That is document
  order, which is not always Item order (McDonald's puts its MD&A before its Risk Factors).

`expected_items.yaml` is cut from the same string, so a change to `visible_text` changes what every label means.

`visible_text_and_blocks(document)` returns the same string and the offsets in it where a block (a paragraph, a table cell)
starts. It adds nothing to the text space: the parser uses the block starts only to tell a heading, a block that begins with
`Item` (4.1), from a mention inside a sentence. On the fixtures the string is identical to the older one-step `visible_text`, and
every `via: heading` label anchor sits at a block start.

## 4. Method

TRD steps 1 to 5 apply. What the fixtures add:

### 4.1 Finding headings

- A heading is a block that begins with `Item`, a number and optionally a letter, then an optional title, in any case:
  `ITEM 1A. RISK FACTORS`, `Item 1A—Risk Factors`, `Item 7.Management's ...` (no space), `Item&nbsp;1A`, number and
  title in separate table cells. Normalise Unicode dashes and no-break spaces first.
- Match on the **Item number**, not the title. Palantir's body heading reads "ITEM 7A. QUALITATIVE AND QUANTITATIVE
  DISCLOSURES" (the SEC's words reversed), and Lilly's Item 7 title is split across two blocks.
- A mention is not a heading: `see Item 1A. Risk Factors`, `Part II, Item 7`, `in "Item 1A - Risk Factors" below`.
  Mastercard has 28 mentions of Item 1A, BofA 17, Welltower 10.
- **Combined headings.** One heading can name several Items: `Items 1 and 2. Business and Properties` (ConocoPhillips),
  `Items 7 and 7A`. The body goes to the **lowest** Item code, and `title` is the heading text after `Items 1 and 2.`.
  Any other kept Item in the heading gets no section, status `combined` with `combined_into` set, and a `combined` warning. (Item 2 of a 10-K is not
  kept, so it needs no warning.) In `expected_items.yaml` such an Item has status `combined` and `combined_into`, and it
  is left out of coverage. No fixture has a kept Item that is combined; the small-page tests cover it.

### 4.2 Contents, running headers

- Skip the contents page (TRD step 3). In every fixture it comes before the body, except in cross-reference layouts, where
  the index is at the end (4.6). Built: a contents line (shorter than 300 characters, its title followed by dot leaders or only
  a page reference such as "57" or "Pages 3-33") is no candidate; of the rest, the longest span wins. Longest alone failed on
  ConocoPhillips' 10-Q of 2021-05-06, whose dot-leader contents line (151 characters) is longer than its real Part II Item 1A
  (144).
- Some filings repeat an Item heading as a page header (Welltower's Item 7 title 26 times, Mastercard's 18). Repeats of a
  **titled** heading with no other Item heading between them are one run: the section starts at the first and the repeats are not
  boundaries. A repeat names the same Item with a title that begins with the first one's (Mastercard's header adds "- NOTES TO
  CONSOLIDATED FINANCIAL STATEMENTS"); a block with a different title is not a repeat (Conoco's sentence "Items 1 and 2—Business
  and Properties, contain ..." before its heading).
- A block that begins with an Item number can still be a sentence, not a heading: it continues a sentence from the block before
  (it follows a comma), a comma follows the number ("Item 8, Note 2"), its title is lower case with no separator, or its title
  runs past 150 characters (the longest real one in the fixtures is 86), not counting a note in brackets after it ("(dollars in
  millions, except per share amounts)", Newmont and Costco). A title that ends on "and", "of" and the like goes on
  in the next block (Lilly).
- **Running headers.** A title-less Item header, such as Microsoft's `PART I Item 1A` or `Item 1B, 2, 3, 4`, is page furniture, not a
  heading. It never starts or ends a section: boundaries sit at titled headings. A running header in front of the titled
  heading therefore belongs to the section before it (Microsoft's Item 1A starts at `ITEM 1A. RISK FACTORS`, and the
  `Item 1A` header 8 characters earlier is the tail of Item 1), and a running header inside a section is not a boundary. A header
  counts as title-less when nothing follows the Item number but other Item numbers.
- A body may begin with the heading again (`ITEM 1. BUSINESS Item 1. Business Overview ...`); that is fine.

### 4.3 Boundaries

A section runs from the start of its heading to the start of the next Item heading of **any** Item (1B, 2, 3, 9, ...), not only
the ones we keep. Page numbers, running headers and a trailing table at the end of the body are part of the section: the parser
does not trim them. This is also how the labels are written (section 6): for a `via: heading` label the start anchor is this
Item's heading text, the end anchor is the next Item's heading text, and each boundary is the start of its anchor. When the
next heading is preceded by `PART II` or a similar block that is not an Item heading, that block stays in the earlier section.

### 4.4 10-Q parts

`PART I` / `PART II` headings switch the Part. Item 2 of Part I is `I.2`, Item 1A of Part II is `II.1A`. A PART heading
counts until the Item numbers start again: a contents page often ends in Part II and the body begins with no PART I heading
(Linde, Netflix, Bank of America). Without a usable PART heading, the Item's title decides, from Form 10-Q's fixed titles
("Item 2. Management's Discussion and Analysis" is Part I, "Item 2. Unregistered Sales of Equity Securities" Part II); only an
unrecognised title falls back to "a restart of the numbers begins the other Part". A 10-Q with no Part I
Item 2 heading returns no `I.2` (unless the fallback in 4.6 finds it).

### 4.5 Pointers and by-reference Items

An Item can have a heading and almost no text because the content is somewhere else:

| Kind | Example | Label status |
|---|---|---|
| Points elsewhere in the document | JPMorgan Item 7: "appears on pages 46-154"; Item 7A: "Refer to the Market Risk Management section" | `pointer` |
| Incorporated from an exhibit or the annual report | RTX and Verizon FY2018 Items 7, 7A, 8: "incorporated herein by reference" | `by_reference` |

For both, the parser returns no section: the Item's status is `pointer` or `by_reference` (the table above says which, by where
the content is) and it has a warning with that code. Bodies of these in the fixtures are 78 to 522 characters, except
Berkshire's Item 7A (about 1,450, starting "See 'Market Risk Disclosures' contained in Item 7"). Length alone does not
separate them from a real Item 7A (Tesla's is 1,556); the pointer wording does. Suggestion: under about 2,500 characters
with "see", "refer to", "incorporated ... by reference" or "appears on page" near the top.

A by-reference filing has no MD&A at all until its Exhibit 13 is fetched; that is a known gap, not a parser bug.

### 4.6 Named-section fallback (10-K `1A` and `7`, 10-Q `I.2`)

Without it a heading-only parser reaches roughly 81% of 10-Ks and 92% of 10-Qs (section 7; PRD needs 95% for 10-Ks). The 73
10-Ks that `scripts/heading_scan.py` counts as misses (2026-10-04, 392 downloaded) fall into three layouts, and two of them
have a usable title:

| Layout | 10-Ks | Companies (misses of that company's 10-Ks) | The fallback |
|---|---|---|---|
| **No Item headings in the body**, or the Items only in a cross-reference index at the end (pages, not text): Morgan Stanley has no "Item N" text but a contents table; GE, Intel and McDonald's have an index | 31 | GE 8, INTC 8, MS 8, MCD 7 | finds 1A and 7 by title |
| **The Item 7 heading is a pointer**: JPMorgan's says "appears on pages"; Southern Company's is followed by the Item 7A heading and then the MD&A; Chevron, Eaton and Deere have the Item 7, 7A, 8 and 9 headings one or two lines apart (a cross-reference block) and the MD&A title elsewhere | 38 | JPM 8, SO 7, CVX 8, ETN 8, DE 7 | finds 7 by title |
| **By reference**: Items 7, 7A and 8 are in Exhibit 13 or the annual report | 4 | RTX 2, VZ 2 | cannot, until the exhibit is fetched |

So 69 of the 73 can be recovered, and a perfect fallback would reach 388 of 392, 99.0%. Only JPMorgan and Southern Company have a
fixture for the pointer layout; Chevron, Eaton and Deere (23 of the 38) have none, and I read their layout from the heading
lines, not from a label (a fixture each is a separate step).

When a required Item is not `found` by its heading, look for the section by its own title and return it with
`parse_method == "section_title"`:

| Item | Title (case-insensitive, trailing punctuation ignored) |
|---|---|
| 10-K `1A` | `Risk Factors` |
| 10-K `7`, 10-Q `I.2` | `Management's Discussion and Analysis`, with or without `of Financial Condition and Results of Operations` |

The section starts at the start of the title heading and runs to the start of the next major section heading, page furniture
included (4.3). The labelled fixtures show where that is:

| Filing | Item | Starts at | Ends before |
|---|---|---|---|
| GE FY2018, 2022, 2024 | 7 | `MANAGEMENT'S DISCUSSION AND ANALYSIS OF FINANCIAL CONDITION ... (MD&A)` | `OTHER FINANCIAL DATA` |
| GE FY2018, 2022, 2024 | 1A | `RISK FACTORS` | `LEGAL PROCEEDINGS` |
| McDonald's FY2019 | 7 | `MANAGEMENT'S DISCUSSION AND ANALYSIS OF FINANCIAL CONDITION ...` | `SELECTED FINANCIAL DATA` (Item 6, adjacent) |
| McDonald's FY2019 | 1A | `RISK FACTORS` | `LEGAL PROCEEDINGS` |
| Intel FY2025 | 7 | `Management's Discussion and Analysis` | `Risk Factors` |
| Intel FY2025 | 1A | `Risk Factors` | `Other Key Information` |
| Morgan Stanley FY2018 | 1A | `Risk Factors` (page 11) | `Selected Financial Data` (Item 6, adjacent) |
| Morgan Stanley FY2018 | 7 | `Management's Discussion and Analysis ...` | `Quantitative and Qualitative Disclosures about Risk` |
| JPMorgan FY2019 | 7 | `Management's discussion and analysis` (page 42) | `Management's report on internal control` |
| Southern Company FY2022 | 7 | `COMBINED MANAGEMENT'S DISCUSSION AND ANALYSIS` | the Item 8 heading |
| Morgan Stanley Q1 2019 | I.2 | `Management's Discussion and Analysis of Financial Condition ...` | `Quantitative and Qualitative Disclosures about Risk` |
| GE Q1 2024 | I.2 | `MANAGEMENT'S DISCUSSION AND ANALYSIS ... (MD&A)` | `CONTROLS AND PROCEDURES` |
| JPMorgan FY2019 (`required: false`) | 8 | `Report of Independent Registered Public Accounting Firm` (page 143) | `Supplementary information` |
| NVIDIA FY2025 (`required: false`) | 8 | `Report of Independent Registered Public Accounting Firm` (Part IV) | `Schedule II - Valuation and Qualifying Accounts` |
| JPMorgan Q3 2019 (`required: false`) | I.2 | `INTRODUCTION` | `Consolidated statements of income` |
| Chevron FY2025 | 7 | `Management’s Discussion and Analysis of Financial Condition and Results of Operations` (page 35; repeated as a page header) | `Management’s Responsibility for Financial Statements` (Chevron's Financial Table of Contents: MD&A pages 35-60, Reports of Management page 61) |
| Chevron FY2025 (`required: false`) | 8 | `Management’s Responsibility for Financial Statements` | `PART IV` |
| Eaton FY2025 | 7 | `MANAGEMENT’S DISCUSSION AND ANALYSIS OF FINANCIAL CONDITION AND RESULTS OF OPERATIONS` (page 78, after the statements) | `FORWARD-LOOKING STATEMENTS` (page 96). Eaton gives no MD&A pages; that section's first sentence ("This Annual Report on Form 10-K contains ...") makes it a disclaimer for the whole 10-K (Savya) |
| Eaton FY2025 (`required: false`) | 8 | `REPORT OF INDEPENDENT REGISTERED PUBLIC ACCOUNTING FIRM` (Item 15) | the MD&A title |
| Deere FY2025 | 7 | `MANAGEMENT’S DISCUSSION AND ANALYSIS` (after Item 16) | `DEERE & COMPANY STATEMENTS OF CONSOLIDATED INCOME` (Deere's FY2019 pointer: MD&A pages 22-32, and page 33 opens with this heading) |
| Deere FY2025 (`required: false`) | 8 | `DEERE & COMPANY STATEMENTS OF CONSOLIDATED INCOME` | `Index to Exhibits` |

These boundaries are judgement calls where the filing has no Item headings, so the table is where they are written down and the
labels follow it: `test_item_labels.py` requires every end anchor to contain the heading named here, and the tests are exact
(section 6). The section keeps whatever sits between the last paragraph and the next heading: the tail of the same section, and
the page footer. For Morgan Stanley Q1 2019 that is the last sentence of the final paragraph and `23 March 2019 Form 10-Q Table of
Contents`. Intel's own index lists its MD&A as scattered pages; the label is the contiguous "Management's Discussion and
Analysis" section. GE FY2022 Item 7 ends at `OTHER FINANCIAL DATA`, the first heading on
page 30; GE's own index gives Item 7 pages 6-29.

**An embedded Item ends a section only if no content of that section comes after it** (Savya, 2026-10-07). An adjacent Item
ends it: Morgan Stanley FY2018's Selected Financial Data right after its risk factors, McDonald's FY2019 Selected Financial Data
(page 22, followed by Item 5 material) after its MD&A. A nested Item stays in: Intel's Quantitative and Qualitative Disclosures
block (page 33) is followed by its Critical accounting estimates, GE FY2018's Mine Safety Disclosures (page 68) by more MD&A
through page 77, and Deere FY2025's SELECTED FINANCIAL DATA by FINANCIAL INSTRUMENT MARKET RISK INFORMATION, which Deere's own
FY2019 pages put inside the MD&A.

**No rule is built from one filer's phrasing.** JPMorgan's Q3 2019 10-Q has no title heading anywhere: its MD&A opens under
`INTRODUCTION` and ends before the financial statements, which come after it in the file. It is labelled `present` with
anchors and `required: false`: the tests do not assert it, and the fixture coverage figures count it as a miss. If the
parser finds it, good; nothing in the spec says how.

**Built (2026-10-08, Savya's round-2 decisions of 2026-10-07).** The fallback runs for a required title Item whose heading
gave no section or a pointer (not for `by_reference` or `combined`).

- *Start:* the first title heading. That is a block that is the title (alone, or run in before a full stop). The title may
  run over blocks printed the same way, and up to two capitalised words may come before it in an all-capitals block. A
  title heading is not an "Item N" heading's own title, not a contents row or group (a page or Part cell after it, or two
  among the next six blocks), and not in a page footer (the page's last 40 characters).
- *Pages:* a page starts at the first block after an inline `page-break-before`/`-after`. Its printed number is a 1-3 digit
  number in its last 40 characters, kept when a neighbouring page continues the sequence.
- *End, where the filer's cross-reference index places the section (rule C\*):* the index range holding the start page
  chooses the last page. A range that begins before the start page is cut at the next of Items 1-9 inside it whose heading
  is top-level. On the last page, the end is the earlier of the first end heading and the first block printed at least as
  prominently as the title, else the next page's first block.
- *End otherwise (rule A++):* the first top-level end heading. An end heading is an Item heading, or a heading-like block
  that begins with an SEC Item title, a statement heading or Forward-Looking Statements.
- *Top-level,* in this order: nested (the section's own title repeats as a page header on a later page within 20,000
  characters) is never top-level; an Item heading is; a block that is exactly an SEC Item title is; otherwise it must be
  printed at least as prominently as the title (size, bold, capitals).
- *Validation:* a title section must pass its Item's floor (4.7). It is not in the order check, because filers print these
  sections out of Item order. A heading section that a title section starts inside ends there (Southern Company's Item 7A).

**The filer's contents lists the subsections (built 2026-10-08, week 4).** A candidate end heading that the filer's own
contents page lists as a subsection of the current section is nested, whatever it looks like or says; it ends nothing.
Generic: nothing in it names a filer.

- *What the contents says.* Every title heading before the section's start in the body is a contents row. The rows that
  follow it, each a title and a page cell (the Part and page cells that may come right after the row itself are skipped),
  and each printed *less* prominently than the row (`is_prominent`: smaller or plainer), are its subsections. The list ends
  at the first row that is not (Intel's next group "Risk Factors and Other Key Information" is as large as the MD&A row;
  Morgan Stanley's top-level rows are bold and its topics plain) or has no page cell. A contents whose rows all look alike
  (a flat list) lists nothing, so the rule does not apply; a title shorter than six letters is no key.
- *Where it applies.* A heading whose squashed words begin with a listed title is skipped as a vocabulary end
  (`end_headings`), as the first prominent block on the last indexed page (`end_on_page`), and as the end itself: an end
  that lands on one (the index stops a page before Intel's Non-GAAP topic, so the top of the next page is that heading)
  goes on to the next end heading after it, by rule A++ (`title_end`). It sits beside the page-header nesting of decision 2
  and, like it, overrides an Item heading.
- *The index is not a page header.* Decision 2 looks for the section's own title repeated on a later page. Intel's
  cross-reference index lists "Item 2." and then the MD&A title as a cell of its own, which read as a page header and made
  the heading that really ends the section (Risk Factors and Other Key Information) nested. Blocks inside the index
  (`index_span`: from its last title, as `index_ranges` reads it) are left out of that search. Found by the second scoring of
  fresh set 2, before fresh set 3 was scored.
- *What it does not do.* An end that is not a heading stays where it is: four Intel filings (2021-04-23, 2021-07-23,
  2021-10-22, 2023-04-28) put the end at the top of a page that opens with a table header ("Non-GAAP adjustment or
  measure") inside a listed topic, and a prominence rule cannot see that. A heading the filer's contents does not list
  is not helped: Deere's contents lists the Items and nothing under them, so the FORWARD-LOOKING STATEMENTS of its MD&A
  stays a known miss. Deere's Item 1 does call the heading "Management's Discussion and Analysis ... -Forward-Looking
  Statements", but that is a sentence in the text and not a contents page; no rule reads it.
- *Scores (2026-10-08).* The 29: 27 of 29, unchanged (the two misses are Deere FY2025 7 and the Deere FY2021 held-out).
  Fresh set 2 (no longer clean): 5 of 6 on the first run (the Intel Q3 2024 end moved from 9,730 characters early to 8,789
  too long, past the heading that really ends it, because of the index bug above), 6 of 6 after the index fix. Fresh set 3,
  the clean number, scored once: 2 of 4 (CVX FY2022 7 and MS Q1 2022 I.2 exact; DE FY2022 7, −31,713, a known miss; INTC Q3
  2022 I.2, +22: it ends at Quantitative and Qualitative Disclosures About Market Risk, the first end vocabulary after
  Non-GAAP, and not at the 18-point "Other Key Information" group heading before it, which is no end vocabulary).

Known misses (Savya): Deere FY2022-FY2025 7 (its MD&A's own FORWARD-LOOKING STATEMENTS heading is as prominent as the MD&A
title, and its contents lists nothing under the MD&A), the Deere FY2021 held-out (a split end heading), and the Intel 10-Qs
that the tiebreaker leaves wrong: seven keep the heading "Other Key Information" in the section (about +22 characters; it
is no end vocabulary, so the end falls on the next vocabulary heading: 2022-04-29, 2022-07-29, 2022-10-28, 2023-07-28 at
Quantitative and Qualitative Disclosures About Market Risk and 2020-04-24, 2020-07-24, 2020-10-23 at Risk Factors; two are
labelled, 2022-10-28 in fresh set 3 and 2023-07-28 in fresh set 1), four end at a table header (the four above), and
2023-10-27 ends at the market-risk heading without that group heading before it (not read).

There is no fallback for Items `1`, `7A` and `8`, nor for 10-Q `II.1A`. A missing heading there means no section (label
`not_labelled`, not asserted).

### 4.7 Validation, confidence and status

`parse_confidence >= VALID_MIN_CONFIDENCE` is what "valid" means, and only a valid section is returned (`found`). A candidate
that fails validation is not returned: the Item is `not_found` and a warning (`too_short` or `out_of_order`) carries its offsets
and the score it got. Suggested numbers: 0.9 for a validated `heading` section, 0.7 for a validated `section_title` one. Suggested validation (TRD step 5): Items appear in order within the
chosen run; 10-K Items `1` and `1A` at least 2,000 characters, `7` at least 3,000, `7A` and `8` not a pointer; 10-Q `I.2` at
least 3,000 and `II.1A` at least 50. Built (stage 1): those floors, plus `7A` at least 500 and `8` at least 2,000 so that a
contents entry never passes as a section. Measured on the labels, the smallest present bodies are: 10-K `1` 18,890, `1A` 17,624, `7`
37,693, `7A` 1,556; 10-Q `I.2` 15,724, `II.1A` 209 (a short "no material changes" statement is a real Item 1A).

`ParseResult.status` is derived from the Items' statuses (a property of `ParseResult`, tested in `test_parser_models.py`): `ok` if
every Item in `REQUIRED_ITEMS[form_type]` is `found`; `partial` if some Item is `found` but not all the required ones;
`unsupported` if no Item is `found`.

## 5. Hard cases in the fixtures

| Fixture | What to expect |
|---|---|
| VZ FY2018, RTX FY2018 and FY2019 | Items 1 and 1A real; 7, 7A, 8 `by_reference`; status `partial` |
| PM FY2018 ("wrap") | Real Item index and bodies; 7A is a one-line pointer to Item 7 |
| MS FY2018, MS Q1 2019 | No Item headings; 10-K 1A and 7 and 10-Q I.2 by title |
| GE (3 years and Q1 2024), INTC, MCD | Index at the end; 1A and 7 (10-Q: I.2) by title; 1, 7A, 8 not labelled |
| SO FY2022 | One filing for several registrants; Item 7 heading, then Item 7A heading, then the MD&A |
| CVX FY2025, ETN FY2025, DE FY2025 | The pointer layout: Item 7, 7A and 8 headings are short pointers and the MD&A is elsewhere (Chevron's financial section, after Eaton's statements, after Deere's Item 16). 1 and 1A by heading, 7 by title, 7A `pointer` (its target is inside Item 7), 8 a block of its own (`present`, `required: false`) |
| MA FY2023 | Names Items about 200 times inside its text; running page headers |
| JPM FY2019, BAC FY2020 | 16 to 21 MB; JPM 7, 7A, 8 headings are pointers: 7 is found by title, 7A points into Item 7, and the statements under 8 are a block of their own (`present`, `required: false`); BAC's Item 7 heading has the company name inside it |
| PLTR FY2020 | Item 7A heading in reversed words |
| LLY FY2021 | Item 7 title split across two blocks |
| COP FY2020 | "Items 1 and 2. Business and Properties" combined: Item 1 present, title "Business and Properties" |
| BRK-B FY2018, FY2023 | Two layouts; page numbers `K-62`; 7A pointer |
| 10-Qs | HD, COST, SO have headings; MS and GE have none (I.2 by title); JPM has no title either (I.2 `required: false`) |

## 6. How the tests compare

`expected_items.yaml` has one label per Item per fixture (its header defines the fields).

**The label rule.** `status` records the truth about the document; `required` records what the parser must find. They are two
questions, and a label answers both:

- `present` means the Item's body is in the document, whether or not an Item heading leads to it. Whether the parser is tested on
  it is `required` (default true).
- `pointer` means the heading's text points elsewhere in the document **and the content sits inside another Item's body**: a 7A that
  points into Item 7 (PM, Berkshire, Lilly, BofA, Southern Company, JPMorgan). A pointer whose content is a block of its own
  elsewhere is `present` with `required: false`: JPMorgan's and NVIDIA's Item 8, whose statements sit after Item 9A with no Item
  heading in front of them. The parser may report either; the tests do not assert it.
- `by_reference` means the content is not in the document at all.
- `not_labelled` is a scoping choice, not a claim about the document: the Item may well exist (GE's financial statements do), and
  nobody has labelled it. It has no anchors and is never asserted.

| Label status | The parser's result for that Item |
|---|---|
| `present` | Status `found`, with `parse_method` equal to the label's `via` and `title` matching the label's (case and punctuation ignored; either may contain the other) |
| `present` with `required: false` | Not asserted |
| `pointer`, `by_reference`, `combined` | Exactly that status, and no section |
| `not_labelled` | Not asserted |

Every Item that is not `found` also has a warning (section 2), and every result's offsets, order and status obey the rules above.

For a `present` Item: the offsets obey section 3 (checked against `visible_text` of the fixture), and then:

- **Heading anchors (exact), `via: heading` and `via: section_title` alike; every label has them.** `char_start` is the start of the label's start anchor
  plus `start_delta`, and `char_end` is the start of its end anchor plus `end_delta`; the label's `chars` is the distance between
  them. Whitespace at either edge of the section
  does not count, because the parser may or may not trim it. `test_item_labels.py` checks that each such label fits its document
  in exactly one place. For `via: heading` each anchor must match the Item heading pattern at its offset (the start anchor is this
  Item's number, the end anchor another's); for `via: section_title` the start anchor must be the title and the end anchor must
  contain the heading the table in 4.6 names.
- **`held` labels** (none today; MSFT Item 8, LIN Item 8 and ETN Item 7 were cleared on 2026-10-05) are not asserted by the parser tests
  while they are being checked.

The older body convention (anchors that were the first and last words of a body, checked loosely) is gone: LIN Item 8, the
last such label, was rewritten on 2026-10-05, and the label tests reject an `anchors` field.

**Deltas.** `start_delta` and `end_delta` are optional signed integers, default 0, with boundary = anchor position + delta. They are for an anchor that cannot sit exactly on its boundary, and for nothing else. No
label needs one. A delta that skips more than 200 characters, or text that is not page furniture, is held for review and not
written (`test_item_labels.py` fails a longer skip). Morgan Stanley's Q1 2019 I.2 end, which first looked like +466, is the start
of the next heading instead, so it needs none.

Anchors and text are compared after dropping everything but letters and digits and ignoring case
(`squash`). For every result: sections ordered and not overlapping, one section per code, codes allowed for the form, `status`
as defined in 4.7, `parse_method` never `llm_assisted`, `section_title` only for the fallback Items. Every fixture has to parse
in under 30 seconds (stdlib `html.parser` alone reads the 21 MB JPMorgan filing in about 1 second).

**The edgartools baseline** (`make baseline`, ADR-013) is a check on the labels, not a test. edgartools' text for each Item is
found in `visible_text` by its first and last 200 squashed characters (then 100, then 50; a window must occur once), and its
boundaries are compared with ours. Its start may be up to 200 characters before ours (page furniture in front of our heading)
or up to our start heading plus 200 after it; its end may be up to 200 before ours or take in the next heading. On 2026-10-05,
93 of the 96 present labels were located and 15 disagreements remain on 12 labels, all layouts edgartools reads differently.
No label was changed for them:

| Label | edgartools |
|---|---|
| COP 10-K Item 1 | no text: the combined "Items 1 and 2" heading |
| COP 10-K Items 7A and 8 | 7A runs from its heading through Item 8 to Item 9B; Item 8 ends about 208,000 characters early |
| GE FY2018 Item 7 | found elsewhere (no Item headings) |
| GE FY2022 and FY2024 Item 7 | run past `OTHER FINANCIAL DATA` (1,308 and 6,822 characters) to `RISK FACTORS`. GE's own index supports our boundary: FY2022 gives Item 7 pages 6-29 and the run ends on page 30 (Items 5 and 1A); FY2024 gives Item 7 pages 8-24 and the run ends on page 25 (Item 1C) |
| INTC and MCD Item 7 | no text (index layouts) |
| JPM 10-K Item 7 | from the five-year summary before the MD&A into the financial statements (pointer layout) |
| MS 10-K Item 7, MS Q1 2019 I.2 | found elsewhere (no Item headings) |
| SO 10-K Item 7 | starts at the Item 7 heading, before the Item 7A heading and the MD&A title |

## 7. Coverage metric

`parser_coverage_ratio` (TRD section 9): of the filings parsed, the share whose required Items are all `found`, that is
`status == "ok"`. Strict: no exclusions. A filing whose Item 7 is by reference counts as a miss and is listed with the reason.
`combined` Items are not counted. Reports are per form and break the misses down by company as well as giving the overall
percentage, so a miss can be traced to a layout.

- **10-K (`1A` and `7`): target 95%** (PRD FR-1.3). Headings alone reach about 81% (73 of 392 downloaded 10-Ks have an Item 1A under
  2,000 or an Item 7 under 3,000 characters by `scripts/heading_scan.py`, a line scan; not parser output). The misses by layout are in
  4.6: no headings or an index 31 (GE, Intel, Morgan Stanley, McDonald's), a pointer Item 7 38 (JPMorgan, Southern Company, Chevron,
  Eaton, Deere), by reference 4 (RTX, Verizon). The ceiling with a perfect fallback is 99.0%.
- **10-Q (`I.2`): reported, no target** until it is measured. Headings alone reach about 92% (1,054 of 1,149 downloaded 10-Qs;
  the misses are GE, Intel, JPMorgan and Morgan Stanley in all 23 of their 10-Qs, and 3 of Southern Company's; also a rough
  regex count, which a first version got wrong for PM, so it may still be off).

The fixtures give 24 of 27 10-Ks (88.9%) and 5 of 6 10-Qs by construction: they over-sample the hard cases, RTX FY2018 and
FY2019 and Verizon FY2018 have no Item 7 in the document, and the JPMorgan 10-Q is `required: false`. The real figures come
from running the parser over everything in `data/raw`, in the next step.

## 8. Out of scope

LLM-assisted boundaries (`llm_assisted`, not built in v0.1) and the `toc_anchor` method; a fallback for 10-K Items `1`, `7A`, `8`
and 10-Q `II.1A`; Items other than those in section 1; amendments (10-K/A is not stored); Markdown tables (`tables.py`);
splitting Item 1A into risk factors (`risk_factors.py`); fiscal year and period (W3b); the `filing_sections` upsert and Celery
task; `make reprocess`; fetching Exhibit 13 for by-reference filings.

## 9. What I am not sure about

1. **`status`** was my reading of "unsupported layouts return a status". It is now derived from a status per Item, as the labels
   have one (W3 follow-ups).
2. **`required: false` and coverage.** I count it as a miss in the label-derived expectation and let the parser's own output decide
   in a real measurement. If you meant it should count as a miss even when the parser finds it, say so.
3. **Boundaries of `section_title` sections** (4.6) are my reading, written down in the table there. The tests are exact since the
   W3 follow-ups.
4. **The labels are my reading of the text, not parser output.** Spot-check MS, INTC, SO, VZ and MA in a browser.
5. **Southern Company's order** (Item 7 heading, Item 7A heading, then the MD&A) may be better handled as "the MD&A section
   ends at the Item 8 heading" than as a general rule; it is the only fixture like it.
6. **Combined headings other than "Items 1 and 2"** are specified from one fixture and untested on real filings: a 10-Q
   "Items 2 and 3" is plausible, and the rule (body to the lowest kept code) is a guess there.
