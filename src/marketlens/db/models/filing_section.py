from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    Float,
    ForeignKey,
    Identity,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.dialects.postgresql import ARRAY
from sqlalchemy.orm import Mapped, mapped_column

from marketlens.db.base import Base


class FilingSection(Base):
    """One Item of a filing, as the Item parser found it (spec read-api.md 2.1).

    `text` is `visible_text(document)[char_start:char_end]`. The offsets hold only for the
    `filings.parser_version` that produced the row. An Item that was not found has no row; its
    status is in `filings.item_statuses`.
    """

    __tablename__ = "filing_sections"
    __table_args__ = (
        UniqueConstraint("filing_id", "item_code"),
        CheckConstraint(
            "item_code in ('1', '1A', '7', '7A', '8', 'I.2', 'II.1A')", name="item_code_known"
        ),
        CheckConstraint(
            "section_kind in ('business', 'risk_factors', 'mdna', 'market_risk', 'financials')",
            name="section_kind_known",
        ),
        CheckConstraint(
            "parse_method in ('heading', 'section_title', 'llm_assisted')",
            name="parse_method_known",
        ),
        CheckConstraint("parse_confidence between 0.5 and 1", name="parse_confidence_in_range"),
        CheckConstraint("char_start >= 0 and char_end > char_start", name="offsets_in_order"),
        CheckConstraint("char_count = char_end - char_start", name="char_count_matches_offsets"),
        # The section endpoint serves char_count as the length of the text without reading it.
        CheckConstraint("char_count = length(text)", name="char_count_matches_text"),
        # NULL passes: the positions are unknown. An empty array does too (its first element is
        # NULL), but the code never writes one.
        CheckConstraint("paragraph_starts[1] = 0", name="paragraph_starts_from_zero"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    filing_id: Mapped[int] = mapped_column(ForeignKey("filings.id", ondelete="CASCADE"))
    item_code: Mapped[str] = mapped_column(String)  # 10-K: 1, 1A, 7, 7A, 8. 10-Q: I.2, II.1A
    section_kind: Mapped[str] = mapped_column(String)  # the same for both forms; for filters
    title: Mapped[str] = mapped_column(String)  # the heading as printed; never used as a name
    text: Mapped[str] = mapped_column(Text)
    char_start: Mapped[int] = mapped_column(Integer)
    char_end: Mapped[int] = mapped_column(Integer)
    char_count: Mapped[int] = mapped_column(Integer)
    parse_method: Mapped[str] = mapped_column(String)
    parse_confidence: Mapped[float] = mapped_column(Float)
    # Offsets in `text` where a line starts, ascending: the text itself has no line breaks (spec
    # web-pages.md 5). NULL for a row stored before the column existed.
    paragraph_starts: Mapped[list[int] | None] = mapped_column(ARRAY(Integer))
