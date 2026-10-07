"""scripts/show_section.py: the report for one parsed Item, without the database."""

import importlib.util
from pathlib import Path
from types import ModuleType

from marketlens.ingestion.parsers.items import parse_items
from marketlens.ingestion.parsers.text import visible_text
from tests.helpers import ROOT

SCRIPT = ROOT / "scripts" / "show_section.py"


def load_script() -> ModuleType:
    spec = importlib.util.spec_from_file_location("show_section", SCRIPT)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


show = load_script()
FILING = show.StoredFiling("AAA", "10-K", "2024-02-01", "0000000001-24-000001", Path("x.htm"))
PROSE = "The company describes this matter in some detail for its readers. " * 50
DOCUMENT = (
    f"<p>Item 1A. Risk Factors</p><p>{PROSE}</p><p>Item 1B. Unresolved Staff Comments</p>"
    "<p>None.</p><p>Item 7. Discussion</p><p>See Item 8.</p><p>Item 8. Statements</p>"
).encode()


def report(code: str, width: int = 20) -> str:
    return show.describe(FILING, code, parse_items(DOCUMENT, "10-K"), visible_text(DOCUMENT), width)


def test_a_found_item_shows_its_offsets_share_title_and_both_boundaries() -> None:
    text = report("1A")

    assert text.startswith(
        "AAA 10-K filed 2024-02-01 0000000001-24-000001  Item 1A  found via heading"
    )
    assert "title: Risk Factors" in text
    assert "START at offset 0\n<<HERE>>Item 1A. Risk F" in text
    assert "<<HERE>>Item 1B. Unresol" in text  # the next heading ends it


def test_an_item_that_is_not_found_shows_its_status_and_the_candidate() -> None:
    text = report("7")

    assert "Item 7  pointer" in text.splitlines()[0]
    assert "warning pointer, offsets" in text
    assert "CANDIDATE START at" in text and "<<HERE>>Item 7. Discussion" in text


def test_an_item_with_no_candidate_shows_only_its_warning() -> None:
    text = report("7A")

    assert text.splitlines()[0].endswith("Item 7A  not_found")
    assert "warning not_found, offsets None:None" in text
    assert "CANDIDATE" not in text
