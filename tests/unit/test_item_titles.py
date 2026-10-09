"""The section-title fallback of the Item parser (spec 4.6), one function at a time.

Each test builds a few blocks of HTML, so the rule can be read next to the input that shows it.
Page breaks are `<hr style="page-break-after:always">`, as Workiva and Donnelley print them.
"""

# The test data contains typographic quotes on purpose: filings print them.
# ruff: noqa: RUF001

import re
from dataclasses import replace

import pytest

from marketlens.ingestion.parsers.items import (
    _TITLES,
    TITLE_CONFIDENCE,
    Candidate,
    EndContext,
    Heading,
    Pages,
    TitleStart,
    acronym,
    contents_subsections,
    continues_sequence,
    cut_at_titles,
    end_by_index,
    end_by_vocabulary,
    end_on_page,
    find_by_title,
    find_headings,
    footer_numbers,
    in_footer,
    in_item_heading,
    index_ranges,
    index_span,
    is_contents_title,
    is_glossary_row,
    is_heading_like,
    is_listed,
    is_nested,
    is_prominent,
    is_sec_title,
    is_start_page_only,
    lead_positions,
    listed_under,
    match_title,
    merged_range,
    page_top,
    parse_items,
    read_pages,
    repeated_footers,
    starts_between,
    title_end,
    title_start,
    top_level,
    validate,
)
from marketlens.ingestion.parsers.text import Layout, Look, visible_layout

RISK = _TITLES[("10-K", "1A")]
MDA = _TITLES[("10-K", "7")]
BREAK = '<hr style="page-break-after:always"/>'


def layout_of(*blocks: str) -> Layout:
    return visible_layout(("<html><body>" + "".join(blocks) + "</body></html>").encode())


def at(layout: Layout, words: str) -> int:
    return layout.text.index(words)


