"""Companies, filings and section windows (spec read-api.md 5.2 and 5.3) on the seeded database."""

from typing import Any

import httpx
import pytest

from marketlens.api.routers.filings import MAX_WINDOW, starts_in_window, why_no_section
from marketlens.ingestion.parsers.items import PARSER_VERSION, parse_items
from marketlens.ingestion.sections import parse_document
from tests.api_seed import NVDA_10K, OUTSIDER, PARSED, RTX_10K, UNIVERSE, VZ_10K
from tests.helpers import FilingDocuments


async def get(client: httpx.AsyncClient, path: str, **params: Any) -> Any:
    response = await client.get(path, params=params)
    assert response.status_code == 200, response.text
    assert response.headers["cache-control"].startswith("public, max-age=")
    return response.json()


async def problem(client: httpx.AsyncClient, status: int, path: str, **params: Any) -> Any:
    response = await client.get(path, params=params)
    assert response.status_code == status, response.text
    assert response.headers["content-type"] == "application/problem+json"
    assert "cache-control" not in response.headers  # an error is never cached
    return response.json()


async def every_page(
    client: httpx.AsyncClient, path: str, key: str, **params: Any
) -> list[dict[str, Any]]:
    """Follow `next_cursor` to the end; no page but the last may be short."""
    rows: list[dict[str, Any]] = []
    cursor: dict[str, str] = {}
    while True:
        body = await get(client, path, **params, **cursor)
        rows += body[key]
        if body["next_cursor"] is None:
            return rows
        assert len(body[key]) == params["limit"]
        cursor = {"cursor": body["next_cursor"]}


# --------------------------------------------------------------------------------------
# Companies
# --------------------------------------------------------------------------------------


async def test_the_list_is_the_universe_by_ticker(read_api: httpx.AsyncClient) -> None:
    body = await get(read_api, "/v1/companies")

    assert [c["ticker"] for c in body["companies"]] == UNIVERSE and body["next_cursor"] is None
    apple = body["companies"][0]
    assert apple == {
        "ticker": "AAPL",
        "name": "Apple Inc.",
        "cik": "0000320193",
        "sector": "Information Technology",
        "industry": None,
        "exchange": None,
    }


@pytest.mark.parametrize("limit", [1, 3, 7, 200])
async def test_company_pages_cover_the_list_once(read_api: httpx.AsyncClient, limit: int) -> None:
    rows = await every_page(read_api, "/v1/companies", "companies", limit=limit)

    assert [c["ticker"] for c in rows] == UNIVERSE


@pytest.mark.parametrize(
    ("query", "tickers"),
    [
        ("aa", ["AAPL"]),  # the start of a ticker
        ("apl", []),  # not the middle of one
        ("DEERE", ["DE"]),  # a name
        ("corp", ["COST", "NVDA"]),  # any part of a name
        ("  nvda ", ["NVDA"]),
        ("%", []),  # a wildcard is an ordinary character
        ("_", []),
        ("verizon", []),
        (OUTSIDER, []),  # outside the universe
        ("\x00", []),
        ("", UNIVERSE),
    ],
)
async def test_search_matches_a_ticker_prefix_or_a_name(
    read_api: httpx.AsyncClient, query: str, tickers: list[str]
) -> None:
    body = await get(read_api, "/v1/companies", query=query)

    assert [c["ticker"] for c in body["companies"]] == tickers


async def test_a_profile_has_the_latest_filings_and_the_years_with_data(
    read_api: httpx.AsyncClient,
) -> None:
    apple = await get(read_api, "/v1/companies/aapl")
    jpm = await get(read_api, "/v1/companies/JPM")

    assert apple["ticker"] == "AAPL"
    dates = [f["filing_date"] for f in apple["latest_filings"]]
    assert len(dates) == 5 and dates == sorted(dates, reverse=True)
    assert apple["fiscal_years"] == sorted(apple["fiscal_years"], reverse=True)
    assert 2025 in apple["fiscal_years"] and len(set(apple["fiscal_years"])) >= 6
    assert (jpm["sic"], jpm["fiscal_year_end"], jpm["exchange"]) == ("6021", "1231", "NYSE")
    assert jpm["fiscal_years"] == []
    assert {f["form_type"] for f in jpm["latest_filings"]} <= {"10-K", "10-Q"}


