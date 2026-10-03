"""The pure half of filing discovery: choosing pages and reading submissions columns.

No database and no network. Where a real example makes the test more honest, the real (trimmed)
JPMorgan submissions fixture or real NVIDIA and Apple filings are used.
"""

from datetime import UTC, date, datetime
from typing import Any

import pytest

from marketlens.ingestion.filings import (
    DISCOVER_FROM,
    FilingCandidate,
    SubmissionsError,
    parse_candidates,
    select_pages,
)
from tests.conftest import SecFixtures

CIK = "0000320193"
ACCESSION = "0000320193-24-000123"


def row(**overrides: Any) -> dict[str, Any]:
    values: dict[str, Any] = {
        "accessionNumber": ACCESSION,
        "form": "10-K",
        "filingDate": "2024-11-01",
        "acceptanceDateTime": "2024-11-01T20:30:00.000Z",
        "reportDate": "2024-09-28",
        "primaryDocument": "aapl-20240928.htm",
    }
    values.update(overrides)
    return values


def block(*rows: dict[str, Any]) -> dict[str, list[Any]]:
    """Parallel columns as the SEC writes them, plus a column this code never reads."""
    columns = {name: [r[name] for r in rows] for name in row()}
    columns["size"] = [1000 for _ in rows]
    return columns


def candidates(*rows: dict[str, Any], since: date = DISCOVER_FROM) -> list[FilingCandidate]:
    return parse_candidates(block(*rows), CIK, since).candidates


# --------------------------------------------------------------------------------------
# The cutoff
# --------------------------------------------------------------------------------------

# Real fiscal-2020 filings that a naive cutoff loses. Accession numbers and periods are real;
# the filing dates of NVIDIA's three are illustrative (the real ones fall in 2019).
#   - Filtering on `period_of_report >= 2020-01-01` drops all four: Apple's Q1 fiscal 2020 period
#     ended 2019-12-28, and NVIDIA's fiscal 2020 began in February 2019.
#   - Filtering on `filing_date >= 2020-01-01` keeps Apple's but drops NVIDIA's three.
FISCAL_2020_FILINGS = [
    row(
        accessionNumber="0001045810-19-000079",
        form="10-Q",
        filingDate="2019-05-23",
        reportDate="2019-04-28",
    ),
    row(
        accessionNumber="0001045810-19-000144",
        form="10-Q",
        filingDate="2019-08-21",
        reportDate="2019-07-28",
    ),
    row(
        accessionNumber="0001045810-19-000170",
        form="10-Q",
        filingDate="2019-11-21",
        reportDate="2019-10-27",
    ),
    row(
        accessionNumber="0000320193-20-000010",
        form="10-Q",
        filingDate="2020-01-28",
        reportDate="2019-12-28",
    ),
]


def test_the_default_cutoff_keeps_every_fiscal_2020_filing_of_nvidia_and_apple() -> None:
    kept = [c.accession_no for c in candidates(*FISCAL_2020_FILINGS)]

    assert kept == [r["accessionNumber"] for r in FISCAL_2020_FILINGS]


def test_a_cutoff_of_2020_would_lose_nvidias_fiscal_2020_quarters() -> None:
    kept = [c.accession_no for c in candidates(*FISCAL_2020_FILINGS, since=date(2020, 1, 1))]

    assert kept == ["0000320193-20-000010"]


def test_the_cutoff_day_is_included_and_the_day_before_is_not() -> None:
    on_the_day = row(accessionNumber="0000320193-19-000001", filingDate="2019-01-01")
    day_before = row(accessionNumber="0000320193-18-000001", filingDate="2018-12-31")

    kept = candidates(on_the_day, day_before)

    assert [c.accession_no for c in kept] == ["0000320193-19-000001"]


# --------------------------------------------------------------------------------------
# Which forms
# --------------------------------------------------------------------------------------


@pytest.mark.parametrize("form", ["10-K", "10-Q", "8-K"])
def test_the_three_wanted_forms_are_candidates(form: str) -> None:
    assert [c.form_type for c in candidates(row(form=form))] == [form]


@pytest.mark.parametrize(
    "form",
    ["10-K/A", "10-Q/A", "8-K/A", "10-KT", "10-QT", "10-K405", "424B2", "SCHEDULE 13G/A", "4", ""],
)
def test_every_other_form_is_left_out(form: str) -> None:
    assert candidates(row(form=form)) == []


