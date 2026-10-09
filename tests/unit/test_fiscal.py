"""Fiscal year and period of a filing (spec xbrl-facts.md 7): tags, validation, fallback."""

from datetime import date

import pytest
import yaml

from marketlens.ingestion.fiscal import (
    CoverTags,
    FiscalLabel,
    LabelledFiling,
    fiscal_label,
    label_from_facts,
    nominal_year,
    nominal_year_end,
    parse_year_end,
    read_cover_tags,
    repair_quarter_labels,
)
from tests.helpers import FILINGS_FIXTURES, FilingDocuments

EXPECTED = yaml.safe_load((FILINGS_FIXTURES / "expected_fiscal.yaml").read_text())["documents"]


def tag(name: str, content: str, extra: str = "") -> bytes:
    attributes = f'name="dei:{name}" contextRef="c1"{extra}'
    return f"<ix:nonNumeric {attributes}>{content}</ix:nonNumeric>".encode()


# --------------------------------------------------------------------------------------
# The 33 real documents
# --------------------------------------------------------------------------------------


@pytest.mark.parametrize("doc_id", sorted(EXPECTED))
def test_each_fixture_gives_the_tags_that_were_read_by_eye(
    filing_documents: FilingDocuments, doc_id: str
) -> None:
    tags = read_cover_tags(filing_documents.read(doc_id))
    want = EXPECTED[doc_id]

    assert (tags.fiscal_year, tags.fiscal_period) == (want["fiscal_year"], want["fiscal_period"])
    assert tags.year_end == (tuple(want["year_end"]) if want["year_end"] else None)
    assert (nominal_year_end(tags.year_end) if tags.year_end else None) == want["nominal"]


def test_the_fixtures_cover_every_period_and_both_forms_and_the_untagged_cases() -> None:
    periods = {v["fiscal_period"] for v in EXPECTED.values()}

    assert periods == {"FY", "Q1", "Q2", "Q3", None}
    assert sum(v["fiscal_year"] is None for v in EXPECTED.values()) == 11
    assert len(EXPECTED) == 33


def test_a_document_with_a_type_but_no_fiscal_tags_is_untagged(
    filing_documents: FilingDocuments,
) -> None:
    # rtx-10k-2020-02-06: the cover has a document type and a period end, no fiscal focus.
    tags = read_cover_tags(filing_documents.read("rtx-10k-2020-02-06"))

    assert tags.document_type == "10-K"
    assert (tags.fiscal_year, tags.fiscal_period, tags.year_end) == (None, None, None)


# --------------------------------------------------------------------------------------
# read_cover_tags on small documents
# --------------------------------------------------------------------------------------


def test_the_tags_are_read_whatever_their_attribute_order_or_case() -> None:
    document = (
        b'<ix:nonnumeric id="x" name="dei:DocumentType" format="x">10-K</ix:nonnumeric>'
        + b"<IX:NONNUMERIC contextRef='c' name='dei:DocumentFiscalYearFocus'>2024</IX:NONNUMERIC>"
        + tag("DocumentFiscalPeriodFocus", "fy")
    )

    assert read_cover_tags(document) == CoverTags("10-K", 2024, "FY", None)


def test_markup_inside_a_tag_is_removed_and_entities_decoded() -> None:
    document = tag("CurrentFiscalYearEndDate", "<span>December&#160;31</span>") + tag(
        "DocumentFiscalYearFocus", "<span>20</span><span>24</span>"
    )

    tags = read_cover_tags(document)

    assert (tags.fiscal_year, tags.year_end) == (2024, (12, 31))


@pytest.mark.parametrize("content", ["FY2024", "24", "20244", "", "twenty"])
def test_a_fiscal_year_is_exactly_four_digits(content: str) -> None:
    assert read_cover_tags(tag("DocumentFiscalYearFocus", content)).fiscal_year is None


def test_a_document_without_tags_gives_none_everywhere() -> None:
    assert read_cover_tags(b"<html><body>Nothing</body></html>") == CoverTags(
        None, None, None, None
    )


def test_only_the_first_four_megabytes_are_read() -> None:
    document = b" " * 4_000_000 + tag("DocumentFiscalYearFocus", "2024")

    assert read_cover_tags(document).fiscal_year is None


