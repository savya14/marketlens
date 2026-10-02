import re
from collections import Counter
from pathlib import Path
from typing import Any

import pytest
import yaml

from marketlens.core.config import Settings

ROOT = Path(__file__).resolve().parents[2]
UNIVERSE_FILE = ROOT / Settings.model_fields["universe_file"].default

GICS_SECTORS = {
    "Communication Services",
    "Consumer Discretionary",
    "Consumer Staples",
    "Energy",
    "Financials",
    "Health Care",
    "Industrials",
    "Information Technology",
    "Materials",
    "Real Estate",
    "Utilities",
}

# Classes of one company share a CIK, and companies has unique(cik), so only one may be listed.
SHARE_CLASSES_OF_ONE_COMPANY = [
    {"GOOG", "GOOGL"},
    {"BRK-A", "BRK-B"},
    {"FOX", "FOXA"},
    {"NWS", "NWSA"},
    {"BF-A", "BF-B"},
]


@pytest.fixture(scope="module")
def companies() -> list[dict[str, Any]]:
    loaded = yaml.safe_load(UNIVERSE_FILE.read_text())
    assert isinstance(loaded["companies"], list)
    return loaded["companies"]


def test_the_default_settings_path_points_at_the_universe_file() -> None:
    assert UNIVERSE_FILE.is_file()


def test_there_are_exactly_50_companies(companies: list[dict[str, Any]]) -> None:
    assert len(companies) == 50


def test_tickers_are_unique(companies: list[dict[str, Any]]) -> None:
    tickers = [company["ticker"] for company in companies]

    assert len(set(tickers)) == len(tickers)


def test_tickers_use_the_sec_format(companies: list[dict[str, Any]]) -> None:
    # Uppercase letters with an optional dash-separated share class, e.g. BRK-B.
    for company in companies:
        assert re.fullmatch(r"[A-Z]{1,5}(-[A-Z])?", company["ticker"]), company["ticker"]


def test_entries_hold_only_a_ticker_and_a_sector(companies: list[dict[str, Any]]) -> None:
    # CIKs come from the SEC ticker map in Week 2; a hand-typed one must fail here.
    for company in companies:
        assert set(company) == {"ticker", "sector"}, company


def test_sectors_are_gics_sectors(companies: list[dict[str, Any]]) -> None:
    assert {company["sector"] for company in companies} <= GICS_SECTORS


def test_at_least_8_sectors_are_covered(companies: list[dict[str, Any]]) -> None:
    assert len({company["sector"] for company in companies}) >= 8


def test_no_sector_dominates_the_universe(companies: list[dict[str, Any]]) -> None:
    # The universe is sector-balanced; a plain top 50 by market cap puts about 20 names in one.
    largest = Counter(company["sector"] for company in companies).most_common(1)[0]

    assert largest[1] <= 10, largest


def test_no_company_is_listed_under_two_share_classes(companies: list[dict[str, Any]]) -> None:
    tickers = {company["ticker"] for company in companies}

    for classes in SHARE_CLASSES_OF_ONE_COMPANY:
        assert len(classes & tickers) <= 1, classes
