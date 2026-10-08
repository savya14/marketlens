"""Tests for the selection rules in tests/fixtures/sec/build_fixtures.py.

They load the script by path and feed it small synthetic data in a temporary directory. They never
read the real raw SEC files, never write to tests/fixtures/sec, and never call `main()`: the script
is a tool run by hand, not part of the suite.
"""

import importlib.util
import json
from pathlib import Path
from types import ModuleType
from typing import Any

import pytest
import yaml

from tests.helpers import SEC_FIXTURES

SCRIPT = SEC_FIXTURES / "build_fixtures.py"


def load_script() -> ModuleType:
    spec = importlib.util.spec_from_file_location("build_fixtures", SCRIPT)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.fixture
def bf() -> ModuleType:
    return load_script()


def entry(ticker: str, cik: int) -> dict[str, Any]:
    return {"cik_str": cik, "ticker": ticker, "title": f"{ticker} INC"}


def table(forms: list[str]) -> dict[str, list[Any]]:
    return {
        "accessionNumber": [f"acc-{i}" for i in range(len(forms))],
        "form": forms,
        "items": [f"item-{i}" for i in range(len(forms))],
    }


def test_importing_the_script_has_no_side_effects(tmp_path: Path) -> None:
    before = {p: p.stat().st_mtime_ns for p in SEC_FIXTURES.glob("*.json")}

    load_script()

    assert {p: p.stat().st_mtime_ns for p in SEC_FIXTURES.glob("*.json")} == before


def test_select_ticker_entries_keeps_universe_cik_and_extras_in_key_order(bf: ModuleType) -> None:
    ticker_map = {
        "0": entry("AAA", 1),
        "5": entry("BBB", 2),
        "3": entry("BBB-P", 2),
        "9": entry("CCC", 3),
        "7": entry("DDD", 4),
    }

    kept = bf.select_ticker_entries(ticker_map, universe=["AAA"], cik=2, extra_tickers=["DDD"])

    # BBB and BBB-P through the CIK, DDD as an extra, CCC dropped; original keys, sorted by number.
    assert list(kept) == ["0", "3", "5", "7"]
    assert kept["5"] == ticker_map["5"]


def test_select_ticker_entries_rejects_a_universe_ticker_the_sec_does_not_list(
    bf: ModuleType,
) -> None:
    with pytest.raises(ValueError, match="ZZZ"):
        bf.select_ticker_entries({"0": entry("AAA", 1)}, ["AAA", "ZZZ"], cik=1, extra_tickers=[])


def test_select_ticker_entries_rejects_a_missing_extra_ticker(bf: ModuleType) -> None:
    with pytest.raises(ValueError, match="GOOG"):
        bf.select_ticker_entries({"0": entry("AAA", 1)}, ["AAA"], cik=1, extra_tickers=["GOOG"])


def test_pick_rows_keeps_the_first_rows_of_each_form_in_original_order(bf: ModuleType) -> None:
    forms = ["8-K", "10-K", "8-K", "424B2", "8-K", "424B2"]

    picked = bf.pick_rows(table(forms), (("8-K", 2), ("424B2", 1)))

    assert picked["form"] == ["8-K", "8-K", "424B2"]
    # The parallel columns stay aligned with the rows that were kept.
    assert picked["accessionNumber"] == ["acc-0", "acc-2", "acc-3"]
    assert picked["items"] == ["item-0", "item-2", "item-3"]


def test_pick_rows_does_not_modify_its_input(bf: ModuleType) -> None:
    original = table(["8-K", "10-K"])

    bf.pick_rows(original, (("8-K", 1),))

    assert original == table(["8-K", "10-K"])


def test_pick_rows_fails_loudly_when_a_form_has_too_few_rows(bf: ModuleType) -> None:
    with pytest.raises(ValueError, match="10-Q"):
        bf.pick_rows(table(["8-K"]), (("10-Q", 1),))