@pytest.mark.parametrize("ticker", ["ZZZZ", OUTSIDER, "%00", "A" * 300])
@pytest.mark.parametrize("path", ["", "/filings", "/financials"])
async def test_an_unknown_ticker_is_a_404_that_names_it(
    read_api: httpx.AsyncClient, ticker: str, path: str
) -> None:
    body = await problem(read_api, 404, f"/v1/companies/{ticker}{path}")

    shown = "\\x00" if ticker == "%00" else ticker[:20]
    assert shown in body["detail"] and body["title"] == "Not found"


# --------------------------------------------------------------------------------------
# Lists of filings
# --------------------------------------------------------------------------------------


def order(filings: list[dict[str, Any]]) -> list[str]:
    return [f["filing_date"] for f in filings]


async def test_the_latest_filings_come_newest_first_from_the_universe_only(
    read_api: httpx.AsyncClient,
) -> None:
    rows = await every_page(read_api, "/v1/filings", "filings", limit=50)

    assert order(rows) == sorted(order(rows), reverse=True)
    assert len({f["accession_no"] for f in rows}) == len(rows) > 150
    assert {f["ticker"] for f in rows} == set(UNIVERSE)
    assert {f["form_type"] for f in rows} == {"10-K", "10-Q"}
    nvda = next(f for f in rows if f["accession_no"] == NVDA_10K)
    assert nvda["company_name"] == "NVIDIA CORP" and nvda["parse_status"] == "ok"
    assert (nvda["fiscal_year"], nvda["fiscal_period"]) == (2025, "FY")
    assert nvda["sec_url"].startswith("https://www.sec.gov/Archives/edgar/data/1045810/")


async def test_pages_do_not_depend_on_their_size_even_where_dates_repeat(
    read_api: httpx.AsyncClient,
) -> None:
    whole = await every_page(read_api, "/v1/filings", "filings", limit=200)
    small = await every_page(read_api, "/v1/filings", "filings", limit=7)

    assert small == whole
    assert len(set(order(whole))) < len(whole)  # some filings share a date


async def test_an_8k_is_listed_only_when_asked_for(read_api: httpx.AsyncClient) -> None:
    rows = await every_page(read_api, "/v1/filings", "filings", limit=50, form="8-K")
    jpm = await get(read_api, "/v1/companies/JPM/filings")

    assert rows and {(f["ticker"], f["form_type"]) for f in rows} == {("JPM", "8-K")}
    assert all(f["period_of_report"] and f["fiscal_year"] is None for f in rows)
    assert jpm["filings"] and "8-K" not in {f["form_type"] for f in jpm["filings"]}


async def test_a_companys_filings_can_be_filtered_by_form_and_date(
    read_api: httpx.AsyncClient,
) -> None:
    path = "/v1/companies/aapl/filings"
    everything = await every_page(read_api, path, "filings", limit=200)
    annual = await every_page(read_api, path, "filings", limit=200, form="10-K")
    day = annual[1]["filing_date"]
    one_day = await every_page(read_api, path, "filings", limit=200, **{"from": day, "to": day})
    since = await every_page(read_api, path, "filings", limit=200, **{"from": day})
    none = await get(read_api, path, **{"from": "2025-01-01", "to": "2024-01-01"})

    assert {f["ticker"] for f in everything} == {"AAPL"}
    assert annual == [f for f in everything if f["form_type"] == "10-K"]
    assert annual[1] in one_day and {f["filing_date"] for f in one_day} == {day}
    assert since == [f for f in everything if f["filing_date"] >= day]
    assert none == {"filings": [], "next_cursor": None}


@pytest.mark.parametrize(
    ("path", "params"),
    [
        ("/v1/companies", {"limit": 0}),
        ("/v1/companies", {"limit": 201}),
        ("/v1/companies", {"query": "x" * 101}),
        ("/v1/filings", {"form": "S-1"}),
        ("/v1/companies/AAPL/filings", {"from": "soon"}),
        ("/v1/companies/AAPL/filings", {"to": "0"}),  # not a Unix time
        ("/v1/companies/AAPL/filings", {"from": "2025-02-30"}),
    ],
)
async def test_a_bad_parameter_is_a_422_that_names_it(
    read_api: httpx.AsyncClient, path: str, params: dict[str, Any]
) -> None:
    body = await problem(read_api, 422, path, **params)

    assert body["errors"][0]["where"] == f"query.{next(iter(params))}"


