"""Find the company a public request is about, and check the text a client sent (read-api.md 4)."""

import re
from collections.abc import Sequence
from datetime import date
from typing import Annotated, Any

from pydantic import BeforeValidator
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from marketlens.api.problems import ProblemError
from marketlens.db.models import Company

MAX_TICKER_CHARS = 20
_ISO_DATE = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}")


def only_iso(value: Any) -> Any:
    """Refuse every text that is not YYYY-MM-DD before Pydantic reads it.

    Pydantic takes a bare number for a Unix time, so `?from=0` would quietly mean 1970-01-01.
    """
    if isinstance(value, str) and not _ISO_DATE.fullmatch(value):
        raise ValueError("a date is written YYYY-MM-DD")
    return value


IsoDate = Annotated[date, BeforeValidator(only_iso)]


def not_found(detail: str) -> ProblemError:
    return ProblemError(404, "Not found", detail)


def is_storable(value: str) -> bool:
    """Whether Postgres can take this text at all.

    It cannot hold a NUL, which `%00` in a URL becomes: the driver would raise and the answer
    would be a 500. A lookup treats such a value as one that matches nothing.
    """
    return "\x00" not in value


async def companies_by_ticker(session: AsyncSession, tickers: Sequence[str]) -> list[Company]:
    """The universe companies with these tickers, in the order asked for, in any case.

    A ticker that is unknown, or whose company has left the universe, is a 404 that names it.
    """
    wanted = [ticker.strip().upper() for ticker in tickers]
    usable = [t for t in wanted if len(t) <= MAX_TICKER_CHARS and is_storable(t)]
    rows = await session.scalars(
        select(Company).where(Company.ticker.in_(usable), Company.in_universe)
    )
    found = {company.ticker: company for company in rows}
    missing = [ticker for ticker in wanted if ticker not in found]
    if missing:
        named = ", ".join(repr(ticker[:MAX_TICKER_CHARS]) for ticker in missing)
        raise not_found(f"no company in the universe has the ticker {named}")
    return [found[ticker] for ticker in wanted]


async def company_by_ticker(session: AsyncSession, ticker: str) -> Company:
    """The universe company with this ticker, in any case, or a 404 that names it."""
    return (await companies_by_ticker(session, [ticker]))[0]