def test_amendments_are_counted_when_in_range_and_not_stored() -> None:
    columns = block(
        row(form="10-K/A", accessionNumber="0000320193-24-000200"),
        row(form="10-Q/A", accessionNumber="0000320193-24-000201"),
        row(form="8-K/A", accessionNumber="0000320193-24-000202"),
        row(form="10-K/A", accessionNumber="0000320193-17-000001", filingDate="2017-12-01"),
        row(form="10-KT", accessionNumber="0000320193-24-000203"),
    )

    parsed = parse_candidates(columns, CIK, DISCOVER_FROM)

    assert parsed.candidates == []
    assert (
        parsed.amendments_skipped == 3
    )  # the 2017 one is before the cutoff; 10-KT is no amendment


# --------------------------------------------------------------------------------------
# Reading a row
# --------------------------------------------------------------------------------------


def test_a_row_is_mapped_to_a_candidate() -> None:
    (candidate,) = candidates(row())

    assert candidate == FilingCandidate(
        accession_no=ACCESSION,
        form_type="10-K",
        filing_date=date(2024, 11, 1),
        filed_at=datetime(2024, 11, 1, 20, 30, tzinfo=UTC),
        period_of_report=date(2024, 9, 28),
        primary_doc_url=(
            "https://www.sec.gov/Archives/edgar/data/320193/000032019324000123/aapl-20240928.htm"
        ),
    )


def test_the_acceptance_time_keeps_its_own_date_apart_from_the_filing_date() -> None:
    # Real JPMorgan 10-Q: filed on the 6th, accepted just after midnight UTC on the 7th.
    (candidate,) = candidates(
        row(
            form="10-Q",
            filingDate="2026-08-06",
            acceptanceDateTime="2026-08-07T00:19:03.000Z",
        )
    )

    assert candidate.filing_date == date(2026, 8, 6)
    assert candidate.filed_at == datetime(2026, 8, 7, 0, 19, 3, tzinfo=UTC)


def test_a_blank_report_date_is_none() -> None:
    (candidate,) = candidates(row(form="8-K", reportDate=""))

    assert candidate.period_of_report is None


def test_the_document_url_uses_the_unpadded_cik_and_a_dashless_accession() -> None:
    (candidate,) = parse_candidates(block(row()), "0001045810", DISCOVER_FROM).candidates

    assert candidate.primary_doc_url.startswith(
        "https://www.sec.gov/Archives/edgar/data/1045810/000032019324000123/"
    )


@pytest.mark.parametrize(
    ("overrides", "problem"),
    [
        ({"accessionNumber": "000032019324000123"}, "accessionNumber"),
        ({"accessionNumber": "0000320193-24-00012x"}, "accessionNumber"),
        ({"acceptanceDateTime": ""}, "acceptanceDateTime"),
        ({"acceptanceDateTime": "2024-11-01T20:30:00"}, "acceptanceDateTime"),  # no timezone
        ({"filingDate": "yesterday"}, "filingDate"),
        ({"filingDate": 20241101}, "filingDate"),  # a number must not become a Unix timestamp
        ({"reportDate": "2024-13-45"}, "reportDate"),
        ({"reportDate": 20240928}, "reportDate"),
        ({"primaryDocument": ""}, "primaryDocument"),
        ({"primaryDocument": "xsl/doc.htm"}, "primaryDocument"),
        ({"primaryDocument": "a\\b.htm"}, "primaryDocument"),
        ({"primaryDocument": "..htm"}, "primaryDocument"),
    ],
)
def test_a_malformed_wanted_row_raises_and_names_the_filing(
    overrides: dict[str, Any], problem: str
) -> None:
    with pytest.raises(SubmissionsError) as raised:
        candidates(row(**overrides))

    message = str(raised.value)
    assert overrides.get("accessionNumber", ACCESSION) in message  # names the filing
    assert problem in message  # and the field


def test_garbage_in_rows_we_do_not_read_is_ignored() -> None:
    junk_form = row(form="424B2", accessionNumber="not-an-accession", acceptanceDateTime="?")
    too_old = row(
        accessionNumber="0000320193-05-000001", filingDate="2005-01-03", acceptanceDateTime=""
    )

    assert candidates(junk_form, too_old, row()) == candidates(row())


def test_a_wanted_row_with_an_unreadable_filing_date_raises_even_before_the_cutoff_check() -> None:
    with pytest.raises(SubmissionsError, match="filingDate"):
        candidates(row(filingDate="2024-02-30"))


@pytest.mark.parametrize("missing", ["accessionNumber", "form", "filingDate", "primaryDocument"])
def test_a_missing_column_raises(missing: str) -> None:
    columns = block(row())
    del columns[missing]

    with pytest.raises(SubmissionsError, match=missing):
        parse_candidates(columns, CIK, DISCOVER_FROM)