async def test_a_cursor_from_another_list_is_a_400(read_api: httpx.AsyncClient) -> None:
    companies = (await get(read_api, "/v1/companies", limit=1))["next_cursor"]
    filings = (await get(read_api, "/v1/filings", limit=1))["next_cursor"]

    for path, cursor in (
        ("/v1/companies", "nonsense"),
        ("/v1/filings", companies),
        ("/v1/companies/AAPL/filings", companies),
    ):
        body = await problem(read_api, 400, path, cursor=cursor)
        assert body["title"] == "Malformed cursor"
    assert filings != companies


# --------------------------------------------------------------------------------------
# One filing
# --------------------------------------------------------------------------------------


async def test_a_filing_has_its_statuses_and_sections_without_text(
    read_api: httpx.AsyncClient, filing_documents: FilingDocuments
) -> None:
    body = await get(read_api, f"/v1/filings/{NVDA_10K}")
    parsed = parse_items(filing_documents.read(PARSED["NVDA"]), "10-K")

    assert body["ticker"] == "NVDA" and body["parse_status"] == "ok"
    assert body["item_statuses"]["8"] == {"status": "pointer", "combined_into": None}
    assert body["item_statuses"]["1A"]["status"] == "found"
    assert [(s["item_code"], s["char_count"]) for s in body["sections"]] == [
        (s.item_code, s.char_count) for s in sorted(parsed.sections, key=lambda s: s.char_start)
    ]
    assert [s["section_kind"] for s in body["sections"]] == [
        "business", "risk_factors", "mdna", "market_risk",
    ]  # fmt: skip
    assert all("text" not in section for section in body["sections"])


async def test_a_filing_that_is_not_parsed_says_so(read_api: httpx.AsyncClient) -> None:
    accession = (await get(read_api, "/v1/companies/JPM/filings"))["filings"][0]["accession_no"]

    body = await get(read_api, f"/v1/filings/{accession}")
    section = await problem(read_api, 404, f"/v1/filings/{accession}/sections/I.2")

    assert body["item_statuses"] is None and body["sections"] == []
    assert body["parse_status"] is None
    assert "not been parsed" in section["detail"]


@pytest.mark.parametrize("accession", ["0000000000-00-000000", VZ_10K, "nonsense", "%00", "é"])
@pytest.mark.parametrize("path", ["", "/sections/1A"])
async def test_an_unknown_filing_is_a_404(
    read_api: httpx.AsyncClient, accession: str, path: str
) -> None:
    body = await problem(read_api, 404, f"/v1/filings/{accession}{path}")

    assert "no filing" in body["detail"]


# --------------------------------------------------------------------------------------
# Section windows
# --------------------------------------------------------------------------------------

MDNA = f"/v1/filings/{NVDA_10K}/sections/7"


async def test_following_next_offset_gives_back_the_whole_section(
    read_api: httpx.AsyncClient, filing_documents: FilingDocuments
) -> None:
    parsed = parse_items(filing_documents.read(PARSED["NVDA"]), "10-K")
    expected = next(s for s in parsed.sections if s.item_code == "7")
    text, offset = "", 0

    while True:
        body = await get(read_api, MDNA, offset=offset)
        assert body["offset"] == offset == len(text) and body["length"] == len(body["text"])
        assert body["total_chars"] == expected.char_count
        text += body["text"]
        if body["next_offset"] is None:
            break
        assert body["length"] == 20_000
        offset = body["next_offset"]

    assert text == expected.text
    assert (body["section_kind"], body["title"]) == ("mdna", expected.title)
    assert (body["parse_method"], body["parse_confidence"]) == (
        expected.parse_method,
        expected.parse_confidence,
    )


async def test_the_line_starts_of_the_windows_are_those_of_the_section(
    read_api: httpx.AsyncClient, filing_documents: FilingDocuments
) -> None:
    expected = parse_document(filing_documents.read(PARSED["NVDA"]), "10-K").paragraphs["7"]
    starts: list[int] = []
    offset: int | None = 0

    while offset is not None:
        body = await get(read_api, MDNA, offset=offset, length=7_001)
        assert all(0 <= start < body["length"] for start in body["paragraph_starts"])
        starts += [offset + start for start in body["paragraph_starts"]]
        offset = body["next_offset"]

    assert starts == expected


