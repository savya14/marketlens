"""Tests for tests/fixtures/filings/build_filings.py.

The script is loaded by path and fed small synthetic documents in a temporary directory. It never
reads the real data/raw, never writes to tests/fixtures/filings, and is a tool run by hand, not
part of the suite.
"""

import hashlib
import importlib.util
import json
import lzma
from pathlib import Path
from types import ModuleType
from typing import Any

import pytest
import yaml

from tests.conftest import FILINGS_FIXTURES

SCRIPT = FILINGS_FIXTURES / "build_filings.py"

# Not valid UTF-8 on purpose: the bytes must come back untouched.
DOC_A = b"<html><body>Total net sales\xa0were $1 million. Caf\xe9.</body></html>\n"
DOC_B = (
    b'<html xmlns:ix="http://www.xbrl.org/2013/inlineXBRL"><ix:nonNumeric>x</ix:nonNumeric></html>'
)
DOC_C = b"<html>a third filing</html>"


def load_script() -> ModuleType:
    spec = importlib.util.spec_from_file_location("build_filings", SCRIPT)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.fixture
def bf() -> ModuleType:
    return load_script()


def entry(
    ticker: str, accession: str, form: str = "10-K", filed: str = "2024-02-01", **extra: Any
) -> dict[str, Any]:
    values: dict[str, Any] = {
        "accession_no": accession,
        "ticker": ticker,
        "form": form,
        "filed": filed,
        "period": "2023-12-31",
        "tags": ["control"],
        "why": "A synthetic document used to test the builder.",
    }
    values.update(extra)
    return values


class World:
    """A raw directory, a selection file, a universe file and an output directory."""

    def __init__(self, root: Path) -> None:
        self.raw = root / "raw"
        self.out = root / "out"
        self.selection = root / "selection.yaml"
        self.universe = root / "universe.yaml"
        self.out.mkdir()
        self.universe.write_text(
            yaml.safe_dump(
                {
                    "companies": [
                        {"ticker": "AAA", "sector": "Energy"},
                        {"ticker": "BBB", "sector": "Utilities"},
                    ]
                }
            )
        )

    def add_document(self, cik: int, accession: str, name: str, data: bytes) -> None:
        folder = self.raw / f"{cik:010d}" / accession
        folder.mkdir(parents=True, exist_ok=True)
        (folder / name).write_bytes(data)

    def select(self, *entries: dict[str, Any]) -> None:
        self.selection.write_text(yaml.safe_dump(list(entries)))


@pytest.fixture
def world(tmp_path: Path) -> World:
    w = World(tmp_path)
    w.add_document(1, "0000000001-24-000001", "aaa-20231231.htm", DOC_A)  # self-filed
    w.add_document(2, "0000999999-24-000002", "d111d10k.htm", DOC_B)  # filed by an agent
    w.select(
        entry("AAA", "0000000001-24-000001"),
        entry(
            "BBB",
            "0000999999-24-000002",
            form="10-Q",
            filed="2024-05-01",
            why="  Two   spaces\n and a newline.  ",
        ),
    )
    return w


def build(bf: ModuleType, w: World) -> list[dict[str, Any]]:
    manifest: list[dict[str, Any]] = bf.build(w.raw, w.out, w.selection, w.universe)
    return manifest


# --------------------------------------------------------------------------------------
# What it writes
# --------------------------------------------------------------------------------------


def test_documents_come_back_byte_for_byte(bf: ModuleType, world: World) -> None:
    manifest = build(bf, world)

    for item, original in zip(manifest, (DOC_A, DOC_B), strict=True):
        assert lzma.decompress((world.out / item["file"]).read_bytes()) == original