# --------------------------------------------------------------------------------------
# The year end
# --------------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("text", "want"),
    [
        ("--12-31", (12, 31)),
        ("--11-02", (11, 2)),
        ("12/31", (12, 31)),
        ("8/31", (8, 31)),
        ("1/3", (1, 3)),
        ("12-27", (12, 27)),
        ("December 31", (12, 31)),
        ("january 26", (1, 26)),
        ("Sept. 28", None),  # an abbreviation is not a month name here
        ("September 28", (9, 28)),
        ("13/01", None),
        ("2/30", None),
        ("--02-29", (2, 29)),
        ("soon", None),
        ("", None),
    ],
)
def test_the_year_end_in_each_form_filers_print(text: str, want: tuple[int, int] | None) -> None:
    assert parse_year_end(text) == want


@pytest.mark.parametrize(
    ("year_end", "want"),
    [
        ((9, 3), "0831"),  # Costco: the Sunday after the month end
        ((8, 28), "0831"),
        ((1, 3), "1231"),  # Johnson & Johnson
        ((12, 28), "1231"),
        ((9, 24), "0930"),  # Apple: six days before is still September's end
        ((9, 23), "0923"),  # seven days before is not
        ((9, 4), "0831"),
        ((9, 5), "0905"),  # five days after is not
        ((2, 25), "0228"),
        ((12, 31), "1231"),
        ((6, 15), "0615"),
    ],
)
def test_a_52_53_week_year_end_is_its_nominal_month_end(
    year_end: tuple[int, int], want: str
) -> None:
    assert nominal_year_end(year_end) == want


# --------------------------------------------------------------------------------------
# Validation
# --------------------------------------------------------------------------------------

END = date(2024, 9, 28)


@pytest.mark.parametrize(
    ("form", "year", "period", "want"),
    [
        ("10-K", 2024, "FY", FiscalLabel(2024, "FY")),
        ("10-K", 2024, "Q4", FiscalLabel(2024, "FY")),  # Costco's 2019 10-K, in companyfacts
        ("10-Q", 2025, "Q1", FiscalLabel(2025, "Q1")),  # fiscal 2025 begins before 2025 ends
        ("10-Q", 2024, "Q3", FiscalLabel(2024, "Q3")),
    ],
)
def test_a_label_the_form_allows_is_accepted(
    form: str, year: int, period: str, want: FiscalLabel
) -> None:
    assert fiscal_label(form, END, year, period) == (want, None)


@pytest.mark.parametrize(
    ("form", "year", "period", "reason"),
    [
        ("10-K", None, None, "no_label"),
        ("10-K", 2024, None, "half_label"),
        ("10-K", None, "FY", "half_label"),
        ("10-K", 2024, "Q1", "fiscal_tag_mismatch"),
        ("10-Q", 2024, "FY", "fiscal_tag_mismatch"),
        ("10-Q", 2024, "Q4", "fiscal_tag_mismatch"),
        ("10-Q", 2024, "H1", "fiscal_tag_mismatch"),
        ("8-K", 2024, "Q1", "form_has_no_label"),
        ("10-K", 1999, "FY", "fiscal_year_implausible"),
        ("10-K", 2101, "FY", "fiscal_year_implausible"),
        ("10-K", 2027, "FY", "fiscal_year_far_from_period"),
    ],
)
def test_a_label_the_form_cannot_have_is_rejected_with_a_reason(
    form: str, year: int | None, period: str | None, reason: str
) -> None:
    assert fiscal_label(form, END, year, period) == (None, reason)


def test_without_a_period_end_the_distance_check_is_skipped() -> None:
    assert fiscal_label("10-K", None, 2027, "FY").label == FiscalLabel(2027, "FY")


# --------------------------------------------------------------------------------------
# The fallback
# --------------------------------------------------------------------------------------


def test_the_most_common_pair_of_the_filings_facts_is_its_label() -> None:
    rows = [(2024, "FY")] * 5 + [(2023, "FY")] * 2 + [(None, None)] * 9

    assert label_from_facts("10-K", END, rows) == (FiscalLabel(2024, "FY"), None)


def test_a_q4_in_the_facts_of_a_10k_is_a_fy() -> None:
    assert label_from_facts("10-K", END, [(2024, "Q4")]).label == FiscalLabel(2024, "FY")


def test_a_tie_goes_to_the_later_year() -> None:
    assert label_from_facts("10-K", END, [(2023, "FY"), (2024, "FY")]).label == FiscalLabel(
        2024, "FY"
    )


