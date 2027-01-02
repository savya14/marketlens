from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import (
    BigInteger,
    Boolean,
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
    false,
    func,
)
from sqlalchemy.dialects.postgresql import ARRAY
from sqlalchemy.orm import Mapped, mapped_column

from marketlens.db.base import Base

DERIVATIONS = ("reported", "ytd_difference", "fy_minus_9m", "sum_of_quarters")


class MetricResolved(Base):
    """One value of one metric for one fiscal period, with where it came from (spec 3.2).

    Rebuilt per company by `ingestion/metrics.py`; a derived value says so in `derivation`.
    """

    __tablename__ = "metrics_resolved"
    __table_args__ = (
        UniqueConstraint("company_id", "metric", "fiscal_year", "fiscal_period"),
        CheckConstraint(
            "fiscal_period in ('Q1', 'Q2', 'Q3', 'Q4', 'FY')", name="fiscal_period_known"
        ),
        CheckConstraint(
            "derivation in ('reported', 'ytd_difference', 'fy_minus_9m', 'sum_of_quarters')",
            name="derivation_known",
        ),
        CheckConstraint("unit in ('USD', 'shares', 'USD/shares')", name="unit_known"),
        CheckConstraint(
            "period_start is null or period_start <= period_end", name="period_in_order"
        ),
        CheckConstraint("cardinality(source_fact_ids) >= 1", name="has_source"),
        CheckConstraint("split_factor > 0", name="split_factor_positive"),
        CheckConstraint("unit_scale > 0", name="unit_scale_positive"),
        Index(
            "ix_metrics_resolved_metric_fiscal_year_fiscal_period",
            "metric",
            "fiscal_year",
            "fiscal_period",
        ),
        Index(
            "ix_metrics_resolved_company_id_metric_period_end", "company_id", "metric", "period_end"
        ),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    company_id: Mapped[int] = mapped_column(ForeignKey("companies.id"))
    metric: Mapped[str] = mapped_column(String)  # a key of config/concept_map.yaml
    fiscal_year: Mapped[int] = mapped_column(Integer)
    fiscal_period: Mapped[str] = mapped_column(String)  # Q1..Q4 and FY; a stock at year end is FY
    period_start: Mapped[date | None] = mapped_column(Date)  # NULL for a stock
    period_end: Mapped[date] = mapped_column(Date)
    value: Mapped[Decimal] = mapped_column(Numeric(30, 6))
    unit: Mapped[str] = mapped_column(String)
    source_concept: Mapped[str] = mapped_column(String)  # us-gaap:Revenues
    source_accession: Mapped[str] = mapped_column(String(20))
    # financial_facts.id of every fact used; an array cannot be a foreign key.
    source_fact_ids: Mapped[list[int]] = mapped_column(ARRAY(BigInteger))
    derivation: Mapped[str] = mapped_column(String)
    restated: Mapped[bool] = mapped_column(Boolean)
    # What a share count was multiplied by and a per-share figure divided by to reach today's
    # basis (spec 6.11): the product of the splits after the filing that first printed the value.
    split_factor: Mapped[Decimal] = mapped_column(
        Numeric(20, 10), server_default="1", default=Decimal(1)
    )
    # What a share count was multiplied by because the company filed it in thousands or in
    # millions (spec 6.13); 1 for every other value.
    unit_scale: Mapped[Decimal] = mapped_column(
        Numeric(20, 0), server_default="1", default=Decimal(1)
    )
    # The company restated only a part of this year: its quarters do not add up to it (spec 6.12).
    mixed_basis: Mapped[bool] = mapped_column(Boolean, server_default=false(), default=False)
    resolver_version: Mapped[str] = mapped_column(String)
    resolved_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