def test_the_manifest_describes_each_document(bf: ModuleType, world: World) -> None:
    first, second = build(bf, world)

    assert first == {
        "id": "aaa-10k-2024-02-01",
        "accession_no": "0000000001-24-000001",
        "ticker": "AAA",
        "cik": "0000000001",
        "sector": "Energy",
        "form": "10-K",
        "filed": "2024-02-01",
        "period": "2023-12-31",
        "original_name": "aaa-20231231.htm",
        "source_url": "https://www.sec.gov/Archives/edgar/data/1/000000000124000001/aaa-20231231.htm",
        "raw_size": len(DOC_A),
        "sha256": hashlib.sha256(DOC_A).hexdigest(),
        "file": "aaa-10k-2024-02-01.htm.xz",
        "xz_size": (world.out / "aaa-10k-2024-02-01.htm.xz").stat().st_size,
        "filer_prefix": "0000000001",
        "self_filed": True,
        "inline_xbrl": False,
        "tags": ["control"],
        "why": "A synthetic document used to test the builder.",
    }
    assert (second["id"], second["form"], second["sector"]) == (
        "bbb-10q-2024-05-01",
        "10-Q",
        "Utilities",
    )
    assert second["self_filed"] is False and second["filer_prefix"] == "0000999999"
    assert second["inline_xbrl"] is True
    assert second["why"] == "Two spaces and a newline."  # whitespace collapsed


def test_the_manifest_file_matches_the_returned_manifest(bf: ModuleType, world: World) -> None:
    manifest = build(bf, world)

    assert json.loads((world.out / "manifest.json").read_text()) == manifest
    assert (world.out / "manifest.json").read_text().endswith("}\n]\n")


def test_ids_are_ticker_form_and_date(bf: ModuleType) -> None:
    assert (
        bf.document_id({"ticker": "BRK-B", "form": "10-K", "filed": "2019-02-25"})
        == "brk-b-10k-2019-02-25"
    )
    assert (
        bf.document_id({"ticker": "MS", "form": "10-Q", "filed": "2019-05-03"})
        == "ms-10q-2019-05-03"
    )


# --------------------------------------------------------------------------------------
# Running it again
# --------------------------------------------------------------------------------------


def test_compression_is_deterministic(bf: ModuleType) -> None:
    assert bf.compress(DOC_A) == bf.compress(DOC_A)


def test_a_second_run_changes_nothing_on_disk(bf: ModuleType, world: World) -> None:
    first = build(bf, world)
    stamps = {p.name: p.stat().st_mtime_ns for p in world.out.iterdir()}

    second = build(bf, world)

    assert second == first
    # Files that were already right are left alone: no git churn on a rebuild.
    for item in first:
        assert (world.out / item["file"]).stat().st_mtime_ns == stamps[item["file"]]


def test_a_changed_source_document_is_recompressed(bf: ModuleType, world: World) -> None:
    build(bf, world)
    world.add_document(1, "0000000001-24-000001", "aaa-20231231.htm", DOC_C)

    manifest = build(bf, world)

    assert lzma.decompress((world.out / manifest[0]["file"]).read_bytes()) == DOC_C
    assert manifest[0]["sha256"] == hashlib.sha256(DOC_C).hexdigest()


def test_a_corrupted_output_file_is_repaired(bf: ModuleType, world: World) -> None:
    manifest = build(bf, world)
    (world.out / manifest[0]["file"]).write_bytes(b"not an xz file")

    build(bf, world)

    assert lzma.decompress((world.out / manifest[0]["file"]).read_bytes()) == DOC_A


def test_files_no_longer_selected_are_removed_and_other_files_are_left_alone(
    bf: ModuleType, world: World
) -> None:
    build(bf, world)
    (world.out / "README.md").write_text("keep me")
    world.select(entry("AAA", "0000000001-24-000001"))

    build(bf, world)

    assert sorted(p.name for p in world.out.glob("*.htm.xz")) == ["aaa-10k-2024-02-01.htm.xz"]
    assert (world.out / "README.md").read_text() == "keep me"


# --------------------------------------------------------------------------------------
# What it refuses
# --------------------------------------------------------------------------------------


def test_a_selected_document_that_is_not_in_raw_is_an_error(bf: ModuleType, world: World) -> None:
    world.select(entry("AAA", "0000000001-24-000777"))

    with pytest.raises(bf.FixtureError, match="0000000001-24-000777"):
        build(bf, world)


