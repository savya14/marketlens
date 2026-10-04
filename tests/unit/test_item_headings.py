"""The steps of the Item parser (ingestion/parsers/items.py), one function at a time.

test_item_parser.py checks whole results; these pin each step on a few blocks of HTML, so a rule
can be read next to the input that shows it.
"""

import pytest

from marketlens.ingestion.parsers.items import (
    Candidate,
    Heading,
    assign_parts,
    block_end,
    char_before,
    choose,
    classify,
    drop_running_headers,
    find_headings,
    is_sentence,
    is_too_short,
    item_codes,
    item_warning,
    merge_repeats,
    out_of_order,
    owner,
    parse_items,
    precheck,
    read_title,
    repeats,
    spans,
)
from marketlens.ingestion.parsers.text import visible_text_and_blocks


def headings_of(html: str) -> list[tuple[tuple[str, ...], str]]:
    """The Item numbers and title of every heading `find_headings` keeps in `html`."""
    text, starts = visible_text_and_blocks(html.encode())
    return [(heading.numbers, heading.title) for heading in find_headings(text, starts)]


def heading(start: int, *numbers: str, title: str = "Title", part: str | None = None) -> Heading:
    return Heading(start, numbers, title, part)


# --------------------------------------------------------------------------------------
# find_headings, read_title, is_sentence (spec 4.1, 4.2)
# --------------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("html", "expected"),
    [
        ("<p>Item 1A. Risk Factors</p>", [(("1A",), "Risk Factors")]),
        ("<p>ITEM 7A—QUANTITATIVE DISCLOSURES</p>", [(("7A",), "QUANTITATIVE DISCLOSURES")]),
        ("<p>item 1a: risk factors</p>", [(("1A",), "risk factors")]),
        ("<p>Item1A.Risk Factors</p>", [(("1A",), "Risk Factors")]),
        (
            "<p>Items 1 and 2. Business and Properties</p>",
            [(("1", "2"), "Business and Properties")],
        ),
        ("<p>Items 7 and 7A. MD&amp;A</p>", [(("7", "7A"), "MD&A")]),
    ],
)
def test_a_block_that_begins_with_an_item_number_is_a_heading(
    html: str, expected: list[tuple[tuple[str, ...], str]]
) -> None:
    assert headings_of(html) == expected


def test_a_mention_inside_a_block_is_not_a_heading() -> None:
    assert headings_of("<p>For the risks, see Item 1A. Risk Factors.</p>") == []


def test_an_eight_k_item_number_is_not_an_annual_report_item() -> None:
    assert headings_of("<td>Item 2.02</td><td>Results of Operations</td>") == []


def test_the_title_ends_at_the_first_sentence_and_loses_its_punctuation() -> None:
    assert headings_of("<p>ITEM 1A. RISK FACTORS. The following risks apply.</p>") == [
        (("1A",), "RISK FACTORS")
    ]


def test_a_title_in_the_next_cell_belongs_to_the_heading() -> None:
    assert headings_of("<table><tr><td>Item 1A.</td><td>Risk Factors</td></tr></table>") == [
        (("1A",), "Risk Factors")
    ]


def test_a_title_cut_on_and_goes_on_in_the_next_block() -> None:
    html = "<p>Item 7. Discussion of Results of Operations and</p><p>Financial Condition</p>"

    assert headings_of(html) == [
        (("7",), "Discussion of Results of Operations and Financial Condition")
    ]


@pytest.mark.parametrize(
    "html",
    [
        "<p>Item 1A</p><p>We face many risks in our business.</p>",  # a bare page header
        "<p>Item 1A</p><p>ITEM 1A. RISK FACTORS</p>",  # a header in front of the heading
        "<p>Item 1B, 2, 3, 4</p>",
    ],
)
def test_a_title_less_header_reads_as_no_title(html: str) -> None:
    text, starts = visible_text_and_blocks(html.encode())
    after = len("Item 1A ") if "1A" in html else len("Item 1B, 2, 3, 4")

    assert read_title(text, 0, min(after, len(text)), starts, separated=False) == ""


def test_a_header_with_a_full_stop_followed_by_the_heading_has_no_title() -> None:
    text, starts = visible_text_and_blocks(b"<p>Item 1A.</p><p>ITEM 1A. RISK FACTORS</p>")

    assert read_title(text, 0, len("Item 1A. "), starts, separated=True) == ""


def test_title_less_headers_are_found_and_then_dropped() -> None:
    text, starts = visible_text_and_blocks(b"<p>Item 1A</p><p>ITEM 1A. RISK FACTORS</p>")
    found = find_headings(text, starts)

    assert [h.title for h in found] == ["", "RISK FACTORS"]
    assert [h.title for h in drop_running_headers(found)] == ["RISK FACTORS"]


