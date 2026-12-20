from datetime import date, datetime
from typing import Any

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
from sqlalchemy.dialects.postgresql import JSONB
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
        # The values the cover tags take (356 Q1, 392 Q2, 354 Q3, 351 FY in 1,453 documents; no Q4),
        # and which form can have which (spec xbrl-facts.md 3.4).
        CheckConstraint(
            "fiscal_period is null or fiscal_period in ('Q1', 'Q2', 'Q3', 'FY')",
            name="fiscal_period_known",
        ),
        CheckConstraint(
            "fiscal_period is null or (form_type in ('10-K', '10-Q')"
            " and (form_type = '10-K') = (fiscal_period = 'FY'))",
            name="fiscal_period_matches_form",
        ),
        CheckConstraint(
            "fiscal_year is null or fiscal_year between 2000 and 2100",
            name="fiscal_year_plausible",
        ),
        # A step that moves a failed row on must clear the message.
        CheckConstraint("error is null or status = 'failed'", name="error_only_when_failed"),
        CheckConstraint(
            "parse_status is null or parse_status in ('ok', 'partial', 'unsupported')",
            name="parse_status_known",
        ),
        CheckConstraint(
            "(parse_status is null) = (item_statuses is null)",
            name="parse_status_and_item_statuses_together",
        ),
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
    # What the Item parser concluded (spec read-api.md 2.2); both NULL until the filing is parsed.
    # item_statuses: {"7": {"status": "found"}, "7A": {"status": "combined", "combined_into": "7"}}
    parse_status: Mapped[str | None] = mapped_column(String)  # ok, partial, unsupported
    item_statuses: Mapped[dict[str, Any] | None] = mapped_column(JSONB(none_as_null=True))
    # Why the last step failed, as '<ExceptionName>: <message>'. Set only with status 'failed'.
    # A failed row with raw_path NULL failed to download; one with raw_path set failed later.
    error: Mapped[str | None] = mapped_column(Text)
