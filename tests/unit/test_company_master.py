"""The pure half of the company master sync: the universe file and ticker resolution.

No database and no network. The real config/universe.yaml and the real (trimmed) SEC ticker map
fixture are used where they make the test more honest than invented data.
"""

from pathlib import Path
from typing import Any

import pytest

from marketlens.core.config import Settings
from marketlens.ingestion.company_master import (
    AmbiguousTickerError,
    DuplicateCikError,
    ResolvedCompany,
    TickerMapError,
    UniverseEntry,
    UniverseError,
    UnknownTickerError,
    load_universe,
    resolve_universe,
)
from tests.conftest import ROOT, SecFixtures

UNIVERSE_FILE = ROOT / Settings.model_fields["universe_file"].default


def entry(cik: object, ticker: str, title: str = "ACME INC") -> dict[str, Any]:
    return {"cik_str": cik, "ticker": ticker, "title": title}


def sec_map(*entries: Any) -> dict[str, Any]:
    """A ticker map as the SEC writes it: string index keys, and one entry per key."""
    return {str(i): e for i, e in enumerate(entries)}


def universe(*tickers: str, sector: str = "Energy") -> list[UniverseEntry]:
    return [UniverseEntry(ticker=t, sector=sector) for t in tickers]


# --------------------------------------------------------------------------------------
# load_universe
# --------------------------------------------------------------------------------------


def write_universe(tmp_path: Path, text: str) -> Path:
    path = tmp_path / "universe.yaml"
    path.write_text(text)
    return path


def test_the_real_universe_file_loads_as_50_entries() -> None:
    entries = load_universe(UNIVERSE_FILE)

    assert len(entries) == 50
    assert entries[0] == UniverseEntry(ticker="NVDA", sector="Information Technology")
    assert "BRK-B" in {e.ticker for e in entries}


def test_entries_come_back_in_file_order(tmp_path: Path) -> None:
    path = write_universe(
        tmp_path,
        "companies:\n  - {ticker: ZZZ, sector: Energy}\n  - {ticker: AAA, sector: Utilities}\n",
    )

    assert [e.ticker for e in load_universe(path)] == ["ZZZ", "AAA"]


def test_sector_whitespace_is_stripped_but_the_ticker_is_not_altered(tmp_path: Path) -> None:
    path = write_universe(tmp_path, "companies:\n  - {ticker: AAA, sector: '  Energy '}\n")

    assert load_universe(path) == [UniverseEntry(ticker="AAA", sector="Energy")]


@pytest.mark.parametrize(
    ("text", "complaint"),
    [
        pytest.param(
            "companies:\n  - {ticker: AAA, sector: Energy, cik: '0000320193'}\n",
            "cik",
            id="a-hand-typed-cik",
        ),
        pytest.param("companies:\n  - {ticker: AAA}\n", "sector", id="missing-sector"),
        pytest.param("companies:\n  - {sector: Energy}\n", "ticker", id="missing-ticker"),
        pytest.param("companies:\n  - {ticker: '', sector: Energy}\n", "ticker", id="empty-ticker"),
        pytest.param(
            "companies:\n  - {ticker: 'A A', sector: Energy}\n", "ticker", id="space-in-ticker"
        ),
        pytest.param("companies:\n  - {ticker: AAA, sector: ''}\n", "sector", id="empty-sector"),
        pytest.param("companies:\n  - AAA\n", "entry 1", id="a-bare-string"),
    ],
)
def test_a_bad_entry_is_rejected_and_named(tmp_path: Path, text: str, complaint: str) -> None:
    with pytest.raises(UniverseError, match=complaint):
        load_universe(write_universe(tmp_path, text))


def test_the_position_of_a_bad_entry_is_reported(tmp_path: Path) -> None:
    path = write_universe(
        tmp_path, "companies:\n  - {ticker: AAA, sector: Energy}\n  - {ticker: BBB}\n"
    )

    with pytest.raises(UniverseError, match="entry 2"):
        load_universe(path)