@pytest.mark.parametrize(
    "html",
    [
        "<p>detailed in Part I,</p><p>Item 1A: Risk Factors in our 2018 Form 10-K.</p>",
        "<td>Estimates</td><td>Item 8, Note 2. Summary of Significant Accounting Policies</td>",
        "<p>Item 7 of this report describes the results.</p>",
        "<p>Items 1 and 2—Business and Properties, contain forward-looking statements including, "
        "without limitation, statements relating to our plans, strategies, objectives, "
        "expectations and intentions.</p>",
    ],
)
def test_a_block_that_reads_as_a_sentence_is_not_a_heading(html: str) -> None:
    assert headings_of(html) == []


def test_is_sentence_on_its_four_signs() -> None:
    assert is_sentence("in Part I, Item 1A", 11, "Risk Factors", separated=True)
    assert is_sentence("Item 8, Note 2", 0, ", Note 2", separated=False)
    assert is_sentence("Item 7 of", 0, "of this report", separated=False)
    assert is_sentence("Item 1", 0, "x" * 151, separated=True)
    assert not is_sentence("Item 1A. Risk Factors", 0, "Risk Factors", separated=True)
    assert not is_sentence("Item 1A. risk factors", 0, "risk factors", separated=True)


def test_char_before_skips_spaces() -> None:
    assert char_before("Part I, Item 1A", 8) == ","
    assert char_before("Item 1A", 0) == ""


def test_block_end_is_the_next_block_start_or_the_text_end() -> None:
    assert block_end((0, 10, 20), 0, 30) == 10
    assert block_end((0, 10, 20), 10, 30) == 20
    assert block_end((0, 10, 20), 25, 30) == 30


# --------------------------------------------------------------------------------------
# Parts, repeats, spans (spec 4.4, 4.2, 4.3)
# --------------------------------------------------------------------------------------


def test_parts_follow_the_last_part_heading_before_each_item() -> None:
    html = (
        "<p>Item 1. Financial Statements</p><p>PART II. OTHER INFORMATION</p>"
        "<p>Item 1A. Risk Factors</p><p>PART I</p><p>Item 2. Discussion</p>"
    )
    text, starts = visible_text_and_blocks(html.encode())

    parts = [h.part for h in assign_parts(text, starts, find_headings(text, starts))]

    assert parts == ["I", "II", "I"]  # before any Part heading: Part I


def test_consecutive_repeats_of_a_heading_keep_the_first() -> None:
    run = [
        heading(0, "7", title="MD&A"),
        heading(50, "7", title="MD&A (continued)"),
        heading(90, "7A", title="Market Risk"),
        heading(120, "7", title="MD&A"),  # after another Item: a new candidate
    ]

    assert [h.start for h in merge_repeats(run)] == [0, 90, 120]


def test_a_repeat_has_the_same_item_part_and_the_title_it_starts_with() -> None:
    first = heading(0, "8", title="FINANCIAL STATEMENTS AND SUPPLEMENTARY DATA")

    assert repeats(first, heading(9, "8", title="Financial statements and supplementary data"))
    assert repeats(
        first, heading(9, "8", title="FINANCIAL STATEMENTS AND SUPPLEMENTARY DATA - NOTES")
    )
    assert not repeats(first, heading(9, "8", title="Statements"))
    assert not repeats(first, heading(9, "7", title=first.title))
    assert not repeats(heading(0, "1", part="I"), heading(9, "1", part="II"))


def test_each_heading_runs_to_the_next_or_to_the_end() -> None:
    found = spans([heading(0, "1"), heading(40, "1A"), heading(90, "1B")], 200)

    assert [(c.heading.start, c.end) for c in found] == [(0, 40), (40, 90), (90, 200)]


# --------------------------------------------------------------------------------------
# Codes and choosing (spec 1, 4.1, 4.2)
# --------------------------------------------------------------------------------------


def test_item_codes_keep_only_the_items_we_index() -> None:
    assert item_codes("10-K", heading(0, "1", "2")) == ("1",)
    assert item_codes("10-K", heading(0, "1B")) == ()
    assert item_codes("10-Q", heading(0, "2", part="I")) == ("I.2",)
    assert item_codes("10-Q", heading(0, "2", part="II")) == ()
    assert item_codes("10-Q", heading(0, "1A", part="II")) == ("II.1A",)


def test_a_combined_heading_belongs_to_its_lowest_item() -> None:
    assert owner("10-K", Candidate(heading(0, "7", "7A"), 10)) == "7"


