"""The steps of the Item parser (ingestion/parsers/items.py), one function at a time.

test_item_parser.py checks whole results; these pin each step on a few blocks of HTML, so a rule
can be read next to the input that shows it.
"""

# The test data contains typographic quotes on purpose: filings print them.
# ruff: noqa: RUF001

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
    is_contents_entry,
    is_sentence,
    is_too_short,
    item_codes,
    item_rank,
    item_warning,
    merge_repeats,
    out_of_order,
    owner,
    parse_items,
    part_from_title,
    precheck,
    read_title,
    repeats,
    restarts,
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


def test_a_note_in_brackets_does_not_make_a_title_a_sentence() -> None:
    title = (
        "MANAGEMENT’S DISCUSSION AND ANALYSIS OF CONSOLIDATED FINANCIAL CONDITION AND RESULTS OF "
    )
    title += "OPERATIONS (dollars in millions, except per share, per ounce and per pound amounts)"

    assert len(title) > 150
    assert not is_sentence("Item 7. " + title, 0, title, separated=True)
    assert headings_of(f"<p>ITEM 7. {title}</p>") == [(("7",), title)]  # the title as printed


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


def parts_of(html: str) -> list[tuple[str, str | None]]:
    text, starts = visible_text_and_blocks(html.encode())
    return [(h.numbers[0], h.part) for h in assign_parts(text, starts, find_headings(text, starts))]


TEN_Q_CONTENTS = (
    "<p>PART I</p><p>Item 1. Financial Statements 3</p><p>Item 2. Management's Discussion "
    "and Analysis 20</p><p>Item 4. Controls and Procedures 30</p><p>PART II</p>"
    "<p>Item 1. Legal Proceedings 31</p><p>Item 1A. Risk Factors 31</p>"
    "<p>Item 2. Unregistered Sales of Equity Securities 32</p><p>Item 6. Exhibits 33</p>"
)


def test_a_body_without_part_i_after_contents_that_end_in_part_ii_is_part_i() -> None:
    body = (
        "<p>Item 1. Financial Statements</p><p>Item 2. Management's Discussion and Analysis</p>"
        "<p>Item 4. Controls and Procedures</p><p>PART II</p><p>Item 1A. Risk Factors</p>"
    )

    assert parts_of(TEN_Q_CONTENTS + body)[7:] == [
        ("1", "I"),  # the numbers start again after Item 6, and the title says Part I
        ("2", "I"),
        ("4", "I"),
        ("1A", "II"),  # a PART II heading
    ]


def test_the_body_mda_is_i_2_when_the_contents_end_in_part_ii() -> None:
    sentence = "The company describes this matter in some detail for its readers. "
    body = (
        "<p>Item 1. Financial Statements</p><p>" + sentence * 60 + "</p>"
        "<p>Item 2. Management's Discussion and Analysis</p><p>" + sentence * 60 + "</p>"
        "<p>Item 4. Controls and Procedures</p><p>" + sentence * 5 + "</p>"
    )

    result = parse_items((TEN_Q_CONTENTS + body).encode(), "10-Q")

    found = {s.item_code: s for s in result.sections}
    assert "I.2" in found and found["I.2"].char_count > 3_000  # the body, not the contents line


def test_a_usable_part_heading_wins_over_the_title() -> None:
    html = "<p>PART II</p><p>Item 1. Financial Statements</p>"  # an odd title, but PART II says so

    assert parts_of(html) == [("1", "II")]


def test_without_a_part_heading_or_a_known_title_a_restart_begins_the_other_part() -> None:
    html = "<p>Item 1. Alpha</p><p>Item 2. Beta</p><p>Item 1. Gamma</p><p>Item 1. Gamma again</p>"

    assert parts_of(html) == [("1", "I"), ("2", "I"), ("1", "II"), ("1", "II")]


def test_part_from_title_reads_form_10q_titles() -> None:
    assert part_from_title(heading(0, "2", title="Management’s Discussion and Analysis")) == "I"
    assert part_from_title(heading(0, "2", title="Unregistered Sales of Equity Securities")) == "II"
    assert part_from_title(heading(0, "3", title="Qualitative and Quantitative Disclosures")) == "I"
    assert part_from_title(heading(0, "1A", title="Risk Factors")) == "II"
    assert part_from_title(heading(0, "2", title="Something Else")) is None


def test_item_rank_and_restarts() -> None:
    assert item_rank("1") < item_rank("1A") < item_rank("1B") < item_rank("2") < item_rank("10")
    assert restarts(heading(0, "6"), heading(9, "1"))
    assert not restarts(heading(0, "1"), heading(9, "1"))  # a repeat is not a restart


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


def candidate_of(html: str, index: int = 0) -> tuple[str, Candidate]:
    text, starts = visible_text_and_blocks(html.encode())
    return text, spans(find_headings(text, starts), len(text))[index]


@pytest.mark.parametrize(
    "html",
    [
        "<p>Item 1A. Risk Factors ......................................... 57</p>",
        "<p>Item 1A. Risk Factors . . . . . . . . . 57</p>",
        "<p>Item 7. Management’s Discussion and Analysis 30</p>",
        "<td>Item 7 Management’s Discussion and Analysis</td><td>Pages 3-33</td>",
    ],
)
def test_a_contents_line_is_a_contents_entry(html: str) -> None:
    text, candidate = candidate_of(html + "<p>Item 1B. Unresolved Staff Comments</p>")

    assert is_contents_entry(text, candidate)


@pytest.mark.parametrize(
    "html",
    [
        # COP's 10-Q of 2021-05-06: a real Part II Item 1A, shorter than its contents line
        "<p>Item 1A. Risk Factors There have been no material changes from the risk factors "
        "disclosed in Item 1A of our 2020 Annual Report on Form 10-K. 58</p>",
        # statements with dot leaders in their tables, but not straight after the title
        "<p>Item 8. Financial Statements</p><p>Revenues ........ 100</p><p>" + "Notes. " * 50,
        # a short pointer that ends in pages is a pointer, not a contents line
        "<p>Item 7A. Market Risk</p><p>Refer to the Market Risk section on pages 119 to 126.</p>",
    ],
)
def test_a_real_section_is_not_a_contents_entry(html: str) -> None:
    text, candidate = candidate_of(html + "<p>Item 9. Changes</p>")

    assert not is_contents_entry(text, candidate)


def test_a_dot_leader_contents_line_longer_than_the_body_loses_to_the_body() -> None:
    contents = (
        "<p>PART II</p><p>Item 1. Legal Proceedings " + "." * 40 + " 57</p>"
        "<p>Item 1A. Risk Factors " + "." * 110 + " 57</p>"
        "<p>Item 2. Unregistered Sales " + "." * 40 + " 58</p>"
    )
    body = (
        "<p>PART II</p><p>Item 1. Legal Proceedings</p><p>None.</p>"
        "<p>Item 1A. Risk Factors</p><p>There have been no material changes from the risk "
        "factors disclosed in our 2020 Annual Report on Form 10-K.</p>"
        "<p>Item 2. Unregistered Sales of Equity Securities</p><p>None.</p>"
    )

    result = parse_items((contents + body).encode(), "10-Q")

    found = {s.item_code: s for s in result.sections}
    assert "II.1A" in found
    assert "no material changes" in found["II.1A"].text
    assert not any(w.code == "out_of_order" for w in result.warnings)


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
