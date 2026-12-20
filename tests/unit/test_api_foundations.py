"""The pure parts of the API's foundations (spec read-api.md 4): cursors, ETags, problem schema."""

import base64
import json
from datetime import date
from typing import Any

import httpx
import pytest
from fastapi import FastAPI

from marketlens.api.caching import etag_matches, strong_etag
from marketlens.api.main import create_app
from marketlens.api.pagination import (
    MAX_CURSOR_CHARS,
    MAX_ID,
    date_key,
    decode_cursor,
    encode_cursor,
    split_page,
    ticker_key,
)
from marketlens.api.problems import ProblemError, install


def raw_cursor(value: Any) -> str:
    return base64.urlsafe_b64encode(json.dumps(value).encode()).rstrip(b"=").decode()


# --------------------------------------------------------------------------------------
# Cursors
# --------------------------------------------------------------------------------------


@pytest.mark.parametrize("row_id", [1, 12, 123, 1234, MAX_ID])
def test_a_cursor_survives_the_round_trip_and_fits_in_a_url(row_id: int) -> None:
    for key in ("AAPL", "BRK-B"):
        cursor = encode_cursor(key, row_id)

        assert cursor.replace("-", "").replace("_", "").isalnum()
        assert decode_cursor(cursor, ticker_key) == (key, row_id)
    assert decode_cursor(encode_cursor("2025-10-31", row_id), date_key) == (
        date(2025, 10, 31),
        row_id,
    )


@pytest.mark.parametrize(
    "cursor",
    [
        "",
        "!!!",
        "AAPL",
        "A",  # no base64 text has this length
        "é",
        raw_cursor({"a": 1}),
        raw_cursor(7),
        raw_cursor(None),
        raw_cursor(["AAPL"]),
        raw_cursor(["AAPL", 1, 2]),
        raw_cursor(["AAPL", "1"]),
        raw_cursor(["AAPL", True]),
        raw_cursor(["AAPL", 1.5]),
        raw_cursor(["AAPL", 0]),
        raw_cursor(["AAPL", MAX_ID + 1]),
        raw_cursor([5, 1]),
        raw_cursor(["aapl", 1]),
        raw_cursor(["A\x00", 1]),
        base64.urlsafe_b64encode(b"\xff\xfe\xfd").decode(),
        raw_cursor(["A" * MAX_CURSOR_CHARS, 1]),
    ],
)
def test_a_cursor_we_did_not_make_is_a_400(cursor: str) -> None:
    with pytest.raises(ProblemError) as raised:
        decode_cursor(cursor, ticker_key)

    assert raised.value.status == 400 and raised.value.title == "Malformed cursor"


@pytest.mark.parametrize("key", ["20251031", "2025-W44-5", "2025-02-30", "soon", "2025-10-31T00"])
def test_a_date_cursor_takes_only_the_form_we_write(key: str) -> None:
    with pytest.raises(ProblemError):
        decode_cursor(raw_cursor([key, 1]), date_key)


def test_only_a_page_with_more_rows_after_it_has_a_next_cursor() -> None:
    rows = [("A", 1), ("B", 2), ("C", 3)]

    page, cursor = split_page(rows, 2, lambda row: row)

    assert page == rows[:2] and cursor is not None
    assert decode_cursor(cursor, ticker_key) == ("B", 2)
    assert split_page(rows, 3, lambda row: row) == (rows, None)
    assert split_page([], 3, lambda row: row) == ([], None)


# --------------------------------------------------------------------------------------
# ETags
# --------------------------------------------------------------------------------------


def test_every_part_of_an_etag_counts_and_parts_do_not_run_together() -> None:
    etag = strong_etag("acc", "1A", "1", 0, 20)

    assert etag.startswith('"') and etag.endswith('"') and len(etag) == 34
    assert etag == strong_etag("acc", "1A", "1", 0, 20)
    others = [
        strong_etag("acd", "1A", "1", 0, 20),
        strong_etag("acc", "1", "1", 0, 20),
        strong_etag("acc", "1A", "2", 0, 20),
        strong_etag("acc", "1A", "1", 1, 20),
        strong_etag("acc", "1A", "1", 0, 21),
        strong_etag("acc", "1A", "1", 2, 0),
        strong_etag("acc", "1A1", "", 0, 20),
    ]
    assert len({etag, *others}) == 8


@pytest.mark.parametrize(
    ("header", "matches"),
    [
        (None, False),
        ("", False),
        ('"a"', True),
        ('W/"a"', True),
        ('"b", "a"', True),
        ("*", True),
        ('"b"', False),
        ("a", False),
    ],
)
def test_if_none_match_follows_the_rfc(header: str | None, matches: bool) -> None:
    assert etag_matches(header, '"a"') is matches


# --------------------------------------------------------------------------------------
# Problems
# --------------------------------------------------------------------------------------


async def test_an_unexpected_error_is_a_500_problem_that_hides_the_cause() -> None:
    app = FastAPI()
    install(app)

    @app.get("/boom")
    async def boom() -> None:
        raise RuntimeError("password=hunter2")

    transport = httpx.ASGITransport(app=app, raise_app_exceptions=False)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        response = await client.get("/boom", headers={"X-Request-ID": "abc"})
        not_allowed = await client.post("/boom")

    assert response.status_code == 500 and "hunter2" not in response.text
    assert response.headers["content-type"] == "application/problem+json"
    assert response.json()["request_id"] == response.headers["x-request-id"] == "abc"
    assert not_allowed.status_code == 405 and not_allowed.headers["allow"] == "GET"


def test_every_documented_error_is_problem_json() -> None:
    schema = create_app().openapi()

    assert set(schema["components"]["schemas"]["Problem"]["required"]) == {
        "type", "title", "status", "detail", "request_id",
    }  # fmt: skip
    assert "HTTPValidationError" not in schema["components"]["schemas"]
    for path, operations in schema["paths"].items():
        for method, operation in operations.items():
            for status, response in operation["responses"].items():
                if int(status) >= 400:
                    assert list(response["content"]) == ["application/problem+json"], (
                        path, method, status,
                    )  # fmt: skip