def test_duplicate_tickers_are_rejected(tmp_path: Path) -> None:
    path = write_universe(
        tmp_path,
        "companies:\n  - {ticker: AAA, sector: Energy}\n"
        "  - {ticker: BBB, sector: Energy}\n  - {ticker: AAA, sector: Utilities}\n",
    )

    with pytest.raises(UniverseError, match=r"more than once: \['AAA'\]"):
        load_universe(path)


@pytest.mark.parametrize(
    "text",
    ["", "companies:\n", "companies: []\n", "companies: AAA\n", "- AAA\n", "just text\n", "x: [\n"],
)
def test_a_file_without_a_usable_companies_list_is_rejected(tmp_path: Path, text: str) -> None:
    with pytest.raises(UniverseError):
        load_universe(write_universe(tmp_path, text))


def test_a_missing_file_is_a_universe_error(tmp_path: Path) -> None:
    with pytest.raises(UniverseError, match="not found"):
        load_universe(tmp_path / "nope.yaml")


# --------------------------------------------------------------------------------------
# resolve_universe, with the real universe and the real ticker map
# --------------------------------------------------------------------------------------


def test_every_universe_ticker_resolves_against_the_real_ticker_map(
    sec_fixtures: SecFixtures,
) -> None:
    resolved = resolve_universe(
        load_universe(UNIVERSE_FILE), sec_fixtures.json(sec_fixtures.ticker_map)
    )

    assert len(resolved) == 50
    assert len({c.cik for c in resolved}) == 50
    assert all(len(c.cik) == 10 and c.cik.isdigit() for c in resolved)


def test_resolution_follows_universe_order_and_keeps_the_universe_sector(
    sec_fixtures: SecFixtures,
) -> None:
    entries = load_universe(UNIVERSE_FILE)

    resolved = resolve_universe(entries, sec_fixtures.json(sec_fixtures.ticker_map))

    assert [c.ticker for c in resolved] == [e.ticker for e in entries]
    assert [c.sector for c in resolved] == [e.sector for e in entries]


def test_jpmorgan_resolves_to_its_padded_cik_and_sec_name(sec_fixtures: SecFixtures) -> None:
    resolved = resolve_universe(
        load_universe(UNIVERSE_FILE), sec_fixtures.json(sec_fixtures.ticker_map)
    )

    jpm = next(c for c in resolved if c.ticker == "JPM")
    assert jpm == ResolvedCompany(
        cik=sec_fixtures.cik10,  # "0000019617": a padded string here, an int in the SEC map
        ticker="JPM",
        name="JPMORGAN CHASE & CO",
        sector="Financials",
    )


def test_a_company_with_several_tickers_resolves_through_the_one_in_the_universe(
    sec_fixtures: SecFixtures,
) -> None:
    # JPM's preferred stock (JPM-PC and others) shares its CIK, but only JPM is in the universe.
    ticker_map = sec_fixtures.json(sec_fixtures.ticker_map)
    resolved = resolve_universe(universe("JPM"), ticker_map)

    assert [c.ticker for c in resolved] == ["JPM"]


def test_alphabet_resolves_through_googl_alone(sec_fixtures: SecFixtures) -> None:
    resolved = resolve_universe(universe("GOOGL"), sec_fixtures.json(sec_fixtures.ticker_map))

    assert resolved[0].cik == "0001652044"


def test_both_alphabet_share_classes_in_the_universe_are_refused(
    sec_fixtures: SecFixtures,
) -> None:
    with pytest.raises(DuplicateCikError, match="0001652044") as raised:
        resolve_universe(universe("GOOG", "GOOGL"), sec_fixtures.json(sec_fixtures.ticker_map))

    assert "GOOG" in str(raised.value) and "GOOGL" in str(raised.value)


# --------------------------------------------------------------------------------------
# resolve_universe, with invented maps for the edge cases
# --------------------------------------------------------------------------------------


def test_unknown_tickers_are_all_named() -> None:
    ticker_map = sec_map(entry(1, "AAA"))

    with pytest.raises(UnknownTickerError) as raised:
        resolve_universe(universe("AAA", "ZZZ", "YYY"), ticker_map)

    assert "ZZZ" in str(raised.value) and "YYY" in str(raised.value)
    assert "AAA" not in str(raised.value)


