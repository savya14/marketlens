"""scripts/heading_scan.py: the two heading scans and the report, on pages and the fixtures."""

import importlib.util
from pathlib import Path
from types import ModuleType

import pytest

from marketlens.ingestion.parsers.text import visible_text
from tests.helpers import ROOT, FilingDocuments

SCRIPT = ROOT / "scripts" / "heading_scan.py"


def load_script() -> ModuleType:
    spec = importlib.util.spec_from_file_location("heading_scan", SCRIPT)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


scan = load_script()


def filler(marker: str, chars: int) -> str:
    sentence = " The company describes this matter in some detail for the readers of this report."
    return marker + (sentence * (chars // len(sentence) + 1))[:chars]


def page(*blocks: str) -> str:
    return "<html><head><title>Form</title></head><body>" + "".join(blocks) + "</body></html>"


def block(text: str) -> str:
    return f"<p>{text}</p>"


# --------------------------------------------------------------------------------------
# document_lines
# --------------------------------------------------------------------------------------


def test_lines_are_cut_at_block_tags_and_whitespace_is_collapsed() -> None:
    html = page("<p>Item  1A.\n Risk\xa0Factors</p><div>Second   line</div>First<br>Third")

    assert scan.document_lines(html) == ["Item 1A. Risk Factors", "Second line", "First", "Third"]


def test_table_cells_are_marked_and_a_lone_mark_is_not_a_line() -> None:
    html = page("<table><tr><td>Item 7.</td><td>Management</td></tr><tr><td></td></tr></table>")

    assert scan.document_lines(html) == ["| Item 7. | Management"]


def test_hidden_content_scripts_and_the_xbrl_header_are_left_out() -> None:
    html = page(
        '<div style="display: none">HIDDEN</div><script>var x = 1</script><style>p {}</style>',
        "<ix:header>HEADERDATA</ix:header>",
        block("Visible"),
    )

    assert scan.document_lines(html) == ["Visible"]


def test_a_stray_closing_tag_does_not_break_the_scan() -> None:
    assert scan.document_lines(page("</span><p>Item 8. Statements</p>")) == ["Item 8. Statements"]


# --------------------------------------------------------------------------------------
# scan_10k
# --------------------------------------------------------------------------------------


def annual_report(*, one_a: int = 5_000, seven: int = 8_000, contents: bool = False) -> str:
    toc = (
        "<table><tr><td>Item 1A. Risk Factors</td><td>9</td></tr>"
        "<tr><td>Item 1B. Unresolved Staff Comments</td><td>20</td></tr>"
        "<tr><td>Item 7. Management's Discussion</td><td>30</td></tr>"
        "<tr><td>Item 7A. Market Risk</td><td>41</td></tr></table>"
        if contents
        else ""
    )
    return page(
        toc,
        block("Item 1. Business"),
        block(filler("BUSINESS", 5_000)),
        block("Item 1A. Risk Factors"),
        block(filler("RISK", one_a)),
        block("Item 1B. Unresolved Staff Comments"),
        block("None."),
        block("Item 7. Management's Discussion and Analysis"),
        block(filler("MDA", seven)),
        block("Item 7A. Quantitative and Qualitative Disclosures About Market Risk"),
        block("Item 8. Financial Statements"),
    )


def test_a_10k_with_both_bodies_is_covered_and_sized() -> None:
    result = scan.scan_10k(annual_report())

    assert result.covered
    assert 5_000 < result.item_1a < 5_100  # the heading line and the body, to Item 1B
    assert 8_000 < result.item_7 < 8_100  # to Item 7A


def test_a_contents_entry_does_not_hide_the_body() -> None:
    result = scan.scan_10k(annual_report(contents=True))

    assert result.covered
    assert result.item_1a > 5_000


@pytest.mark.parametrize(
    ("one_a", "seven", "covered"),
    [
        (1_974, 8_000, False),  # the size is the heading line plus the body: 21 + 4 + 1,974 = 1,999
        (1_975, 8_000, True),  # ... and 2,000 is enough
        (5_000, 2_952, False),  # Item 7: 44 + 3 + 2,952 = 2,999
        (5_000, 2_953, True),  # ... and 3,000 is enough
    ],
)
def test_the_size_limits_are_2000_for_item_1a_and_3000_for_item_7(
    one_a: int, seven: int, covered: bool
) -> None:
    assert scan.scan_10k(annual_report(one_a=one_a, seven=seven)).covered is covered


def test_a_10k_without_item_headings_is_a_miss_with_sizes_of_zero() -> None:
    html = page("<h2>Risk Factors</h2>", block(filler("RISK", 9_000)))

    result = scan.scan_10k(html)

    assert (result.item_1a, result.item_7, result.covered) == (0, 0, False)


def test_item_7_ends_only_at_item_7a_or_item_8_and_item_1a_at_1b_1c_or_2() -> None:
    html = page(
        block("Item 7. Management's Discussion"),
        block(filler("MDA", 4_000)),
        block("Item 9. Changes in and Disagreements"),  # not an ender for Item 7
        block("Item 1A. Risk Factors"),
        block(filler("RISK", 4_000)),
        block("Item 3. Legal Proceedings"),  # not an ender for Item 1A
    )

    result = scan.scan_10k(html)

    assert (result.item_1a, result.item_7) == (0, 0)  # neither runs to an ender


def test_a_heading_is_a_line_that_begins_with_the_item_and_a_mention_is_not() -> None:
    html = page(
        block("For the risks, see Item 1A. Risk Factors in this report."),
        block(filler("TEXT", 6_000)),
        block("Item 1B. Unresolved Staff Comments"),
    )

    assert scan.scan_10k(html).item_1a == 0


@pytest.mark.parametrize("heading", ["ITEM 1A.", "item 1a", "Item1A", "| Item 1A"])
def test_headings_are_found_in_any_case_and_after_a_cell_mark(heading: str) -> None:
    html = page(
        block(f"{heading} Risk Factors"),
        block(filler("RISK", 3_000)),
        block("Item 1B. Unresolved Staff Comments"),
    )

    assert scan.scan_10k(html).item_1a > 3_000


# --------------------------------------------------------------------------------------
# scan_10q
# --------------------------------------------------------------------------------------

MDA_HEADING = (
    "Item 2. Management's Discussion and Analysis of Financial Condition and Results of Operations"
)
MARKET_HEADING = "Item 3. Quantitative and Qualitative Disclosures About Market Risk"
CONTROLS_HEADING = "Item 4. Controls and Procedures"


def quarterly(*blocks: str) -> str:
    return visible_text(page(*blocks).encode())


def test_a_10q_gap_is_measured_from_item_2_to_item_3() -> None:
    text = quarterly(
        block(MDA_HEADING), block(filler("MDA", 6_000)), block(MARKET_HEADING), block("None.")
    )

    assert 6_000 < scan.scan_10q(text) < 6_100


def test_a_10q_with_no_item_3_ends_at_item_4_as_philip_morris_does() -> None:
    text = quarterly(
        block(MDA_HEADING), block(filler("MDA", 6_000)), block(CONTROLS_HEADING), block("None.")
    )

    assert scan.scan_10q(text) > 6_000


def test_the_nearer_of_item_3_and_item_4_ends_item_2() -> None:
    text = quarterly(
        block(MDA_HEADING),
        block(filler("MDA", 4_000)),
        block(CONTROLS_HEADING),
        block(filler("CONTROLS", 9_000)),
        block(MARKET_HEADING),
    )

    assert 4_000 < scan.scan_10q(text) < 4_200


def test_a_10q_item_2_with_nothing_after_it_has_no_gap() -> None:
    assert scan.scan_10q(quarterly(block(MDA_HEADING), block(filler("MDA", 6_000)))) == 0


def test_a_mention_of_item_2_is_not_a_heading() -> None:
    text = quarterly(
        block("For the discussion, see " + MDA_HEADING + " earlier in this report."),
        block(filler("TEXT", 6_000)),
        block(MARKET_HEADING),
    )

    assert scan.scan_10q(text) == 0


def test_the_best_item_2_counts_so_the_contents_entry_does_not_hide_it() -> None:
    text = quarterly(
        f"<table><tr><td>{MDA_HEADING}</td><td>20</td></tr><tr><td>{MARKET_HEADING}</td><td>31</td></tr></table>",
        block(MDA_HEADING),
        block(filler("MDA", 5_000)),
        block(MARKET_HEADING),
    )

    assert scan.scan_10q(text) > 5_000


@pytest.mark.parametrize("html", ["", "<html></html>", "Item 2"])
def test_a_10q_without_headings_has_no_gap(html: str) -> None:
    assert scan.scan_10q(quarterly(html)) == 0


# --------------------------------------------------------------------------------------
# scan_filing and report
# --------------------------------------------------------------------------------------


def filing(tmp_path: Path, html: str, form: str, ticker: str = "AAA") -> object:
    path = tmp_path / f"{ticker}-{form}.htm"
    path.write_text(html)
    return scan.Filing(ticker, form, "2024-02-01", "0000000000-24-000001", path)


def test_scan_filing_reads_the_document_with_the_scan_of_its_form(tmp_path: Path) -> None:
    ten_k = scan.scan_filing(filing(tmp_path, annual_report(), "10-K"))
    ten_q = scan.scan_filing(
        filing(
            tmp_path,
            page(block(MDA_HEADING), block(filler("M", 500)), block(MARKET_HEADING)),
            "10-Q",
        )
    )

    assert ten_k.covered and "Item 1A 5,0" in ten_k.detail
    assert not ten_q.covered and "Part I Item 2 5" in ten_q.detail


def outcomes(tmp_path: Path) -> list[object]:
    good, bad = annual_report(), page(block("nothing here"))
    return [
        scan.scan_filing(filing(tmp_path, good, "10-K", "AAA")),
        scan.scan_filing(filing(tmp_path, bad, "10-K", "BBB")),
        scan.scan_filing(filing(tmp_path, bad, "10-K", "CCC")),
        scan.scan_filing(filing(tmp_path, good, "10-K", "DDD")),
    ]


def test_the_report_gives_the_rate_and_the_misses_by_company(tmp_path: Path) -> None:
    text = scan.report("10-K", outcomes(tmp_path), list_misses=False)

    first, *rest = text.splitlines()
    assert first.startswith("10-K: 2 of 4 downloaded filings have an Item 1A of 2,000")
    assert "(50.0%); 2 do not." in first
    assert [line.split() for line in rest] == [["BBB", "1", "of", "1"], ["CCC", "1", "of", "1"]]


def test_the_report_can_list_every_miss_with_what_was_measured(tmp_path: Path) -> None:
    text = scan.report("10-K", outcomes(tmp_path), list_misses=True)

    misses = [line for line in text.splitlines() if line.startswith("  miss")]
    assert len(misses) == 2
    assert "BBB" in misses[0] and "Item 1A 0, Item 7 0 characters" in misses[0]


def test_the_most_missed_company_is_listed_first_and_ties_by_name(tmp_path: Path) -> None:
    bad = page(block("nothing"))
    rows = [scan.scan_filing(filing(tmp_path, bad, "10-K", t)) for t in ("ZZZ", "AAA", "AAA")]

    lines = scan.report("10-K", rows, list_misses=False).splitlines()[1:]

    assert [line.split()[0] for line in lines] == ["AAA", "ZZZ"]


def test_a_report_on_no_filings_does_not_divide_by_zero() -> None:
    assert scan.percent(0, 0) == "n/a"
    assert scan.report("10-Q", [], list_misses=False).startswith("10-Q: 0 of 0")


# --------------------------------------------------------------------------------------
# The fixtures: the scans agree with what the labels say about headings
# --------------------------------------------------------------------------------------

TEN_K_MISSES = {
    "ge-10k-2019-02-26",
    "ge-10k-2023-02-10",
    "ge-10k-2025-02-03",
    "intc-10k-2026-01-23",
    "cvx-10k-2026-02-24",  # the Item 7, 7A, 8 headings are pointers; the MD&A is elsewhere
    "etn-10k-2026-02-26",
    "de-10k-2025-12-18",
    "jpm-10k-2020-02-25",  # its Item 7 is a one-line pointer
    "mcd-10k-2020-02-26",
    "ms-10k-2019-02-26",
    "rtx-10k-2019-02-07",  # Items 7, 7A, 8 by reference
    "rtx-10k-2020-02-06",
    "so-10k-2023-02-16",  # the Item 7 heading is followed by the Item 7A heading
    "vz-10k-2019-02-15",
}
TEN_Q_MISSES = {"ge-10q-2024-04-23", "jpm-10q-2019-11-04", "ms-10q-2019-05-03"}


def test_the_scans_miss_exactly_the_fixtures_without_usable_headings(
    filing_documents: FilingDocuments,
) -> None:
    missed = set()
    for doc_id, entry in filing_documents.entries.items():
        if entry["form"] == "10-K":
            covered = scan.scan_10k(
                filing_documents.read(doc_id).decode("utf-8", "replace")
            ).covered
        else:
            covered = scan.scan_10q(filing_documents.text(doc_id)) >= scan.MIN_MDA_10Q
        if not covered:
            missed.add(doc_id)

    assert missed == TEN_K_MISSES | TEN_Q_MISSES
