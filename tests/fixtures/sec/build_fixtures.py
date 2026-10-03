"""Build the trimmed SEC fixtures in this directory from real SEC responses (JPMorgan, CIK 19617).

NOT part of the test suite: the file name does not match `test_*.py`, nothing runs at import, and
no test calls `main()`. Run it by hand when the fixtures need regenerating:

    uv run python tests/fixtures/sec/build_fixtures.py

1. Download the raw files into tests/fixtures/sec/raw/ (git-ignored, about 14 MB). The SEC's fair
   access rules need a User-Agent that names you and a contact address, so replace the placeholder:

       UA="MarketLens you@example.com"
       cd tests/fixtures/sec && mkdir -p raw && cd raw
       curl --compressed -A "$UA" -O https://www.sec.gov/files/company_tickers.json
       curl --compressed -A "$UA" -O https://data.sec.gov/submissions/CIK0000019617.json
       curl --compressed -A "$UA" -O \
         https://data.sec.gov/submissions/CIK0000019617-submissions-001.json
       curl --compressed -A "$UA" -o companyfacts_CIK0000019617.json \
         https://data.sec.gov/api/xbrl/companyfacts/CIK0000019617.json

   `CIK0000019617-submissions-001.json` is the page named by `filings.files[0].name` in the
   submissions file; the script stops with a clear error if that name is different.

2. Run the script. It writes four files next to itself, which the `sec_fixtures` fixture in
   tests/conftest.py reads:

       company_tickers.json                  all 50 universe tickers, JPM's other tickers, GOOG
       submissions_CIK0000019617.json        main submissions file, `recent` cut to a few rows
       CIK0000019617-submissions-001.json    the extra page, kept as bare top-level columns
       companyfacts_CIK0000019617.json       a few XBRL concepts, recent periods only

The SEC data moves on, so regenerated files will contain newer filings and facts. The tests check
the shape, not specific values.

Real quirks kept on purpose (tests/unit/test_sec_fixtures.py guards them):

- The extra submissions page has the filing columns at the top level: no `filings.recent`
  wrapper, and no `cik` key at all.
- The CIK is a zero-padded string in submissions ("0000019617") but an integer in company facts
  (`cik`) and in the ticker map (`cik_str`).
- Several tickers share one CIK (JPM's preferred stock, and Alphabet's GOOG and GOOGL).
- Most of JPM's filings are structured-note prospectuses (424B2, FWP), so a few of those rows stay.
- A fiscal period is reported by several filings, with `fy` and `fp` describing the filing and not
  the period, and only some facts carry a `frame`.

Selection is by rule, not at random, so the output is the same for the same input.
"""

import argparse
import copy
import json
import sys
from collections.abc import Iterable, Sequence
from pathlib import Path
from typing import Any

import yaml

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]

CIK = 19617
EXTRA_TICKERS = ("GOOG",)  # second Alphabet share class: the same CIK as GOOGL, kept on purpose

# (form, number of rows to keep): the first rows of each form in the SEC's newest-first order.
RECENT_QUOTA = (
    ("10-K", 1),
    ("10-Q", 2),
    ("8-K", 3),
    ("4", 1),
    ("SCHEDULE 13G/A", 1),
    ("144", 1),
    ("424B2", 2),
    ("FWP", 1),
    ("424B3", 1),
)
PAGE_QUOTA = (
    ("8-K", 1),
    ("4", 1),
    ("SCHEDULE 13G/A", 1),
    ("144", 1),
    ("424B2", 3),
    ("FWP", 1),
    ("424B3", 1),
    ("424B8", 1),
)
FILES_KEPT = 3  # entries kept from filings.files; only page 001 is stored as a fixture

FACTS_SINCE = "2023-12-31"  # keep facts for periods ending on or after this date
US_GAAP_CONCEPTS = (
    "Revenues",
    "NetIncomeLoss",
    "EarningsPerShareDiluted",
    "Assets",
    "Liabilities",
    "StockholdersEquity",
    "NoninterestExpense",
    "CommonStockSharesOutstanding",
)
OTHER_TAXONOMY_CONCEPTS = 2  # first concepts in file order, for taxonomies other than us-gaap/dei
OTHER_TAXONOMY_FACTS = 3  # last facts per unit, in file order

SIZE_BUDGET_BYTES = 200_000


def select_ticker_entries(
    ticker_map: dict[str, dict[str, Any]],
    universe: Iterable[str],
    cik: int,
    extra_tickers: Iterable[str],
) -> dict[str, dict[str, Any]]:
    """Keep the entries for the universe tickers, every ticker of `cik`, and the extra tickers.

    Original keys are kept, so the result has the SEC's non-contiguous string keys.
    """
    universe = list(universe)
    wanted = set(universe) | set(extra_tickers)
    present = {entry["ticker"] for entry in ticker_map.values()}
    missing = sorted(wanted - present)
    if missing:
        raise ValueError(f"tickers not in the SEC ticker map: {missing}")
    kept = {
        key: entry
        for key, entry in ticker_map.items()
        if entry["ticker"] in wanted or entry["cik_str"] == cik
    }
    return dict(sorted(kept.items(), key=lambda item: int(item[0])))