def test_rows_with_half_a_label_do_not_vote() -> None:
    assert label_from_facts("10-K", END, [(2024, None), (None, "FY")]) == (None, "no_facts")


def test_no_rows_is_no_facts() -> None:
    assert label_from_facts("10-Q", END, []) == (None, "no_facts")


def test_the_facts_label_is_validated_like_a_tag() -> None:
    assert label_from_facts("10-Q", END, [(2024, "FY")]) == (None, "fiscal_tag_mismatch")


# --------------------------------------------------------------------------------------
# Repairing the facts' labels of untagged 10-Qs
# --------------------------------------------------------------------------------------


def filing(acc: str, form: str, end: date, year: int | None, period: str | None) -> LabelledFiling:
    label = FiscalLabel(year, period) if year is not None and period is not None else None
    return LabelledFiling(acc, form, end, label)


def test_a_10q_takes_its_year_from_the_next_10k_and_its_quarter_from_the_months_to_it() -> None:
    # NVIDIA, fiscal 2021 (year ended 2021-01-31): the SEC labelled the first two quarters 2020.
    filings = [
        filing("k20", "10-K", date(2020, 1, 26), 2020, "FY"),
        filing("q1", "10-Q", date(2020, 4, 26), 2020, "Q1"),
        filing("q2", "10-Q", date(2020, 7, 26), 2020, "Q2"),
        filing("q3", "10-Q", date(2020, 10, 25), 2021, "Q3"),
        filing("k21", "10-K", date(2021, 1, 31), 2021, "FY"),
    ]

    assert repair_quarter_labels(filings) == {
        "q1": FiscalLabel(2021, "Q1"),
        "q2": FiscalLabel(2021, "Q2"),
    }


def test_after_the_last_10k_the_year_is_the_previous_one_plus_one() -> None:
    filings = [
        filing("k", "10-K", date(2025, 1, 26), 2025, "FY"),
        filing("q1", "10-Q", date(2025, 4, 27), 2025, "Q1"),
        filing("q3", "10-Q", date(2025, 10, 26), 2026, "Q3"),
    ]

    assert repair_quarter_labels(filings) == {"q1": FiscalLabel(2026, "Q1")}


def test_a_wrong_label_is_repaired_whoever_wrote_it_and_a_missing_one_is_filled() -> None:
    # GE tagged its first-quarter 2020 10-Q as 2019 Q3; NVIDIA's own tags said fiscal 2020 for 2021.
    filings = [
        filing("k", "10-K", date(2021, 1, 31), 2021, "FY"),
        filing("mistagged", "10-Q", date(2020, 4, 26), 2020, "Q1"),
        filing("blank", "10-Q", date(2020, 7, 26), None, None),
    ]

    assert repair_quarter_labels(filings) == {
        "mistagged": FiscalLabel(2021, "Q1"),
        "blank": FiscalLabel(2021, "Q2"),
    }


def annual_run(
    ends: list[date], offset: int, wrong: dict[int, int] | None = None
) -> list[LabelledFiling]:
    """10-Ks ending on `ends`, each labelled with the nominal year of its end plus `offset`."""
    wrong = wrong or {}
    return [
        filing(f"k{i}", "10-K", end, wrong.get(i, nominal_year(end) + offset), "FY")
        for i, end in enumerate(ends)
    ]


WALMART_ENDS = [date(2019, 1, 31), date(2020, 1, 31), date(2021, 1, 31), date(2022, 1, 31)]
TJX_ENDS = [date(2018, 2, 3), date(2019, 2, 2), date(2020, 2, 1), date(2021, 1, 30)]
HOME_DEPOT_ENDS = [date(2019, 2, 3), date(2020, 2, 2), date(2021, 1, 31), date(2022, 1, 30)]
TARGET_ENDS = [date(2019, 2, 2), date(2020, 2, 1), date(2021, 1, 30), date(2022, 1, 29)]


@pytest.mark.parametrize(
    ("ends", "offset"),
    [
        pytest.param(WALMART_ENDS, 0, id="Walmart names the year by its end"),
        pytest.param(TJX_ENDS, 0, id="TJX names the year by its end"),
        pytest.param(HOME_DEPOT_ENDS, -1, id="Home Depot names the year by its start"),
        pytest.param(TARGET_ENDS, -1, id="Target names the year by its start"),
    ],
)
def test_a_10k_that_breaks_its_companys_naming_convention_gets_the_label_the_convention_gives(
    ends: list[date], offset: int
) -> None:
    year = nominal_year(ends[1]) + offset

    assert repair_quarter_labels(annual_run(ends, offset)) == {}  # every label follows it
    assert repair_quarter_labels(annual_run(ends, offset, {1: year - 1})) == {
        "k1": FiscalLabel(year, "FY")
    }