def test_trim_submissions_cuts_recent_and_files_and_leaves_the_rest(
    bf: ModuleType, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(bf, "RECENT_QUOTA", (("8-K", 1),))
    monkeypatch.setattr(bf, "FILES_KEPT", 2)
    files = [{"name": f"page-{i}.json", "filingCount": 10} for i in range(4)]
    submissions: dict[str, Any] = {
        "cik": "0000000001",
        "name": "ACME",
        "filings": {"recent": table(["10-K", "8-K", "8-K"]), "files": files},
    }

    trimmed = bf.trim_submissions(submissions)

    assert trimmed["cik"] == "0000000001"  # still the padded string
    assert trimmed["name"] == "ACME"
    assert trimmed["filings"]["recent"]["form"] == ["8-K"]
    assert trimmed["filings"]["files"] == files[:2]
    assert len(submissions["filings"]["files"]) == 4  # the input is untouched
    assert len(submissions["filings"]["recent"]["form"]) == 3


def test_keep_recent_periods_filters_by_end_date_and_keeps_the_description(bf: ModuleType) -> None:
    concept = {
        "label": "Net income",
        "description": "What is left.",
        "units": {
            "USD": [{"end": "2023-01-01", "val": 1}, {"end": "2024-06-30", "val": 2}],
            "shares": [{"end": "2020-01-01", "val": 3}],
        },
    }

    trimmed = bf.keep_recent_periods(concept, "2023-12-31")

    assert trimmed["label"] == "Net income"
    assert trimmed["description"] == "What is left."
    assert trimmed["units"] == {"USD": [{"end": "2024-06-30", "val": 2}]}  # empty unit dropped


def test_keep_recent_periods_keeps_every_report_of_the_same_period(bf: ModuleType) -> None:
    # The same period reported by several filings must all survive; that is the XBRL quirk.
    facts = [
        {"end": "2024-12-31", "accn": "a-1", "fy": 2024},
        {"end": "2024-12-31", "accn": "a-2", "fy": 2025},
    ]

    trimmed = bf.keep_recent_periods({"units": {"USD": facts}}, "2023-12-31")

    assert trimmed["units"]["USD"] == facts


def test_keep_recent_periods_fails_when_nothing_is_left(bf: ModuleType) -> None:
    with pytest.raises(ValueError, match="no facts"):
        bf.keep_recent_periods({"units": {"USD": [{"end": "2001-01-01"}]}}, "2023-12-31")


def test_keep_last_facts_keeps_the_tail_of_each_unit(bf: ModuleType) -> None:
    concept = {"label": "L", "units": {"USD": [{"n": 1}, {"n": 2}, {"n": 3}], "pure": [{"n": 9}]}}

    trimmed = bf.keep_last_facts(concept, 2)

    assert trimmed == {"label": "L", "units": {"USD": [{"n": 2}, {"n": 3}], "pure": [{"n": 9}]}}


def test_trim_company_facts_applies_the_rule_for_each_taxonomy(
    bf: ModuleType, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(bf, "US_GAAP_CONCEPTS", ("Keep",))
    monkeypatch.setattr(bf, "OTHER_TAXONOMY_CONCEPTS", 1)
    monkeypatch.setattr(bf, "OTHER_TAXONOMY_FACTS", 1)
    monkeypatch.setattr(bf, "FACTS_SINCE", "2023-12-31")

    def concept(*ends: str) -> dict[str, Any]:
        return {"label": "L", "units": {"USD": [{"end": end} for end in ends]}}

    company_facts = {
        "cik": 19617,
        "entityName": "ACME",
        "facts": {
            "us-gaap": {"Keep": concept("2022-01-01", "2024-01-01"), "Drop": concept("2024-01-01")},
            "dei": {"Float": concept("2020-01-01", "2025-01-01"), "Other": concept("2025-01-01")},
            "srt": {"First": concept("2020-01-01", "2021-01-01"), "Second": concept("2024-01-01")},
        },
    }

    trimmed = bf.trim_company_facts(company_facts)

    assert list(trimmed) == ["cik", "entityName", "facts"]
    assert type(trimmed["cik"]) is int
    assert list(trimmed["facts"]["us-gaap"]) == ["Keep"]
    assert trimmed["facts"]["us-gaap"]["Keep"]["units"]["USD"] == [{"end": "2024-01-01"}]
    assert list(trimmed["facts"]["dei"]) == ["Float", "Other"]  # every dei concept, by date
    assert trimmed["facts"]["dei"]["Float"]["units"]["USD"] == [{"end": "2025-01-01"}]
    assert list(trimmed["facts"]["srt"]) == ["First"]  # first concept, last fact
    assert trimmed["facts"]["srt"]["First"]["units"]["USD"] == [{"end": "2021-01-01"}]


def make_raw_files(raw_dir: Path, bf: ModuleType) -> None:
    """A tiny raw directory for company 1, shaped like the real SEC responses."""
    raw_dir.mkdir()
    page_name = "CIK0000000001-submissions-001.json"
    submissions = {
        "cik": "0000000001",
        "filings": {
            "recent": table(["10-K", "8-K"]),
            "files": [{"name": page_name}, {"name": "CIK0000000001-submissions-002.json"}],
        },
    }
    facts = {
        "cik": 1,
        "entityName": "ACME",
        "facts": {"us-gaap": {"Keep": {"label": "L", "units": {"USD": [{"end": "2024-01-01"}]}}}},
    }
    (raw_dir / "company_tickers.json").write_text(json.dumps({"0": entry("AAA", 1)}))
    (raw_dir / "CIK0000000001.json").write_text(json.dumps(submissions))
    (raw_dir / page_name).write_text(json.dumps(table(["8-K", "4"])))
    (raw_dir / "companyfacts_CIK0000000001.json").write_text(json.dumps(facts))


@pytest.fixture
def small_world(
    bf: ModuleType, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> tuple[ModuleType, Path, Path]:
    """The script pointed at a synthetic universe, small quotas, and temporary directories."""
    (tmp_path / "config").mkdir()
    (tmp_path / "config" / "universe.yaml").write_text(
        yaml.safe_dump({"companies": [{"ticker": "AAA", "sector": "Energy"}]})
    )
    monkeypatch.setattr(bf, "ROOT", tmp_path)
    monkeypatch.setattr(bf, "EXTRA_TICKERS", ())
    monkeypatch.setattr(bf, "RECENT_QUOTA", (("8-K", 1),))
    monkeypatch.setattr(bf, "PAGE_QUOTA", (("4", 1),))
    monkeypatch.setattr(bf, "US_GAAP_CONCEPTS", ("Keep",))
    make_raw_files(tmp_path / "raw", bf)
    return bf, tmp_path / "raw", tmp_path / "out"


def test_build_writes_the_four_fixture_files(small_world: tuple[ModuleType, Path, Path]) -> None:
    bf, raw_dir, out_dir = small_world
    out_dir.mkdir()

    sizes = bf.build(raw_dir, out_dir, cik=1)

    expected = {
        "company_tickers.json",
        "submissions_CIK0000000001.json",
        "CIK0000000001-submissions-001.json",
        "companyfacts_CIK0000000001.json",
    }
    assert set(sizes) == expected
    assert {p.name for p in out_dir.iterdir()} == expected
    page = json.loads((out_dir / "CIK0000000001-submissions-001.json").read_text())
    assert page["form"] == ["4"]  # still bare columns, no wrapper
    submissions = json.loads((out_dir / "submissions_CIK0000000001.json").read_text())
    assert submissions["cik"] == "0000000001"


def test_build_stops_when_the_first_extra_page_is_not_page_001(
    small_world: tuple[ModuleType, Path, Path],
) -> None:
    bf, raw_dir, out_dir = small_world
    path = raw_dir / "CIK0000000001.json"
    submissions = json.loads(path.read_text())
    submissions["filings"]["files"][0]["name"] = "CIK0000000001-submissions-007.json"
    path.write_text(json.dumps(submissions))
    out_dir.mkdir()

    with pytest.raises(ValueError, match="submissions-007"):
        bf.build(raw_dir, out_dir, cik=1)


def test_build_points_at_the_curl_commands_when_a_raw_file_is_missing(
    small_world: tuple[ModuleType, Path, Path],
) -> None:
    bf, raw_dir, out_dir = small_world
    (raw_dir / "company_tickers.json").unlink()
    out_dir.mkdir()

    with pytest.raises(FileNotFoundError, match="curl"):
        bf.build(raw_dir, out_dir, cik=1)


def test_build_refuses_output_over_the_size_budget(
    small_world: tuple[ModuleType, Path, Path], monkeypatch: pytest.MonkeyPatch
) -> None:
    bf, raw_dir, out_dir = small_world
    monkeypatch.setattr(bf, "SIZE_BUDGET_BYTES", 10)
    out_dir.mkdir()

    with pytest.raises(ValueError, match="budget"):
        bf.build(raw_dir, out_dir, cik=1)
