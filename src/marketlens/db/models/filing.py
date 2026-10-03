from datetime import date, datetime

from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    Identity,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column

from marketlens.db.base import Base


class Filing(Base):
    """One SEC filing, keyed by its accession number. Created by the discover step."""

    __tablename__ = "filings"
    __table_args__ = (
        UniqueConstraint("accession_no"),
        CheckConstraint(
            "accession_no ~ '^[0-9]{10}-[0-9]{2}-[0-9]{6}$'", name="accession_no_format"
        ),
        CheckConstraint(
            "status in ('discovered', 'downloaded', 'parsed', 'indexed', 'failed')",
            name="status_known",
        ),
        # Both come from the same XBRL cover-page tags, so one without the other is a bug.
        CheckConstraint(
            "(fiscal_year is null) = (fiscal_period is null)",
            name="fiscal_year_and_period_together",
        ),
        # A step that moves a failed row on must clear the message.
        CheckConstraint("error is null or status = 'failed'", name="error_only_when_failed"),
        Index(
            "ix_filings_company_id_form_type_fiscal_year", "company_id", "form_type", "fiscal_year"
        ),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    # No ON DELETE action: companies are never deleted (the sync only deactivates them).
    company_id: Mapped[int] = mapped_column(ForeignKey("companies.id"))
    accession_no: Mapped[str] = mapped_column(String(20))  # dashed form, 0000320193-24-000123
    form_type: Mapped[str] = mapped_column(String)
    # The SEC's own filing date, which can differ from the date part of the acceptance time:
    # a filing accepted at 00:19 UTC on the 7th was filed on the 6th in New York.
    filing_date: Mapped[date] = mapped_column(Date)
    # Acceptance time (acceptanceDateTime); the start of the ingestion-lag measurement.
    filed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    period_of_report: Mapped[date | None] = mapped_column(Date)  # reportDate; blank for 8-K, 4, ...
    # Filled from the XBRL cover-page tags (dei:DocumentFiscalYearFocus and
    # DocumentFiscalPeriodFocus), never derived from dates. NULL until then, and for filings
    # without XBRL cover data.
    fiscal_year: Mapped[int | None] = mapped_column(Integer)
    fiscal_period: Mapped[str | None] = mapped_column(String)  # FY, Q1, Q2, Q3 as XBRL writes it
    primary_doc_url: Mapped[str] = mapped_column(String)
    raw_path: Mapped[str | None] = mapped_column(
        String
    )  # relative to RAW_DATA_DIR; set on download
    # default= lets the ORM set the value on flush; reading an unloaded server default would
    # trigger a lazy load, which fails under async.
    status: Mapped[str] = mapped_column(
        String, default="discovered", server_default=text("'discovered'")
    )
    parser_version: Mapped[str | None] = mapped_column(String)
    parsed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # Why the last step failed, as '<ExceptionName>: <message>'. Set only with status 'failed'.
    # A failed row with raw_path NULL failed to download; one with raw_path set failed later.
    error: Mapped[str | None] = mapped_column(Text)
