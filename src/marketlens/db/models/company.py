from sqlalchemy import (
    BigInteger,
    Boolean,
    CheckConstraint,
    Identity,
    String,
    UniqueConstraint,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column

from marketlens.db.base import Base


class Company(Base):
    """A listed company. Seeded from the SEC ticker map plus config/universe.yaml."""

    __tablename__ = "companies"
    __table_args__ = (
        UniqueConstraint("cik"),
        UniqueConstraint("ticker"),
        CheckConstraint("cik ~ '^[0-9]{10}$'", name="cik_10_digits"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    cik: Mapped[str] = mapped_column(String(10))
    ticker: Mapped[str] = mapped_column(String)
    name: Mapped[str | None] = mapped_column(String)
    sector: Mapped[str | None] = mapped_column(String)
    industry: Mapped[str | None] = mapped_column(String)
    sic: Mapped[str | None] = mapped_column(String(4))
    exchange: Mapped[str | None] = mapped_column(String)
    fiscal_year_end: Mapped[str | None] = mapped_column(String(4))  # MMDD, as the SEC reports it
    # default= lets the ORM set the value on flush; reading an unloaded server default would
    # trigger a lazy load, which fails under async.
    in_universe: Mapped[bool] = mapped_column(Boolean, default=False, server_default=text("false"))
