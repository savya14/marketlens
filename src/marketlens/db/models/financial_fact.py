from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    Identity,
    Index,
    Integer,
    Numeric,
    String,
    UniqueConstraint,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column

from marketlens.db.base import Base

# The forms whose facts are kept (spec xbrl-facts.md 4.2).
FACT_FORMS = ("10-K", "10-Q", "10-K/A", "10-Q/A")
FACT_TAXONOMIES = ("us-gaap", "dei")


class FinancialFact(Base):
    """One value of the SEC's company facts, as one filing reported it (spec xbrl-facts.md 3.1).

    A period appears once per filing that reports it, so history and restatements are kept.
    `filing_fy` and `filing_fp` are the SEC's `fy` and `fp`: they label the filing, not the period.
    """

    __tablename__ = "financial_facts"
    __table_args__ = (
        # An instant has a NULL period_start; NULLS NOT DISTINCT stops two of them both fitting.
        UniqueConstraint(
            "company_id",
            "taxonomy",
            "concept",
            "unit",
            "period_start",
            "period_end",
            "accession_no",
            postgresql_nulls_not_distinct=True,
        ),
        CheckConstraint(
            "accession_no ~ '^[0-9]{10}-[0-9]{2}-[0-9]{6}$'", name="accession_no_format"
        ),
        CheckConstraint("form in ('10-K', '10-Q', '10-K/A', '10-Q/A')", name="form_known"),
        CheckConstraint(
            "period_start is null or period_start <= period_end", name="period_in_order"
        ),
        Index("ix_financial_facts_company_id_accession_no", "company_id", "accession_no"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    company_id: Mapped[int] = mapped_column(ForeignKey("companies.id"))
    taxonomy: Mapped[str] = mapped_column(String)  # us-gaap or dei
    concept: Mapped[str] = mapped_column(String)
    unit: Mapped[str] = mapped_column(String)  # USD, shares, USD/shares, pure
    value: Mapped[Decimal] = mapped_column(Numeric(30, 6))
    period_start: Mapped[date | None] = mapped_column(Date)  # NULL for an instant
    period_end: Mapped[date] = mapped_column(Date)
    # Not a foreign key: amendments are not in `filings`, and facts go back before 2019.
    accession_no: Mapped[str] = mapped_column(String(20))
    form: Mapped[str] = mapped_column(String)
    filed_on: Mapped[date] = mapped_column(Date)  # the SEC gives a date here, not a time
    filing_fy: Mapped[int | None] = mapped_column(Integer)
    filing_fp: Mapped[str | None] = mapped_column(String)
    frame: Mapped[str | None] = mapped_column(String)  # CY2024Q3, CY2024, CY2024Q3I
    ingested_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    updated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