def test_ticker_matching_is_exact_and_case_sensitive() -> None:
    with pytest.raises(UnknownTickerError):
        resolve_universe(universe("aaa"), sec_map(entry(1, "AAA")))
    with pytest.raises(UnknownTickerError):
        resolve_universe(universe("BRK.B"), sec_map(entry(1067983, "BRK-B")))


def test_the_sec_name_is_kept_as_given() -> None:
    resolved = resolve_universe(universe("AAA"), sec_map(entry(7, "AAA", "Acme  Holdings, INC.")))

    assert resolved[0].name == "Acme  Holdings, INC."


def test_the_cik_is_padded_to_ten_digits() -> None:
    resolved = resolve_universe(
        universe("AAA", "BBB"), sec_map(entry(7, "AAA"), entry(9999999999, "BBB"))
    )

    assert [c.cik for c in resolved] == ["0000000007", "9999999999"]


def test_the_same_ticker_listed_twice_under_one_cik_is_fine() -> None:
    ticker_map = sec_map(entry(7, "AAA", "FIRST"), entry(7, "AAA", "SECOND"))

    resolved = resolve_universe(universe("AAA"), ticker_map)

    assert resolved == [
        ResolvedCompany(cik="0000000007", ticker="AAA", name="FIRST", sector="Energy")
    ]


def test_the_same_ticker_under_two_ciks_is_ambiguous() -> None:
    ticker_map = sec_map(entry(7, "AAA"), entry(8, "AAA"), entry(9, "BBB"))

    with pytest.raises(AmbiguousTickerError, match="AAA"):
        resolve_universe(universe("AAA", "BBB"), ticker_map)


def test_two_universe_tickers_for_one_company_are_refused() -> None:
    ticker_map = sec_map(entry(7, "AAA"), entry(7, "AAA-B"))

    with pytest.raises(DuplicateCikError, match="0000000007"):
        resolve_universe(universe("AAA", "AAA-B"), ticker_map)


@pytest.mark.parametrize(
    "bad",
    [
        pytest.param(entry("320193", "AAA"), id="cik-as-a-string"),
        pytest.param(entry("0000320193", "AAA"), id="cik-as-a-padded-string"),
        pytest.param(entry(True, "AAA"), id="cik-as-a-bool"),
        pytest.param(entry(3.5, "AAA"), id="cik-as-a-float"),
        pytest.param(entry(-1, "AAA"), id="negative-cik"),
        pytest.param(entry(10**10, "AAA"), id="cik-too-long-for-ten-digits"),
        pytest.param({"cik_str": 1, "ticker": "AAA"}, id="missing-title"),
        pytest.param({"ticker": "AAA", "title": "ACME"}, id="missing-cik"),
        pytest.param({"cik_str": 1, "ticker": "AAA", "title": None}, id="null-title"),
    ],
)
def test_a_malformed_entry_for_a_universe_ticker_is_an_error(bad: dict[str, Any]) -> None:
    with pytest.raises(TickerMapError, match="AAA"):
        resolve_universe(universe("AAA"), sec_map(bad))


def test_malformed_entries_for_other_companies_are_ignored() -> None:
    ticker_map = sec_map(
        entry("not-an-int", "OTHER"),
        {"ticker": "OTHER2"},
        "garbage",
        None,
        ["a", "list"],
        {"no": "ticker"},
        entry(7, "AAA"),
    )

    assert [c.ticker for c in resolve_universe(universe("AAA"), ticker_map)] == ["AAA"]


def test_all_malformed_universe_entries_are_named_together() -> None:
    ticker_map = sec_map(entry("1", "AAA"), entry("2", "BBB"), entry(3, "CCC"))

    with pytest.raises(TickerMapError) as raised:
        resolve_universe(universe("AAA", "BBB", "CCC"), ticker_map)

    assert "AAA" in str(raised.value) and "BBB" in str(raised.value)
    assert "CCC" not in str(raised.value)


def test_an_empty_universe_resolves_to_nothing() -> None:
    assert resolve_universe([], sec_map(entry(1, "AAA"))) == []