def test_line_starts_at_the_edges_of_a_window() -> None:
    assert starts_in_window([0, 10, 20], 0, 10) == [0]
    assert starts_in_window([0, 10, 20], 10, 11) == [0, 10]
    assert starts_in_window([0, 10, 20], 11, 9) == []
    assert starts_in_window(None, 0, 10) is None


async def test_the_edges_of_a_window(read_api: httpx.AsyncClient) -> None:
    whole = await get(read_api, MDNA, length=MAX_WINDOW)
    total = whole["total_chars"]
    assert total < MAX_WINDOW and whole["next_offset"] is None

    last = await get(read_api, MDNA, offset=total - 5, length=5)
    before = await get(read_api, MDNA, offset=total - 5, length=4)
    beyond = await get(read_api, MDNA, offset=total)
    huge = await get(read_api, MDNA, offset=10**30)

    assert last["text"] == whole["text"][-5:] and last["next_offset"] is None
    assert before["length"] == 4 and before["next_offset"] == total - 1
    for empty in (beyond, huge):
        assert (empty["text"], empty["length"], empty["next_offset"]) == ("", 0, None)
        assert empty["total_chars"] == total


@pytest.mark.parametrize(
    "params", [{"offset": -1}, {"length": 0}, {"length": MAX_WINDOW + 1}, {"offset": "x"}]
)
async def test_a_window_out_of_range_is_a_422(
    read_api: httpx.AsyncClient, params: dict[str, Any]
) -> None:
    await problem(read_api, 422, MDNA, **params)


async def test_a_section_is_cached_for_a_day_and_revalidated_by_its_etag(
    read_api: httpx.AsyncClient,
) -> None:
    first = await read_api.get(MDNA, params={"length": 100})
    etag = first.headers["etag"]

    same = await read_api.get(MDNA, params={"length": 100}, headers={"If-None-Match": etag})
    other = await read_api.get(MDNA, params={"length": 101}, headers={"If-None-Match": etag})
    missing = await read_api.get(
        f"/v1/filings/{NVDA_10K}/sections/8", headers={"If-None-Match": "*"}
    )

    assert first.headers["cache-control"] == "public, max-age=86400"
    assert same.status_code == 304 and same.content == b""
    assert same.headers["etag"] == etag
    assert same.headers["cache-control"] == "public, max-age=86400"
    assert other.status_code == 200 and other.headers["etag"] != etag
    assert missing.status_code == 404  # the Item has no text, whatever the client holds
    assert PARSER_VERSION == "1"  # part of the ETag: a new parser version must change every tag


@pytest.mark.parametrize(
    ("accession", "item", "reason"),
    [
        (NVDA_10K, "8", "(pointer)"),
        (RTX_10K, "7", "(by_reference)"),
        (NVDA_10K, "I.2", "a 10-K has no Item 'I.2' here; it can have 1, 1A, 7, 7A, 8"),
        (NVDA_10K, "1a", "has no Item '1a'"),
        (NVDA_10K, "9" * 500, "has no Item"),
    ],
)
async def test_an_item_without_text_is_a_404_that_says_why(
    read_api: httpx.AsyncClient, accession: str, item: str, reason: str
) -> None:
    body = await problem(read_api, 404, f"/v1/filings/{accession}/sections/{item}")

    assert reason in body["detail"] and len(body["detail"]) < 200


def test_every_reason_for_a_missing_section() -> None:
    statuses = {
        "1": {"status": "combined", "combined_into": "1A"},
        "7": {"status": "pointer"},
        "7A": {"status": "by_reference"},
        "8": {"status": "not_found"},
    }

    assert "combined into Item 1A" in why_no_section("10-K", "1", statuses)
    assert "(pointer)" in why_no_section("10-K", "7", statuses)
    assert "(by_reference)" in why_no_section("10-K", "7A", statuses)
    assert "(not_found)" in why_no_section("10-K", "8", statuses)
    assert "(not_found)" in why_no_section("10-K", "1A", statuses)  # the key is missing
    assert "not been parsed" in why_no_section("10-K", "7", None)
    assert "not from 8-K filings" in why_no_section("8-K", "7", None)