def pick_rows(
    table: dict[str, list[Any]], quota: Sequence[tuple[str, int]]
) -> dict[str, list[Any]]:
    """Keep the first `n` rows of each form, in original order, across all parallel columns."""
    forms = table["form"]
    indexes: set[int] = set()
    for form, wanted in quota:
        found = [i for i, value in enumerate(forms) if value == form][:wanted]
        if len(found) < wanted:
            raise ValueError(f"need {wanted} rows of form {form!r}, found {len(found)}")
        indexes.update(found)
    keep = sorted(indexes)
    return {column: [values[i] for i in keep] for column, values in table.items()}


def trim_submissions(submissions: dict[str, Any]) -> dict[str, Any]:
    trimmed = copy.deepcopy(submissions)
    filings = trimmed["filings"]
    filings["recent"] = pick_rows(filings["recent"], RECENT_QUOTA)
    filings["files"] = filings["files"][:FILES_KEPT]
    return trimmed


def keep_recent_periods(concept: dict[str, Any], since: str) -> dict[str, Any]:
    """Keep every fact whose period ends on or after `since`, so repeats across filings survive."""
    trimmed = {key: value for key, value in concept.items() if key != "units"}
    trimmed["units"] = {
        unit: [fact for fact in facts if fact["end"] >= since]
        for unit, facts in concept["units"].items()
    }
    if not any(trimmed["units"].values()):
        raise ValueError("no facts left after trimming")
    trimmed["units"] = {unit: facts for unit, facts in trimmed["units"].items() if facts}
    return trimmed


def keep_last_facts(concept: dict[str, Any], count: int) -> dict[str, Any]:
    trimmed = {key: value for key, value in concept.items() if key != "units"}
    trimmed["units"] = {unit: facts[-count:] for unit, facts in concept["units"].items()}
    return trimmed


def trim_company_facts(company_facts: dict[str, Any]) -> dict[str, Any]:
    taxonomies: dict[str, Any] = {}
    for name, concepts in company_facts["facts"].items():
        if name == "us-gaap":
            taxonomies[name] = {
                concept: keep_recent_periods(concepts[concept], FACTS_SINCE)
                for concept in US_GAAP_CONCEPTS
            }
        elif name == "dei":
            taxonomies[name] = {
                concept: keep_recent_periods(body, FACTS_SINCE)
                for concept, body in concepts.items()
            }
        else:
            first = list(concepts)[:OTHER_TAXONOMY_CONCEPTS]
            taxonomies[name] = {
                concept: keep_last_facts(concepts[concept], OTHER_TAXONOMY_FACTS)
                for concept in first
            }
    return {key: value for key, value in company_facts.items() if key != "facts"} | {
        "facts": taxonomies
    }


def write_json(path: Path, body: Any) -> int:
    data = (json.dumps(body, indent=1, ensure_ascii=False) + "\n").encode("utf-8")
    path.write_bytes(data)
    return len(data)


def read_json(path: Path) -> Any:
    if not path.exists():
        raise FileNotFoundError(
            f"{path} is missing; see the curl commands in this file's docstring"
        )
    return json.loads(path.read_bytes())


def build(raw_dir: Path, out_dir: Path, cik: int = CIK) -> dict[str, int]:
    """Read the raw SEC files from `raw_dir`, write the trimmed fixtures to `out_dir`.

    Returns the size in bytes of every file written.
    """
    cik10 = f"{cik:010d}"
    universe = [
        c["ticker"]
        for c in yaml.safe_load((ROOT / "config" / "universe.yaml").read_text())["companies"]
    ]

    submissions = read_json(raw_dir / f"CIK{cik10}.json")
    page_name = submissions["filings"]["files"][0]["name"]
    expected_page = f"CIK{cik10}-submissions-001.json"
    if page_name != expected_page:
        raise ValueError(f"filings.files[0] is {page_name!r}, expected {expected_page!r}")

    sizes = {
        "company_tickers.json": write_json(
            out_dir / "company_tickers.json",
            select_ticker_entries(
                read_json(raw_dir / "company_tickers.json"), universe, cik, EXTRA_TICKERS
            ),
        ),
        f"submissions_CIK{cik10}.json": write_json(
            out_dir / f"submissions_CIK{cik10}.json", trim_submissions(submissions)
        ),
        page_name: write_json(
            out_dir / page_name, pick_rows(read_json(raw_dir / page_name), PAGE_QUOTA)
        ),
        f"companyfacts_CIK{cik10}.json": write_json(
            out_dir / f"companyfacts_CIK{cik10}.json",
            trim_company_facts(read_json(raw_dir / f"companyfacts_CIK{cik10}.json")),
        ),
    }
    total = sum(sizes.values())
    if total > SIZE_BUDGET_BYTES:
        raise ValueError(f"fixtures total {total} bytes, over the {SIZE_BUDGET_BYTES} budget")
    return sizes


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Build the trimmed SEC fixtures.")
    parser.add_argument("--raw-dir", type=Path, default=HERE / "raw")
    parser.add_argument("--out-dir", type=Path, default=HERE)
    args = parser.parse_args(argv)
    sizes = build(args.raw_dir, args.out_dir)
    for name, size in sizes.items():
        sys.stdout.write(f"{name}: {size:,} bytes\n")
    sys.stdout.write(f"total: {sum(sizes.values()):,} bytes\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
