"""Keyset pagination with an opaque cursor (spec read-api.md 4, "Pagination").

A cursor is the sort key and id of the last row served, as base64url JSON. The next page asks for
the rows after that pair, so a page costs the same however deep it is, and a row inserted
meanwhile cannot shift it. The client must not read or build a cursor, so whatever it sends is
checked completely: a cursor we did not make is a 400, never a database error.
"""

import base64
import binascii
import json
import re
from collections.abc import Callable, Sequence
from datetime import date
from typing import Annotated

from fastapi import Query

from marketlens.api.problems import ProblemError

DEFAULT_LIMIT = 50
MAX_LIMIT = 200
MAX_CURSOR_CHARS = 200
MAX_ID = 2**63 - 1  # ids are bigint; a larger number would fail inside the driver

_BASE64URL = re.compile(r"[A-Za-z0-9_-]+")
_TICKER_KEY = re.compile(r"[A-Z0-9.\-]{1,20}")
_DATE_KEY = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}")

LimitParam = Annotated[int, Query(ge=1, le=MAX_LIMIT, description="Rows per page")]
CursorParam = Annotated[
    str | None,
    Query(description="`next_cursor` of the previous page; omit it for the first page"),
]


def encode_cursor(key: str, row_id: int) -> str:
    """The cursor after a row: its sort key and id, unpadded base64url JSON."""
    raw = json.dumps([key, row_id], separators=(",", ":")).encode()
    return base64.urlsafe_b64encode(raw).rstrip(b"=").decode()


def malformed_cursor() -> ProblemError:
    return ProblemError(
        400, "Malformed cursor", "the cursor is not one this API returned; start again without it"
    )


def decode_cursor[K](cursor: str, parse_key: Callable[[str], K]) -> tuple[K, int]:
    """The (sort key, id) inside a cursor; a 400 problem if it is not exactly what we encode.

    `parse_key` turns the key into the type of the sort column and raises ValueError if it cannot.
    """
    if len(cursor) > MAX_CURSOR_CHARS or not _BASE64URL.fullmatch(cursor):
        raise malformed_cursor()
    try:
        value = json.loads(base64.urlsafe_b64decode(cursor + "=" * (-len(cursor) % 4)))
        key, row_id = value  # ValueError unless it has two parts, TypeError if it has none
        if not isinstance(key, str) or type(row_id) is not int or not 1 <= row_id <= MAX_ID:
            raise ValueError("not a key and an id")
        return parse_key(key), row_id
    except (binascii.Error, ValueError, TypeError, RecursionError) as exc:
        raise malformed_cursor() from exc


def ticker_key(key: str) -> str:
    """The sort key of the company list."""
    if not _TICKER_KEY.fullmatch(key):
        raise ValueError(f"not a ticker: {key!r}")
    return key


def date_key(key: str) -> date:
    """The sort key of the filing lists: an ISO date, in the one form we write."""
    if not _DATE_KEY.fullmatch(key):
        raise ValueError(f"not a date: {key!r}")
    return date.fromisoformat(key)


def split_page[R](
    rows: Sequence[R], limit: int, position: Callable[[R], tuple[str, int]]
) -> tuple[list[R], str | None]:
    """The page and its `next_cursor`, from a query that asked for `limit + 1` rows.

    The extra row only tells whether there is another page, so the last page never carries a
    cursor that leads to an empty one.
    """
    page = list(rows[:limit])
    if len(rows) <= limit:
        return page, None
    return page, encode_cursor(*position(page[-1]))
