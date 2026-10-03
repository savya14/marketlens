"""Guards on the trimmed SEC fixtures, so a bad trim fails here and not in a client test.

The fixtures are built from real SEC responses by tests/fixtures/sec/build_fixtures.py, whose
docstring lists the quirks kept on purpose and how to regenerate them. The tests at the end of this
file guard those quirks, so a regeneration that loses one fails here.
"""

from collections import Counter
from typing import Any

import pytest
import yaml

from marketlens.core.config import Settings
from tests.conftest import ROOT, SecFixtures

RECENT_COLUMNS = ("accessionNumber", "filingDate", "form", "primaryDocument")
UNIVERSE_FILE = ROOT / Settings.model_fields["universe_file"].default


def assert_parallel_arrays(filings: dict[str, Any]) -> None:
    for column in RECENT_COLUMNS:
        assert column in filings, column
    lengths = {len(values) for values in filings.values()}
    assert len(lengths) == 1, "parallel arrays have different lengths"
    assert lengths.pop() > 0


def test_ticker_map_has_the_documented_shape(sec_fixtures: SecFixtures) -> None:
    ticker_map = sec_fixtures.json(sec_fixtures.ticker_map)

    assert ticker_map
    for entry in ticker_map.values():
        assert isinstance(entry["cik_str"], int)
        assert isinstance(entry["ticker"], str)
        assert isinstance(entry["title"], str)


def test_submissions_has_recent_filings_and_extra_pages(sec_fixtures: SecFixtures) -> None:
    submissions = sec_fixtures.json(sec_fixtures.submissions)

    assert int(submissions["cik"]) == sec_fixtures.cik
    assert_parallel_arrays(submissions["filings"]["recent"])
    files = submissions["filings"]["files"]
    assert files
    for entry in files:
        assert {"name", "filingCount", "filingFrom", "filingTo"} <= entry.keys()


def test_submissions_page_is_named_in_the_main_file(sec_fixtures: SecFixtures) -> None:
    assert_parallel_arrays(sec_fixtures.json(sec_fixtures.page))


def test_company_facts_has_the_documented_shape(sec_fixtures: SecFixtures) -> None:
    facts = sec_fixtures.json(sec_fixtures.company_facts)

    assert facts["cik"] == sec_fixtures.cik
    concepts = facts["facts"]["us-gaap"]
    assert concepts
    for concept in concepts.values():
        assert concept["units"]


def test_sample_filing_is_not_valid_utf8(sec_fixtures: SecFixtures) -> None:
    # The client must store these bytes untouched; valid UTF-8 would hide a decode and encode.
    with pytest.raises(UnicodeDecodeError):
        sec_fixtures.document.decode("utf-8")


# Quirk 1: the extra submissions page has the filing columns at the top level, unwrapped.


def test_extra_page_is_bare_columns_without_a_recent_wrapper(sec_fixtures: SecFixtures) -> None:
    page = sec_fixtures.json(sec_fixtures.page)

    assert "filings" not in page
    assert "recent" not in page
    assert "cik" not in page  # unlike the main file, the page does not even say whose it is
    assert all(isinstance(values, list) for values in page.values())


def test_extra_page_has_the_same_columns_as_recent_filings(sec_fixtures: SecFixtures) -> None:
    recent = sec_fixtures.json(sec_fixtures.submissions)["filings"]["recent"]
    page = sec_fixtures.json(sec_fixtures.page)

    assert list(page) == list(recent)


# Quirk 2: the CIK is a padded string in submissions but an integer everywhere else.


def test_submissions_cik_is_a_zero_padded_string(sec_fixtures: SecFixtures) -> None:
    cik = sec_fixtures.json(sec_fixtures.submissions)["cik"]

    assert type(cik) is str
    assert cik == sec_fixtures.cik10
    assert len(cik) == 10


def test_company_facts_cik_is_an_integer(sec_fixtures: SecFixtures) -> None:
    cik = sec_fixtures.json(sec_fixtures.company_facts)["cik"]

    assert type(cik) is int
    assert cik == sec_fixtures.cik


def test_ticker_map_cik_str_is_an_integer_not_a_string(sec_fixtures: SecFixtures) -> None:
    ticker_map = sec_fixtures.json(sec_fixtures.ticker_map)

    assert {type(entry["cik_str"]) for entry in ticker_map.values()} == {int}


# The ticker map: several tickers per CIK, and every universe ticker resolves.


def test_ticker_map_has_several_tickers_for_one_cik(sec_fixtures: SecFixtures) -> None:
    ticker_map = sec_fixtures.json(sec_fixtures.ticker_map)

    jpm = {e["ticker"] for e in ticker_map.values() if e["cik_str"] == sec_fixtures.cik}
    assert "JPM" in jpm
    assert len(jpm) > 1  # JPM's preferred stock trades under its own tickers


def test_alphabet_share_classes_share_one_cik(sec_fixtures: SecFixtures) -> None:
    ticker_map = sec_fixtures.json(sec_fixtures.ticker_map)

    ciks = {
        e["ticker"]: e["cik_str"] for e in ticker_map.values() if e["ticker"] in ("GOOG", "GOOGL")
    }
    assert set(ciks) == {"GOOG", "GOOGL"}
    assert ciks["GOOG"] == ciks["GOOGL"]


def universe_tickers() -> list[str]:
    return [company["ticker"] for company in yaml.safe_load(UNIVERSE_FILE.read_text())["companies"]]


def test_every_universe_ticker_is_in_the_ticker_map(sec_fixtures: SecFixtures) -> None:
    ticker_map = sec_fixtures.json(sec_fixtures.ticker_map)
    present = {entry["ticker"] for entry in ticker_map.values()}

    assert [t for t in universe_tickers() if t not in present] == []


def test_universe_tickers_resolve_to_distinct_ciks(sec_fixtures: SecFixtures) -> None:
    # companies.cik is unique, so the company-master sync must never see two universe tickers
    # that map to one CIK.
    ticker_map = sec_fixtures.json(sec_fixtures.ticker_map)
    cik_of = {entry["ticker"]: entry["cik_str"] for entry in ticker_map.values()}

    ciks = [cik_of[ticker] for ticker in universe_tickers()]
    assert [cik for cik, n in Counter(ciks).items() if n > 1] == []


# XBRL oddities the facts parser will have to handle (Week 3).


def test_company_facts_keep_the_xbrl_oddities(sec_fixtures: SecFixtures) -> None:
    net_income = sec_fixtures.json(sec_fixtures.company_facts)["facts"]["us-gaap"]["NetIncomeLoss"]
    facts = net_income["units"]["USD"]

    by_period: dict[tuple[str | None, str], list[dict[str, Any]]] = {}
    for fact in facts:
        by_period.setdefault((fact.get("start"), fact["end"]), []).append(fact)
    repeated = [group for group in by_period.values() if len(group) > 1]

    # One period is reported by several filings, and fy/fp describe the filing, not the period.
    assert repeated
    assert any(len({fact["accn"] for fact in group}) > 1 for group in repeated)
    assert any(len({fact["fy"] for fact in group}) > 1 for group in repeated)
    # Only some facts carry a frame.
    assert any("frame" in fact for fact in facts)
    assert any("frame" not in fact for fact in facts)