def prose(marker: str, chars: int = 4_000) -> str:
    sentence = " The company describes this matter in some detail for the readers of this report."
    return "<p>" + marker + (sentence * (chars // len(sentence) + 1))[:chars] + "</p>"


def context(layout: Layout, start: str, form: str = "10-K") -> EndContext:
    """The end rules' view of a page whose section starts at the block `start` begins with."""
    headings = find_headings(layout.text, layout.block_starts)
    title = start.rstrip(".")
    return EndContext(
        form, layout, read_pages(layout), headings, TitleStart(at(layout, start), title)
    )


# --------------------------------------------------------------------------------------
# The start
# --------------------------------------------------------------------------------------


def title_block_end(layout: Layout, pattern: re.Pattern[str]) -> int | None:
    """Where the title heading at the first block ends (its last block), if it is one."""
    found = match_title(layout, 0, pattern)
    return None if found is None else found.block_end


def test_a_block_that_is_the_title_is_a_title_heading() -> None:
    layout = layout_of("<p>Risk Factors</p>", "<p>Our business is risky.</p>")

    assert title_block_end(layout, RISK) == at(layout, "Our")


def test_a_run_in_title_ends_at_its_full_stop() -> None:
    layout = layout_of("<p>RISK FACTORS. Our business is risky.</p>")
    found = match_title(layout, 0, RISK)

    assert found is not None and found.block_end == len(layout.text)
    assert layout.text[: found.title_end].strip() == "RISK FACTORS."  # the words only


def test_the_title_of_a_run_in_heading_is_the_heading_not_the_rest_of_its_block() -> None:
    layout = layout_of(
        "<p><b>MANAGEMENT’S DISCUSSION AND ANALYSIS OF FINANCIAL CONDITION AND RESULTS OF "
        "OPERATIONS (MD&amp;A).</b> The consolidated results are discussed below.</p>"
    )
    start = title_start(layout, MDA, [])

    assert start is not None
    assert start.title.endswith("RESULTS OF OPERATIONS (MD&A)")
    assert "consolidated" not in start.title


def test_a_title_followed_by_words_in_its_block_is_a_sentence_not_a_heading() -> None:
    layout = layout_of("<p>Risk factors are described below in some detail</p>")

    assert match_title(layout, 0, RISK) is None


def test_a_title_may_run_over_blocks_printed_the_same_way() -> None:
    same = layout_of("<p><b>Management’s </b></p><p><b>Discussion and Analysis</b></p><p>Text</p>")
    different = layout_of("<p><b>Management’s </b></p><p>Discussion and Analysis</p><p>Text</p>")

    assert title_block_end(same, MDA) == at(same, "Text")
    assert match_title(different, 0, MDA) is None


def test_two_capitalised_words_may_lead_an_all_capitals_title() -> None:
    layout = layout_of("<p>COMBINED MANAGEMENT'S DISCUSSION AND ANALYSIS</p><p>Text</p>")
    mixed = layout_of("<p>Combined Management's Discussion and Analysis</p><p>Text</p>")

    assert title_block_end(layout, MDA) == at(layout, "Text")
    assert match_title(mixed, 0, MDA) is None


def test_lead_positions_are_the_block_start_and_after_up_to_two_words() -> None:
    assert lead_positions("COMBINED MANAGEMENT'S DISCUSSION", 10) == [10, 19, 32]
    assert lead_positions("Combined Management's", 10) == [10]


def test_a_lead_word_needs_the_title_after_it_in_the_same_block() -> None:
    assert lead_positions("MD&A ", 10) == [10]  # a block of its own is a cell, not a lead word
    assert lead_positions("COMBINED MD&A ", 10) == [10, 19]
    layout = layout_of("<p>MD&amp;A</p><p>Management's Discussion and Analysis</p><p>Text</p>")

    assert match_title(layout, 0, MDA) is None


def test_the_acronym_is_the_initials_with_and_as_an_ampersand() -> None:
    assert acronym("Management’s Discussion and Analysis") == "MD&A"
    assert acronym("Management's Discussion and Analysis of Financial Condition") == "MD&AFC"
    assert acronym("Risk Factors") == "RF"


def test_a_title_after_its_own_acronym_is_a_glossary_row_not_a_heading() -> None:
    layout = layout_of(
        "<p>MD&amp;A</p><p>Management's Discussion and Analysis</p><p>MG&amp;A</p>",
        "<p>Marketing, general, and administrative</p>",
        "<p>Management's Discussion and Analysis</p>",
        prose("Text"),
    )
    glossary, heading = (m.start() for m in re.finditer("Management's", layout.text))

    assert is_glossary_row(layout, glossary, "Management's Discussion and Analysis")
    assert not is_glossary_row(layout, heading, "Management's Discussion and Analysis")
    assert not is_glossary_row(layout, 0, "MD&A")  # nothing before the first block
    headings = find_headings(layout.text, layout.block_starts)
    start = title_start(layout, MDA, headings)
    assert start is not None and start.offset == heading


def test_the_title_blocks_of_an_item_heading_are_not_a_title_start() -> None:
    layout = layout_of(
        "<p>ITEM 7.</p><p>MANAGEMENT’S DISCUSSION AND ANALYSIS</p><p>See the information below.</p>"
    )
    headings = find_headings(layout.text, layout.block_starts)

    assert in_item_heading(at(layout, "MANAGEMENT"), headings)
    assert not in_item_heading(at(layout, "See"), headings)
    assert title_start(layout, MDA, headings) is None


@pytest.mark.parametrize(
    "blocks",
    [
        ("<td>Risk Factors</td>", "<td>79</td>"),  # a contents row: title | page
        ("<td>Risk Factors</td>", "<td>1A</td>", "<td>11</td>"),  # title | Item | page
        ("<p>Risk Factors</p>", "<p>Overview</p>", "<p>35</p>", "<p>Outlook</p>", "<p>41</p>"),
    ],
)
def test_a_title_on_a_contents_page_is_not_a_title_start(blocks: tuple[str, ...]) -> None:
    layout = layout_of(*blocks, "<p>The end of the contents.</p>")
    block_end = title_block_end(layout, RISK)

    assert block_end is not None
    assert is_contents_title(layout, 0, block_end)


def test_a_title_with_its_page_number_in_the_block_is_not_a_title_heading() -> None:
    layout = layout_of("<p>Risk Factors 26</p>", "<p>Legal Proceedings 31</p>")

    assert match_title(layout, 0, RISK) is None


def test_a_title_over_body_text_is_not_a_contents_title() -> None:
    layout = layout_of("<p>Risk Factors</p>", prose("Our business"))

    assert not is_contents_title(layout, 0, at(layout, "Our"))


def test_a_title_in_a_page_footer_is_furniture() -> None:
    layout = layout_of(prose("Text", 200), "<p>Risk Factors 39</p>", BREAK, "<p>Next page</p>")
    pages = Pages((0, *layout.page_starts), {})

    assert in_footer(pages, at(layout, "Risk Factors"), len(layout.text))
    assert not in_footer(pages, 0, len(layout.text))


LONG_FOOTER = "<p>Example Company, Inc. and Subsidiaries Annual Report for the Year Ended</p>"


def footed_pages(count: int, footer: str, *, first_body: str = "") -> list[str]:
    """`count` pages, each ending in the footer block, a long block and its page number."""
    blocks = []
    for number in range(1, count + 1):
        body = first_body if number == 1 else prose(f"PAGE {number}", 300)
        blocks += [body, footer, LONG_FOOTER, f"<p>{number}</p>", BREAK]
    return blocks


def test_a_block_that_recurs_at_the_bottom_of_many_pages_is_furniture_whatever_its_length() -> None:
    layout = layout_of(*footed_pages(5, "<p>Risk Factors</p>"), prose("The last page", 300))

    furniture = repeated_footers(layout)

    assert len([b for b in furniture if layout.text.startswith("Risk Factors", b)]) == 5
    assert len([b for b in furniture if layout.text.startswith("Example Company", b)]) == 5
    assert not any(layout.text.startswith("PAGE", b) for b in furniture)  # the body is not
    assert not in_footer(Pages((0, *layout.page_starts), {}), at(layout, "Risk Factors"), 10**9)


def test_a_block_that_recurs_on_too_few_pages_is_not_furniture() -> None:
    layout = layout_of(*footed_pages(4, "<p>Risk Factors</p>"))

    assert repeated_footers(layout) == frozenset()


def test_digits_do_not_make_footers_differ() -> None:
    footers = "".join(
        f"<p>MD&amp;A | Management's Discussion and Analysis | {n}</p>{BREAK}" for n in range(1, 7)
    )

    assert len(repeated_footers(layout_of(footers))) == 6


def test_a_title_in_a_long_repeated_footer_is_not_the_title_start() -> None:
    body = "<p><b>Risk Factors</b></p>" + prose("Our business") + prose("More") * 3
    layout = layout_of(*footed_pages(5, "<p>Risk Factors</p>"), body)
    headings = find_headings(layout.text, layout.block_starts)

    start = title_start(layout, RISK, headings)

    assert start is not None and start.offset == at(layout, "Risk Factors Our business")


def test_the_title_start_is_the_first_body_title_not_the_contents_or_a_page_header() -> None:
    layout = layout_of(
        "<td>Risk Factors</td><td>5</td>",
        BREAK,
        "<p>Risk Factors</p>",
        prose("BODY"),
        BREAK,
        "<p>Risk Factors</p>",  # the page header of the next page
        prose("MORE"),
    )

    start = title_start(layout, RISK, [])

    assert start == TitleStart(at(layout, "Risk Factors BODY"), "Risk Factors")


# --------------------------------------------------------------------------------------
# Pages
# --------------------------------------------------------------------------------------


def test_page_numbers_come_from_the_footers_in_sequence() -> None:
    layout = layout_of(
        "<p>Contents</p><p>Signatures 91</p>",
        BREAK,
        prose("one", 100),
        "<p>2022 FORM 10-K 3</p>",
        BREAK,
        prose("two", 100),
        "<p>4 2022 FORM 10-K</p>",
        BREAK,
        prose("three", 100),
        "<p>2022 FORM 10-K 5</p>",
    )

    pages = read_pages(layout)

    assert pages.numbers == {1: 3, 2: 4, 3: 5}  # "91" on the contents page has no neighbour
    assert pages.number_at(at(layout, "two")) == 4
    assert pages.start_of(5) == at(layout, "three")
    assert pages.start_of(9) is None
    assert pages.index_at(at(layout, "three")) == 3


def test_footer_numbers_are_short_numbers_standing_alone() -> None:
    assert footer_numbers("2022 FORM 10-K 3 $4.5 12% 1,000", 0, 31) == {3}


def test_a_number_continues_the_sequence_one_or_two_pages_away() -> None:
    footers = [{3}, set(), {5}, {91}]

    assert continues_sequence(footers, 0, 3)  # page 2 shows 5
    assert not continues_sequence(footers, 3, 91)


def test_starts_between_is_after_the_first_up_to_and_including_the_last() -> None:
    assert starts_between((0, 5, 9, 14), 0, 9) == (5, 9)


# --------------------------------------------------------------------------------------
# The end: vocabulary, precedence, nesting
# --------------------------------------------------------------------------------------


def test_a_section_ends_at_the_next_top_level_end_heading() -> None:
    layout = layout_of(
        "<p><b>Risk Factors</b></p>", prose("RISK"), "<p><b>LEGAL PROCEEDINGS</b></p>", prose("X")
    )

    assert end_by_vocabulary(context(layout, "Risk Factors")) == at(layout, "LEGAL")


def test_a_less_prominent_end_heading_is_part_of_the_section() -> None:
    layout = layout_of(
        '<p style="font-size:12pt"><b>MANAGEMENT’S DISCUSSION AND ANALYSIS</b></p>',
        prose("MDA"),
        '<p style="font-size:9pt">Forward-looking statements and more of them here</p>',
        prose("FLS"),
        '<p style="font-size:12pt">'
        "<b>REPORT OF INDEPENDENT REGISTERED PUBLIC ACCOUNTING FIRM</b></p>",
    )

    assert end_by_vocabulary(context(layout, "MANAGEMENT’S")) == at(layout, "REPORT")


def test_an_item_heading_ends_the_section_however_it_is_printed() -> None:
    layout = layout_of(
        '<p style="font-size:14pt"><b>MANAGEMENT’S DISCUSSION AND ANALYSIS</b></p>',
        prose("MDA"),
        '<p style="font-size:9pt">Item 8. Financial Statements and Supplementary Data</p>',
    )

    assert end_by_vocabulary(context(layout, "MANAGEMENT’S")) == at(layout, "Item 8")


def test_an_exact_sec_item_title_ends_the_section_however_it_is_printed() -> None:
    layout = layout_of(
        '<p style="font-size:12pt">MANAGEMENT’S DISCUSSION AND ANALYSIS</p>',
        prose("MDA"),
        '<p style="font-size:10pt"><b>SELECTED FINANCIAL DATA</b></p>',
    )

    assert end_by_vocabulary(context(layout, "MANAGEMENT’S")) == at(layout, "SELECTED")


def test_nesting_overrides_an_item_heading() -> None:
    """Decision 2: an Item block under the section's own page headers does not end it."""
    layout = layout_of(
        "<p><b>Management’s Discussion and Analysis</b></p>",
        prose("MDA"),
        "<p><b>Item 7A. Quantitative and Qualitative Disclosures About Market Risk</b></p>",
        prose("MARKET", 500),
        BREAK,
        "<p><b>Management’s Discussion and Analysis</b></p>",  # the next page's header
        prose("MORE MDA"),
        "<p><b>Item 8. Financial Statements and Supplementary Data</b></p>",
    )
    ends = context(layout, "Management’s Discussion and Analysis MDA")
    item_starts = ends.item_starts

    assert is_nested(ends, at(layout, "Item 7A"))
    assert not top_level(ends, at(layout, "Item 7A"), item_starts)
    assert end_by_vocabulary(ends) == at(layout, "Item 8")


def test_only_a_header_on_a_later_page_makes_a_heading_nested() -> None:
    layout = layout_of(
        "<p><b>Management’s Discussion and Analysis</b></p>",
        prose("MDA"),
        "<p><b>Item 8. Financial Statements and Supplementary Data</b></p>",
        "<p><b>Management’s Discussion and Analysis</b></p>",  # same page: a mention, not a header
        prose("NOTES"),
    )
    ends = context(layout, "Management’s Discussion and Analysis MDA")

    assert not is_nested(ends, at(layout, "Item 8"))
    assert end_by_vocabulary(ends) == at(layout, "Item 8")


def test_an_entry_of_the_cross_reference_index_is_not_a_page_header() -> None:
    """Intel's index lists "Item 2." and then the MD&A title in a cell of its own."""

    def filing(index_title: str) -> Layout:
        return layout_of(
            *numbered_pages(
                "<p><b>Management’s Discussion and Analysis</b></p>" + prose("MDA"),
                "<p><b>Risk Factors and Other Key Information</b></p>" + prose("OTHER"),
                f"<p>{index_title}</p><p>Item 2.</p>"
                "<p>Management’s Discussion and Analysis of Financial Condition</p>"
                "<p>Pages 1 - 2</p>",
            )
        )

    indexed = context(
        filing("Form 10-Q Cross-Reference Index"), "Management’s Discussion and Analysis MDA"
    )
    header = context(filing("A repeated page"), "Management’s Discussion and Analysis MDA")

    assert not is_nested(indexed, at(indexed.layout, "Risk Factors and"))
    assert is_nested(header, at(header.layout, "Risk Factors and"))  # without an index, a header


def test_the_index_span_runs_from_the_last_index_title() -> None:
    text = "See the Cross-Reference Index. " + "x" * 20 + " Form 10-Q Cross-Reference Index Item 2."
    span = index_span(text)

    assert span is not None and text[span[0] :].startswith("Cross-Reference Index Item 2.")
    assert index_span("no such title") is None


def test_an_exact_sec_title_is_the_whole_block() -> None:
    layout = layout_of("<p>SELECTED FINANCIAL DATA</p><p>Selected financial data follow here</p>")

    assert is_sec_title("10-K", layout, 0)
    assert not is_sec_title("10-K", layout, at(layout, "Selected financial data follow"))
    assert not is_sec_title("10-Q", layout, 0)  # not a Form 10-Q Item


@pytest.mark.parametrize(
    ("candidate", "start", "prominent"),
    [
        (Look(12, True, True), Look(12, True, True), True),
        (Look(10, True, True), Look(12, False, True), False),  # smaller
        (Look(12, False, True), Look(12, True, True), False),  # plainer
        (Look(12, True, False), Look(12, True, True), False),  # not in capitals
        (Look(None, True, True), Look(12, True, True), True),  # unknown size does not count
        (None, Look(12, True, True), True),
    ],
)
def test_prominence_is_size_weight_and_capitals_all_at_least_the_title(
    candidate: Look | None, start: Look, prominent: bool
) -> None:
    assert is_prominent(candidate, start) is prominent


def test_a_heading_like_block_is_short_capitals_or_run_in() -> None:
    layout = layout_of(
        "<p>Short heading</p>",
        "<p>" + "LONG CAPITALS " * 12 + "</p>",
        "<p>Run-in title. " + "words " * 30 + "</p>",
        "<p>" + "plain words " * 15 + "</p>",
    )
    starts = layout.block_starts

    assert [is_heading_like(layout.text, starts, b) for b in starts] == [True, True, True, False]


# --------------------------------------------------------------------------------------
# The end: the cross-reference index
# --------------------------------------------------------------------------------------


def test_index_ranges_read_items_and_pages() -> None:
    text = (
        "Form 10-K Cross-Reference Index Item 1A. Risk Factors 26-33 Item 7. MD&A 8-24, 40 "
        "Item 9B. Other Information (a) 99"
    )

    assert index_ranges(text, "10-K") == {
        "1A": [(26, 33)],
        "7": [(8, 24), (40, 40)],
        "9B": [(99, 99)],
    }


def test_index_ranges_in_a_10q_switch_to_part_ii() -> None:
    text = "Cross-Reference Index Part I Item 2. MD&A 4-22 Part II Item 1A. Risk Factors 50"

    assert index_ranges(text, "10-Q") == {"I.2": [(4, 22)], "II.1A": [(50, 50)]}


def test_no_index_gives_no_ranges() -> None:
    assert index_ranges("Item 7. MD&A 8-24", "10-K") == {}


def test_merged_range_bridges_one_page_and_holds_the_start() -> None:
    assert merged_range([(18, 29), (29, 32), (34, 36), (65, 72)], 18) == (18, 36)
    assert merged_range([(18, 29)], 40) is None


def test_page_top_skips_a_table_of_contents_header() -> None:
    layout = layout_of("<p>Table of Contents</p><p>OTHER FINANCIAL DATA</p>")

    assert page_top(layout, 0) == at(layout, "OTHER")
    assert page_top(layout, len(layout.text)) is None


def numbered_pages(*pages: str) -> list[str]:
    """Each page's blocks, then a footer with its number from 1, then a page break."""
    blocks = []
    for number, content in enumerate(pages, start=1):
        blocks += [content, f"<p>2024 FORM 10-K {number}</p>", BREAK]
    return blocks


def test_the_index_puts_the_end_at_the_top_of_the_page_after_the_range() -> None:
    layout = layout_of(
        *numbered_pages(
            "<p><b>MANAGEMENT’S DISCUSSION AND ANALYSIS</b></p>" + prose("MDA"),
            prose("STILL MDA"),
            "<p><b>OTHER FINANCIAL DATA</b></p>" + prose("GRAPH"),
            "<p>Form 10-K Cross-Reference Index</p><p>Item 7. MD&amp;A 1-2</p>"
            "<p>Item 8. Financial Statements 5</p>",
        )
    )
    ends = context(layout, "MANAGEMENT’S")

    assert end_by_index(ends, "7") == at(layout, "OTHER")
    assert end_by_index(ends, "1A") is None  # not in the index


def test_a_range_wider_than_the_section_is_cut_at_the_next_items_top_level_heading() -> None:
    layout = layout_of(
        *numbered_pages(
            prose("BUSINESS"),
            "<p><b>MANAGEMENT’S DISCUSSION AND ANALYSIS</b></p>" + prose("MDA"),
            "<p><b>SELECTED FINANCIAL DATA</b></p>" + prose("DATA"),
            prose("MARKET"),
            "<p>Cross-Reference Index</p><p>Item 6. Selected 3</p><p>Item 7. MD&amp;A 1-4</p>"
            "<p>Item 8. Financial Statements 7</p>",
        )
    )

    assert end_by_index(context(layout, "MANAGEMENT’S"), "7") == at(layout, "SELECTED")


# --------------------------------------------------------------------------------------
# The contents-page tiebreaker (spec 4.6): a heading the contents lists is nested
# --------------------------------------------------------------------------------------


def row(title: str, page: str, size: int = 9) -> str:
    """A contents row as Intel and Morgan Stanley print it: the title and its page, two blocks."""
    return f'<p style="font-size:{size}pt">{title}</p><p style="font-size:{size}pt">{page}</p>'


def intc_contents() -> str:
    """Intel's contents: the MD&A row over its topics, then the next group (spec 4.6)."""
    return (
        '<p style="font-size:10pt">Management’s Discussion and Analysis</p>'
        + row("Segment Trends and Results", "24")
        + row("Non-GAAP Financial Measures", "40")
        + '<p style="font-size:10pt">Other Key Information</p>'
        + row("Controls and Procedures", "43")
    )


def test_the_rows_under_a_contents_row_are_its_subsections() -> None:
    layout = layout_of(intc_contents(), prose("BODY"))

    assert listed_under(layout, 0, layout.text.index(" Segment") + 1) == [
        "segmenttrendsandresults",
        "nongaapfinancialmeasures",
    ]


def test_the_rows_end_at_the_next_row_printed_as_prominently_as_the_header() -> None:
    """Morgan Stanley: bold rows are the top level, the plain rows between them are topics."""
    layout = layout_of(
        "<p><b>Management’s Discussion and Analysis</b></p>",
        row("Introduction", "1"),
        row("Executive Summary", "2"),
        "<p><b>Quantitative and Qualitative Disclosures about Risk</b></p>",
        row("Market Risk", "23"),
    )

    assert listed_under(layout, 0, layout.text.index(" Introduction") + 1) == [
        "introduction",
        "executivesummary",
    ]


def test_part_and_page_cells_after_the_header_are_not_subsections() -> None:
    layout = layout_of(
        "<p><b>Management’s Discussion and Analysis</b></p><p>I</p><p>2</p><p>1</p>",
        row("Introduction", "1"),
        "<p><b>Risk Factors</b></p>",
    )

    assert listed_under(layout, 0, layout.text.index(" I ") + 1) == ["introduction"]


def test_a_row_may_have_more_than_one_cell_after_its_title() -> None:
    layout = layout_of(
        "<p><b>Management’s Discussion and Analysis</b></p>",
        row("Introduction", "1") + "<p>I</p><p>2</p>",
        row("Executive Summary", "2"),
        "<p><b>Risk Factors</b></p>",
    )

    assert listed_under(layout, 0, layout.text.index(" Introduction") + 1) == [
        "introduction",
        "executivesummary",
    ]


def test_rows_printed_like_the_header_are_a_flat_list_and_list_nothing() -> None:
    layout = layout_of(
        "<p>Management’s Discussion and Analysis</p>",
        row("Liquidity and Capital Resources", "30"),
        row("Controls and Procedures", "40"),
    )

    assert listed_under(layout, 0, layout.text.index(" Liquidity") + 1) == []


def test_a_row_with_no_page_ends_the_list() -> None:
    layout = layout_of(
        '<p style="font-size:10pt">Management’s Discussion and Analysis</p>',
        row("Liquidity and Capital Resources", "30"),
        '<p style="font-size:9pt">An unnumbered line of the contents</p>',
        row("Non-GAAP Financial Measures", "40"),
    )

    assert listed_under(layout, 0, layout.text.index(" Liquidity") + 1) == [
        "liquidityandcapitalresources"
    ]


def test_a_title_of_a_few_letters_is_no_key() -> None:
    layout = layout_of(
        '<p style="font-size:10pt">Management’s Discussion and Analysis</p>',
        row("Notes", "30"),
        row("Market Risk", "31"),
    )

    assert listed_under(layout, 0, layout.text.index(" Notes") + 1) == ["marketrisk"]


def test_only_the_contents_before_the_body_title_is_read() -> None:
    layout = layout_of(
        intc_contents(),
        prose("BODY"),
        '<p style="font-size:10pt">Management’s Discussion and Analysis</p>',
        row("Quantitative Topic", "99"),
    )
    body = layout.text.rindex("Management’s Discussion")

    assert contents_subsections(layout, MDA, body) == {
        "segmenttrendsandresults",
        "nongaapfinancialmeasures",
    }
    assert contents_subsections(layout, MDA, 0) == frozenset()


def test_a_heading_the_contents_lists_is_listed_whatever_follows_its_title() -> None:
    layout = layout_of(
        "<p><b>Non-GAAP Financial Measures</b></p>",
        "<p>Non-GAAP Financial Measures In addition</p>",
    )
    ends = replace(context(layout, "Non-GAAP"), listed=frozenset({"nongaapfinancialmeasures"}))

    assert is_listed(ends, 0) and is_listed(
        ends, layout.text.index("Non-GAAP Financial Measures In")
    )
    assert not is_listed(replace(ends, listed=frozenset()), 0)


MDA_TITLE = "Management’s Discussion and Analysis"
BOLD_18 = 'style="font-size:18pt"'


def intel_shaped_filing() -> Layout:
    """Intel's shape: contents, the MD&A (bold 18 pt), the Non-GAAP topic, then the next group.

    The index gives the MD&A pages 2-3, one page short of the Non-GAAP topic on page 4.
    """
    return layout_of(
        *numbered_pages(
            intc_contents(),
            f"<p {BOLD_18}><b>{MDA_TITLE}</b></p>" + prose("MDA"),
            prose("MORE MDA"),
            '<p style="font-size:14pt"><b>Non-GAAP Financial Measures</b></p>' + prose("NONGAAP"),
            f"<p {BOLD_18}><b>Risk Factors and Other Key Information</b></p>" + prose("OTHER"),
            "<p>Form 10-Q Cross-Reference Index</p><p>Item 2. MD&amp;A Pages 2 - 3</p>",
        )
    )


def test_a_listed_heading_is_not_a_vocabulary_end() -> None:
    layout = layout_of(
        f"<p {BOLD_18}><b>{MDA_TITLE}</b></p>" + prose("MDA"),
        f"<p {BOLD_18}><b>FORWARD-LOOKING STATEMENTS</b></p>" + prose("FLS"),
        f"<p {BOLD_18}><b>Item 8. Financial Statements and Supplementary Data</b></p>",
    )
    plain = context(layout, MDA_TITLE + " MDA")
    listed = replace(plain, listed=frozenset({"forwardlookingstatements"}))

    assert end_by_vocabulary(plain) == at(layout, "FORWARD")
    assert end_by_vocabulary(listed) == at(layout, "Item 8")


def test_the_end_after_a_block_is_the_next_end_heading_not_the_one_before() -> None:
    layout = layout_of(
        f"<p {BOLD_18}><b>{MDA_TITLE}</b></p>" + prose("MDA"),
        f"<p {BOLD_18}><b>Legal Proceedings</b></p>" + prose("LEGAL"),
        f"<p {BOLD_18}><b>Item 8. Financial Statements and Supplementary Data</b></p>",
    )
    ends = context(layout, MDA_TITLE + " MDA")

    assert end_by_vocabulary(ends) == at(layout, "Legal")
    assert end_by_vocabulary(ends, after=at(layout, "Legal")) == at(layout, "Item 8")
    assert end_by_vocabulary(ends, after=at(layout, "Item 8")) is None


def test_an_end_the_index_puts_on_a_listed_heading_goes_on_to_the_next_end_heading() -> None:
    """Intel Q3 2024: the index stops a page before Non-GAAP, which the contents lists as MD&A."""
    layout = intel_shaped_filing()
    start = TitleStart(layout.text.rindex(MDA_TITLE), MDA_TITLE)

    ended = title_end("10-Q", "I.2", layout, read_pages(layout), [], start)

    assert ended == at(layout, "Risk Factors and Other")


def test_the_index_end_stands_when_the_contents_lists_no_subsections() -> None:
    """The same filing with a flat contents: the top of the page after the range ends it."""
    layout = layout_of(
        *numbered_pages(
            f"<p>{MDA_TITLE}</p>" + row("Controls and Procedures", "43", size=10),
            f"<p {BOLD_18}><b>{MDA_TITLE}</b></p>" + prose("MDA"),
            prose("MORE MDA"),
            '<p style="font-size:14pt"><b>Non-GAAP Financial Measures</b></p>' + prose("NONGAAP"),
            f"<p {BOLD_18}><b>Risk Factors and Other Key Information</b></p>" + prose("OTHER"),
            "<p>Form 10-Q Cross-Reference Index</p><p>Item 2. MD&amp;A Pages 2 - 3</p>",
        )
    )
    start = TitleStart(layout.text.rindex(MDA_TITLE), MDA_TITLE)

    ended = title_end("10-Q", "I.2", layout, read_pages(layout), [], start)

    assert ended == at(layout, "Non-GAAP Financial Measures")


def test_a_listed_heading_is_not_a_prominent_end_on_the_last_indexed_page() -> None:
    layout = layout_of(
        *numbered_pages(
            intc_contents(),
            f"<p {BOLD_18}><b>{MDA_TITLE}</b></p>" + prose("MDA"),
            f"<p {BOLD_18}><b>Non-GAAP Financial Measures</b></p>" + prose("NONGAAP"),
        )
    )
    start = TitleStart(layout.text.rindex(MDA_TITLE), MDA_TITLE)
    plain = EndContext("10-Q", layout, read_pages(layout), [], start)
    listed = replace(plain, listed=frozenset({"nongaapfinancialmeasures"}))
    non_gaap = layout.text.rindex("Non-GAAP Financial Measures")

    assert end_on_page(plain, 3, both=True) == non_gaap
    assert end_on_page(listed, 3, both=True) is None


# --------------------------------------------------------------------------------------
# find_by_title and the result
# --------------------------------------------------------------------------------------


def test_the_fallback_runs_for_not_found_and_pointer_only() -> None:
    layout = layout_of(
        "<p><b>Risk Factors</b></p>", prose("RISK"), "<p><b>Legal Proceedings</b></p>"
    )
    headings: list[Heading] = []

    for reason, found in (
        ("not_found", True),
        ("pointer", True),
        ("by_reference", False),
        ("combined", False),
        (None, False),
    ):
        by_title = find_by_title("10-K", layout, headings, {"1A": reason, "7": "by_reference"})  # type: ignore[dict-item]
        assert ("1A" in by_title) is found, reason


def test_a_title_section_under_its_floor_is_not_kept() -> None:
    layout = layout_of(
        "<p><b>Risk Factors</b></p>", prose("RISK", 500), "<p><b>Legal Proceedings</b></p>"
    )

    assert find_by_title("10-K", layout, [], {"1A": "not_found", "7": "not_found"}) == {}


def test_a_section_found_by_title_says_so_and_is_valid() -> None:
    document = (
        "<html><body><p><b>Risk Factors</b></p>"
        + prose("RISK")
        + "<p><b>Legal Proceedings</b></p>"
        + prose("LEGAL", 1_000)
        + "</body></html>"
    ).encode()

    result = parse_items(document, "10-K")
    item = next(i for i in result.items if i.item_code == "1A")

    assert item.status == "found" and item.section is not None
    assert item.section.parse_method == "section_title"
    assert item.section.parse_confidence == TITLE_CONFIDENCE
    assert item.section.title == "Risk Factors"
    assert "LEGAL" not in item.section.text
    assert not [w for w in result.warnings if w.item_code == "1A"]


def test_a_title_in_a_page_footer_is_not_the_title_start() -> None:
    layout = layout_of(
        prose("BUSINESS", 300),
        "<p>Risk Factors</p>",  # the footer of page 1
        BREAK,
        "<p>More business text follows on this page and is not a heading.</p>",
        "<p>Risk Factors</p>",
        prose("RISK"),
    )

    start = title_start(layout, RISK, [])

    assert start is not None and start.offset == at(layout, "Risk Factors RISK")


def test_with_no_end_heading_the_vocabulary_rule_gives_nothing() -> None:
    layout = layout_of("<p><b>Risk Factors</b></p>", prose("RISK"))

    assert end_by_vocabulary(context(layout, "Risk Factors")) is None


def test_an_index_range_that_does_not_hold_the_start_page_is_not_used() -> None:
    layout = layout_of(
        *numbered_pages(
            "<p><b>MANAGEMENT’S DISCUSSION AND ANALYSIS</b></p>" + prose("MDA"),
            prose("MORE"),
            "<p>Cross-Reference Index</p><p>Item 7. MD&amp;A 8-9</p><p>Item 8. Statements 20</p>",
        )
    )

    assert end_by_index(context(layout, "MANAGEMENT’S"), "7") is None


def test_a_wide_range_with_no_top_level_item_inside_ends_on_its_last_page() -> None:
    layout = layout_of(
        *numbered_pages(
            prose("BUSINESS"),
            "<p><b>MANAGEMENT’S DISCUSSION AND ANALYSIS</b></p>" + prose("MDA"),
            prose("STILL MDA"),
            "<p><b>OTHER FINANCIAL DATA</b></p>" + prose("GRAPH"),
            "<p>Cross-Reference Index</p><p>Item 6. Reserved 3</p><p>Item 7. MD&amp;A 1-3</p>"
            "<p>Item 8. Statements 9</p>",
        )
    )

    assert end_by_index(context(layout, "MANAGEMENT’S"), "7") == at(layout, "OTHER")


def test_an_index_entry_of_one_page_and_no_range_is_a_start_page_only() -> None:
    assert is_start_page_only([(8, 8)])
    assert is_start_page_only([(8, 8), (8, 8)])  # the same page twice is still one page
    assert not is_start_page_only([(8, 9)])
    assert not is_start_page_only([(3, 3), (27, 27)])  # a list of topics, not a single page


def test_a_start_page_only_entry_ends_at_the_next_items_start_page() -> None:
    layout = layout_of(
        *numbered_pages(
            "<p><b>MANAGEMENT’S DISCUSSION AND ANALYSIS</b></p>" + prose("MDA"),
            prose("STILL MDA"),
            prose("MORE MDA"),
            "<p><b>OTHER FINANCIAL DATA</b></p>" + prose("GRAPH"),
            "<p>Cross-Reference Index</p><p>Item 7. MD&amp;A Page 1</p>"
            "<p>Item 8. Financial Statements Page 4</p>",
        )
    )

    assert end_by_index(context(layout, "MANAGEMENT’S"), "7") == at(layout, "OTHER")


def test_an_item_on_a_page_without_an_end_heading_is_nested_in_a_start_page_only_section() -> None:
    layout = layout_of(
        *numbered_pages(
            "<p><b>MANAGEMENT’S DISCUSSION AND ANALYSIS</b></p>" + prose("MDA"),
            prose("THE MARKET RISK DISCUSSION IS HERE WITHOUT A HEADING"),
            "<p><b>LEGAL PROCEEDINGS</b></p>" + prose("LEGAL"),
            "<p>Cross-Reference Index</p><p>Item 7. MD&amp;A Page 1</p>"
            "<p>Item 7A. Market Risk Page 2</p><p>Item 8. Statements Page 3</p>",
        )
    )

    assert end_by_index(context(layout, "MANAGEMENT’S"), "7") == at(layout, "LEGAL")


def test_a_start_page_only_entry_with_no_later_item_heading_gives_no_end() -> None:
    layout = layout_of(
        *numbered_pages(
            "<p><b>MANAGEMENT’S DISCUSSION AND ANALYSIS</b></p>" + prose("MDA"),
            prose("MORE"),
            "<p>Cross-Reference Index</p><p>Item 7. MD&amp;A Page 1</p>"
            "<p>Item 8. Statements Page 2</p>",
        )
    )

    assert end_by_index(context(layout, "MANAGEMENT’S"), "7") is None


def test_a_heading_section_is_cut_where_a_title_section_starts_inside_it() -> None:
    market = Candidate(Heading(100, ("7A",), "Quantitative"), 9_000)
    business = Candidate(Heading(0, ("1",), "Business"), 100)
    mda = Candidate(Heading(400, (), "COMBINED MANAGEMENT'S DISCUSSION AND ANALYSIS"), 8_000)

    cut = cut_at_titles({"7A": market, "1": business}, {"7": mda})

    assert cut["7A"].end == 400
    assert cut["1"] == business  # the title section does not start inside it


def test_validate_gives_each_item_its_reason() -> None:
    text = "Item 1. Business " + "x" * 3_000 + " Item 1A. Risk Factors See Item 7. "
    business = Candidate(Heading(0, ("1",), "Business"), 3_017)
    risk = Candidate(Heading(3_018, ("1A",), "Risk Factors"), len(text))

    reasons = validate("10-K", {"1": business, "1A": risk}, text)

    assert reasons == {
        "1": None,
        "1A": "pointer",
        "7": "not_found",
        "7A": "not_found",
        "8": "not_found",
    }


def test_an_item_7a_heading_before_the_mda_title_is_a_pointer_not_the_mda() -> None:
    """Southern Company: the Item 7 and 7A headings, then the combined MD&A, then Item 8."""
    document = (
        "<html><body>"
        "<p><b>Item 7. Management's Discussion and Analysis</b></p>"
        "<p><b>Item 7A. Quantitative and Qualitative Disclosures About Market Risk</b></p>"
        "<p>See MANAGEMENT'S DISCUSSION AND ANALYSIS - Market Price Risk herein.</p>"
        "<p><b>COMBINED MANAGEMENT'S DISCUSSION AND ANALYSIS</b></p>"
        + prose("MDA")
        + "<p><b>Item 8. Financial Statements and Supplementary Data</b></p>"
        + prose("STATEMENTS")
        + "</body></html>"
    ).encode()

    result = parse_items(document, "10-K")
    status = {item.item_code: item.status for item in result.items}

    assert status["7"] == "found" and status["7A"] == "pointer"
    mda = next(item.section for item in result.items if item.item_code == "7")
    assert mda is not None and mda.title == "COMBINED MANAGEMENT'S DISCUSSION AND ANALYSIS"


def test_a_filing_with_neither_headings_nor_titles_is_unreadable() -> None:
    result = parse_items(b"<html><body><p>Nothing here.</p></body></html>", "10-K")

    assert [w.code for w in result.warnings] == ["unreadable"]
