import pytest
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from marketlens.db.models import Company


async def test_insert_and_read_back_with_defaults(db_session: AsyncSession) -> None:
    company = Company(cik="0000320193", ticker="AAPL")
    db_session.add(company)
    await db_session.flush()
    await db_session.refresh(company)

    assert isinstance(company.id, int)
    assert company.in_universe is False
    assert company.name is None
    assert company.sector is None
    assert company.industry is None
    assert company.sic is None
    assert company.exchange is None
    assert company.fiscal_year_end is None


async def test_all_columns_round_trip(db_session: AsyncSession) -> None:
    db_session.add(
        Company(
            cik="0000320193",
            ticker="AAPL",
            name="Apple Inc.",
            sector="Technology",
            industry="Consumer Electronics",
            sic="3571",
            exchange="Nasdaq",
            fiscal_year_end="0926",
            in_universe=True,
        )
    )
    await db_session.flush()

    row = (
        await db_session.execute(
            text("select name, sic, fiscal_year_end, in_universe from companies where cik = :cik"),
            {"cik": "0000320193"},
        )
    ).one()

    assert tuple(row) == ("Apple Inc.", "3571", "0926", True)


async def test_in_universe_defaults_to_false_in_the_database(db_session: AsyncSession) -> None:
    # Bypass the ORM so only the server-side default can supply the value.
    result = await db_session.execute(
        text(
            "insert into companies (cik, ticker) values ('0000789019', 'MSFT') "
            "returning in_universe"
        )
    )

    assert result.scalar_one() is False


async def test_duplicate_cik_is_rejected(db_session: AsyncSession) -> None:
    db_session.add(Company(cik="0000320193", ticker="AAPL"))
    await db_session.flush()

    db_session.add(Company(cik="0000320193", ticker="OTHER"))
    with pytest.raises(IntegrityError, match="uq_companies_cik"):
        await db_session.flush()


async def test_duplicate_ticker_is_rejected(db_session: AsyncSession) -> None:
    db_session.add(Company(cik="0000320193", ticker="AAPL"))
    await db_session.flush()

    db_session.add(Company(cik="0000789019", ticker="AAPL"))
    with pytest.raises(IntegrityError, match="uq_companies_ticker"):
        await db_session.flush()


@pytest.mark.parametrize("bad_cik", ["123456789", "ABCDEFGHIJ", "000032019X", "0000 32019"])
async def test_cik_must_be_ten_digits(db_session: AsyncSession, bad_cik: str) -> None:
    db_session.add(Company(cik=bad_cik, ticker="BAD"))

    with pytest.raises(IntegrityError, match="ck_companies_cik_10_digits"):
        await db_session.flush()


async def test_constraint_names_follow_the_naming_convention(db_session: AsyncSession) -> None:
    result = await db_session.execute(
        text("select conname from pg_constraint where conrelid = 'companies'::regclass")
    )

    assert {
        "pk_companies",
        "uq_companies_cik",
        "uq_companies_ticker",
        "ck_companies_cik_10_digits",
    } <= set(result.scalars())