@pytest.mark.parametrize("arrays", [None, "columns", ["form"], 7])
def test_columns_that_are_not_a_mapping_raise(arrays: Any) -> None:
    with pytest.raises(SubmissionsError, match="columns are missing"):
        parse_candidates(arrays, CIK, DISCOVER_FROM)


def test_columns_of_different_lengths_raise() -> None:
    columns = block(row(), row(accessionNumber="0000320193-24-000124"))
    columns["form"] = columns["form"][:1]

    with pytest.raises(SubmissionsError, match="different lengths"):
        parse_candidates(columns, CIK, DISCOVER_FROM)


def test_an_empty_block_is_fine() -> None:
    assert parse_candidates(block(), CIK, DISCOVER_FROM).candidates == []


def test_the_real_jpmorgan_fixture_yields_exactly_its_wanted_forms(
    sec_fixtures: SecFixtures,
) -> None:
    recent = sec_fixtures.json(sec_fixtures.submissions)["filings"]["recent"]
    expected = [
        accession
        for accession, form, filed in zip(
            recent["accessionNumber"], recent["form"], recent["filingDate"], strict=True
        )
        if form in {"10-K", "10-Q", "8-K"} and filed >= DISCOVER_FROM.isoformat()
    ]
    assert expected, "the fixture should hold at least one wanted filing"

    parsed = parse_candidates(recent, sec_fixtures.cik10, DISCOVER_FROM)

    assert [c.accession_no for c in parsed.candidates] == expected
    assert all(c.filed_at.utcoffset() is not None for c in parsed.candidates)


def test_an_extra_page_has_the_same_shape_as_recent(sec_fixtures: SecFixtures) -> None:
    # The real extra page has the columns at the top level, with no `filings.recent` wrapper.
    page = sec_fixtures.json(sec_fixtures.page)

    parsed = parse_candidates(page, sec_fixtures.cik10, DISCOVER_FROM)

    assert all(c.form_type in {"10-K", "10-Q", "8-K"} for c in parsed.candidates)
    assert len(parsed.candidates) == sum(f in {"10-K", "10-Q", "8-K"} for f in page["form"])


# --------------------------------------------------------------------------------------
# Choosing pages
# --------------------------------------------------------------------------------------


def page(name: str, to: Any = "2020-06-30", start: Any = "2020-06-01") -> dict[str, Any]:
    return {"name": name, "filingCount": 100, "filingFrom": start, "filingTo": to}


def test_pages_inside_the_range_are_fetched_and_older_ones_skipped() -> None:
    files = [
        page("new.json", "2025-09-30"),
        page("edge.json", "2019-03-01"),
        page("old.json", "2017-05-05"),
    ]

    selection = select_pages(files, DISCOVER_FROM)

    assert selection.fetch == ["new.json", "edge.json"]
    assert selection.skipped == 1


def test_a_page_ending_exactly_seven_days_before_the_cutoff_is_fetched() -> None:
    # 2018-12-25 + 7 days is 2019-01-01, which is not before the cutoff.
    assert select_pages([page("a.json", "2018-12-25")], DISCOVER_FROM).fetch == ["a.json"]


def test_a_page_ending_eight_days_before_the_cutoff_is_skipped() -> None:
    selection = select_pages([page("a.json", "2018-12-24")], DISCOVER_FROM)

    assert selection.fetch == []
    assert selection.skipped == 1


def test_the_real_page_header_that_understates_its_rows_is_why_there_is_a_margin() -> None:
    # Real JPMorgan page: filingTo 2025-09-30 but it holds rows filed on 2025-10-01. Against a
    # cutoff of 2025-10-01 a strict "filingTo < cutoff" rule would skip it; the margin does not.
    selection = select_pages([page("real.json", "2025-09-30", "2025-08-29")], date(2025, 10, 1))

    assert selection.fetch == ["real.json"]


@pytest.mark.parametrize("to", [None, "", "soon", "2019-02-30", 20190101])
def test_a_page_with_an_unreadable_end_date_is_fetched(to: Any) -> None:
    assert select_pages([page("odd.json", to)], date(2030, 1, 1)).fetch == ["odd.json"]


def test_a_page_without_a_name_raises() -> None:
    with pytest.raises(SubmissionsError, match="page name"):
        select_pages([{"filingFrom": "2020-01-01", "filingTo": "2020-02-01"}], DISCOVER_FROM)


def test_no_pages_is_fine() -> None:
    selection = select_pages([], DISCOVER_FROM)

    assert (selection.fetch, selection.skipped) == ([], 0)
