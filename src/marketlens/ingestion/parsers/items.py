"""The Item parser. NOT WRITTEN YET: this stub fixes the signature so the tests can be collected.

Claude implements this module in two stages (Savya's decision, 2026-10-05; CLAUDE.md). The spec
is docs/specs/item-parser.md and the tests are tests/unit/test_item_parser.py, which are marked
as expected failures while this raises. The
finished parser never raises NotImplementedError: a layout it cannot read comes back as a result
with `status == "unsupported"` and a warning.
"""

from marketlens.ingestion.parsers.models import ParseResult

PARSER_VERSION = "1"  # recorded in filings.parser_version; bump it when the output changes


def parse_items(document: bytes, form_type: str) -> ParseResult:
    """Split one filing (raw bytes, as downloaded) into the Items we index."""
    raise NotImplementedError("the Item parser is not written yet; see docs/specs/item-parser.md")