def test_a_filing_folder_with_two_files_is_ambiguous(bf: ModuleType, world: World) -> None:
    world.add_document(1, "0000000001-24-000001", "another.htm", DOC_C)

    with pytest.raises(bf.FixtureError, match="several files"):
        build(bf, world)


def test_a_ticker_outside_the_universe_is_an_error(bf: ModuleType, world: World) -> None:
    world.select(entry("ZZZ", "0000000001-24-000001"))

    with pytest.raises(bf.FixtureError, match="ZZZ"):
        build(bf, world)


@pytest.mark.parametrize(
    ("bad", "message"),
    [
        (entry("AAA", "000000000124000001"), "bad accession"),
        (entry("AAA", "0000000001-24-000001", form="8-K"), "form must be one of"),
        (entry("AAA", "0000000001-24-000001", form="10-K/A"), "form must be one of"),
        (entry("AAA", "0000000001-24-000001", why="   "), "written reason"),
        (entry("AAA", "0000000001-24-000001", tags=[]), "tags"),
    ],
)
def test_a_bad_entry_is_refused_with_the_reason(
    bf: ModuleType, world: World, bad: dict[str, Any], message: str
) -> None:
    world.select(bad)

    with pytest.raises(bf.FixtureError, match=message):
        build(bf, world)


def test_a_missing_key_is_refused(bf: ModuleType, world: World) -> None:
    incomplete = entry("AAA", "0000000001-24-000001")
    del incomplete["why"]
    world.select(incomplete)

    with pytest.raises(bf.FixtureError, match="lacks"):
        build(bf, world)


def test_the_same_accession_twice_is_refused(bf: ModuleType, world: World) -> None:
    world.select(
        entry("AAA", "0000000001-24-000001"),
        entry("AAA", "0000000001-24-000001", filed="2024-03-01"),
    )

    with pytest.raises(bf.FixtureError, match="listed twice"):
        build(bf, world)


def test_the_same_ticker_form_and_date_twice_is_refused(bf: ModuleType, world: World) -> None:
    world.add_document(1, "0000000001-24-000003", "other.htm", DOC_C)
    world.select(entry("AAA", "0000000001-24-000001"), entry("AAA", "0000000001-24-000003"))

    with pytest.raises(bf.FixtureError, match="same ticker, form and date"):
        build(bf, world)


@pytest.mark.parametrize("content", ["", "just text", "{a: 1}"])
def test_a_selection_that_is_not_a_list_of_entries_is_refused(
    bf: ModuleType, world: World, content: str
) -> None:
    world.selection.write_text(content)

    with pytest.raises(bf.FixtureError):
        build(bf, world)


def test_a_document_over_the_per_file_cap_is_refused(
    bf: ModuleType, world: World, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(bf, "MAX_FILE_BYTES", 10)

    with pytest.raises(bf.FixtureError, match="compresses to"):
        build(bf, world)


def test_a_set_over_the_total_cap_is_refused(
    bf: ModuleType, world: World, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(bf, "MAX_TOTAL_BYTES", 10)

    with pytest.raises(bf.FixtureError, match="the set compresses to"):
        build(bf, world)


# --------------------------------------------------------------------------------------
# The command line
# --------------------------------------------------------------------------------------


def run_main(bf: ModuleType, w: World) -> int:
    code: int = bf.main(
        [
            "--raw-dir",
            str(w.raw),
            "--out-dir",
            str(w.out),
            "--selection",
            str(w.selection),
            "--universe",
            str(w.universe),
        ]
    )
    return code


def test_main_prints_a_summary_and_exits_zero(
    bf: ModuleType, world: World, capsys: pytest.CaptureFixture[str]
) -> None:
    assert run_main(bf, world) == 0

    assert capsys.readouterr().out.startswith("2 documents: 0.0 MB raw -> 0.00 MB compressed")


def test_main_reports_a_problem_in_one_line_and_exits_one(
    bf: ModuleType, world: World, capsys: pytest.CaptureFixture[str]
) -> None:
    world.select(entry("AAA", "0000000001-24-000777"))

    assert run_main(bf, world) == 1

    captured = capsys.readouterr()
    assert captured.out == ""
    assert captured.err.startswith("error: no document for 0000000001-24-000777")