def test_the_longest_candidate_wins_so_the_contents_entry_loses() -> None:
    contents = Candidate(heading(0, "1A"), 30)
    body = Candidate(heading(500, "1A"), 9_000)

    assert choose("10-K", [contents, body]) == {"1A": body}


def test_a_combined_heading_is_a_candidate_for_each_item_it_names() -> None:
    both = Candidate(heading(0, "7", "7A"), 6_000)

    assert choose("10-K", [both]) == {"7": both, "7A": both}


# --------------------------------------------------------------------------------------
# Pointers and validation (spec 4.5, 4.7)
# --------------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("body", "expected"),
    [
        ("Item 7A. Market Risk See Market Risk Management on page 78 in the MD&A.", "pointer"),
        ("Item 7A. Market Risk Refer to the Market Risk Management section.", "pointer"),
        (
            "Item 7A. Market Risk The information called for by this Item is included in Item 7.",
            "pointer",
        ),
        (
            "Item 7. MD&A The information is incorporated herein by reference to Exhibit 13.",
            "by_reference",
        ),
        (
            "Item 7. MD&A Information is included in the 2018 Annual Report to Shareholders.",
            "by_reference",
        ),
        ("Item 7. MD&A See the caption MD&A in this Annual Report on Form 10-K.", "pointer"),
        ("Item 7A. Market Risk We are exposed to interest rate risk.", None),
    ],
)
def test_classify_reads_the_wording_of_a_short_item(body: str, expected: str | None) -> None:
    assert classify("10-K", "7A", body) == expected


def test_a_long_item_or_a_10q_part_ii_risk_factor_is_never_a_pointer() -> None:
    assert classify("10-K", "7A", "Item 7A. See " + "x" * 2_500) is None
    assert classify("10-Q", "II.1A", "Item 1A. Refer to our Form 10-K.") is None
    assert classify("10-Q", "I.2", "Item 2. See pages 4-20.") == "pointer"


def test_floors_per_item() -> None:
    assert is_too_short("1A", 1_999) and not is_too_short("1A", 2_000)
    assert is_too_short("7", 2_999) and not is_too_short("7", 3_000)
    assert not is_too_short("II.1A", 50)


def test_a_section_that_starts_before_an_earlier_item_is_out_of_order() -> None:
    passed = {
        "1": Candidate(heading(0, "1"), 100),
        "1A": Candidate(heading(900, "1A"), 1_000),
        "7": Candidate(heading(500, "7"), 900),  # before 1A
    }

    assert out_of_order("10-K", passed) == {"7"}


def test_an_out_of_order_item_is_not_found_with_its_warning() -> None:
    body = "<p>" + "The company describes this matter in detail. " * 80 + "</p>"
    html = (
        "<p>Item 1. Business</p>"
        + body
        + "<p>Item 7. Discussion and Analysis</p>"
        + body
        + "<p>Item 1A. Risk Factors</p>"
        + body
    )

    result = parse_items(html.encode(), "10-K")

    statuses = {item.item_code: item.status for item in result.items}
    assert (statuses["1"], statuses["1A"], statuses["7"]) == ("found", "found", "not_found")
    assert [w.code for w in result.warnings if w.item_code == "7"] == ["out_of_order"]


def test_precheck_gives_the_first_reason_that_applies() -> None:
    text = "Item 7A. See Item 7." + " " * 40
    pointer = Candidate(heading(0, "7A"), 20)
    combined = Candidate(heading(0, "7", "7A"), 5_000)
    short = Candidate(heading(0, "1A"), 30)

    assert precheck("10-K", "7A", None, text) == "not_found"
    assert precheck("10-K", "7A", combined, "x" * 5_000) == "combined"
    assert precheck("10-K", "7A", pointer, text) == "pointer"
    assert precheck("10-K", "1A", short, "Item 1A. Risk Factors" + " " * 9) == "too_short"
    assert precheck("10-K", "1A", Candidate(heading(0, "1A"), 2_500), "x" * 2_500) is None


def test_a_warning_carries_the_candidate_and_a_failed_score() -> None:
    candidate = Candidate(heading(10, "1A"), 40)

    assert item_warning("1A", None, None) is None
    missing = item_warning("1A", None, "not_found")
    assert missing is not None and (missing.char_start, missing.confidence) == (None, None)
    short = item_warning("1A", candidate, "too_short")
    assert short is not None and (short.char_start, short.char_end) == (10, 40)
    assert short.confidence is not None and short.confidence < 0.5
    pointer = item_warning("7A", candidate, "pointer")
    assert pointer is not None and pointer.confidence is None