def test_the_same_label_is_right_for_one_convention_and_wrong_for_the_other() -> None:
    # Fiscal 2018 for a year ending in February 2019: Home Depot's name for it, a mistake at TJX.
    start_year_filer = annual_run(HOME_DEPOT_ENDS, -1)
    end_year_filer = annual_run(TJX_ENDS, 0)
    end_year_filer[1] = filing("k1", "10-K", date(2019, 2, 2), 2018, "FY")

    assert start_year_filer[0].label == FiscalLabel(2018, "FY")
    assert repair_quarter_labels(start_year_filer) == {}
    assert repair_quarter_labels(end_year_filer) == {"k1": FiscalLabel(2019, "FY")}


def test_a_repaired_10k_also_dates_the_10qs_before_it() -> None:
    # TJX: the 10-K for the year to 2019-02-02 said 2018; its 10-Qs follow the repaired year.
    ks = annual_run(TJX_ENDS, 0, {1: 2018})
    q = filing("q3", "10-Q", date(2018, 11, 3), 2019, "Q3")

    assert repair_quarter_labels([*ks, q]) == {"k1": FiscalLabel(2019, "FY")}
    assert repair_quarter_labels([*ks, filing("q3", "10-Q", date(2018, 11, 3), 2018, "Q3")]) == {
        "k1": FiscalLabel(2019, "FY"),
        "q3": FiscalLabel(2019, "Q3"),
    }


def test_the_52_week_edges_of_a_year_end_do_not_move_its_nominal_year() -> None:
    assert nominal_year(date(2022, 1, 1)) == 2021  # a 53-week December year
    assert nominal_year(date(2021, 12, 25)) == 2021
    assert nominal_year(date(2019, 2, 2)) == 2019 and nominal_year(date(2020, 9, 26)) == 2020


def test_a_10k_is_left_alone_without_three_labelled_ones_or_a_majority_convention() -> None:
    two = annual_run(WALMART_ENDS[:2], 0, {1: 2099})
    split = [  # two years name by the end, two by the start: no convention to enforce
        *annual_run(WALMART_ENDS[:2], 0),
        *[f._replace(accession_no=f"x{i}") for i, f in enumerate(annual_run(WALMART_ENDS[2:], -1))],
    ]
    unlabelled = [filing(f"u{i}", "10-K", e, None, None) for i, e in enumerate(WALMART_ENDS)]

    assert repair_quarter_labels(two) == {}
    assert repair_quarter_labels(split) == {}
    assert repair_quarter_labels(unlabelled) == {}


def test_without_a_neighbouring_labelled_10k_or_with_an_odd_gap_nothing_is_repaired() -> None:
    lonely = [filing("q", "10-Q", date(2020, 4, 26), 2020, "Q1")]
    odd_gap = [
        filing("k", "10-K", date(2021, 1, 31), 2021, "FY"),
        filing("q", "10-Q", date(2020, 12, 20), 2020, "Q3"),  # one month before the year end
    ]
    unlabelled_k = [
        filing("k", "10-K", date(2021, 1, 31), None, None),
        filing("q", "10-Q", date(2020, 4, 26), 2020, "Q1"),
    ]

    assert repair_quarter_labels(lonely) == repair_quarter_labels(odd_gap) == {}
    assert repair_quarter_labels(unlabelled_k) == {}


def test_a_correct_facts_label_is_left_alone() -> None:
    filings = [
        filing("k", "10-K", date(2021, 1, 31), 2021, "FY"),
        filing("q3", "10-Q", date(2020, 10, 25), 2021, "Q3"),
    ]

    assert repair_quarter_labels(filings) == {}


def test_52_and_53_week_years_round_to_the_same_quarter() -> None:
    for year_end, q1_end in (
        (date(2024, 9, 28), date(2023, 12, 30)),
        (date(2023, 9, 30), date(2022, 12, 31)),
    ):
        filings = [
            filing("k", "10-K", year_end, year_end.year, "FY"),
            filing("q1", "10-Q", q1_end, 1900, "Q1"),
        ]
        assert repair_quarter_labels(filings) == {"q1": FiscalLabel(year_end.year, "Q1")}
