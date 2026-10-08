"""Build the trimmed companyfacts fixtures for the metric resolver (spec xbrl-facts.md 9.2).

NOT part of the test suite: nothing matches `test_*.py` and nothing runs at import. Run by hand:

    uv run python tests/fixtures/sec/build_facts_fixtures.py

It reads the real payloads that the facts task or the admin ingest cached in
data/raw/_json/companyfacts (git-ignored) and writes
tests/fixtures/sec/companyfacts_<TICKER>.json.xz for the companies below. Selection is by rule:
the concepts of config/concept_map.yaml (every candidate and override), forms 10-K and 10-Q,
periods ending on or after 2017-06-01 (NVDA's mis-dated context of spec 6.5 ends 2017-07-30).
The file is compact JSON, xz-compressed.

Why each company is here:

    AAPL   September, 52/53 weeks; revenue concept switch; no discrete Q4 in recent 10-Ks
    COST   August; 12/12/12/16-week quarters; a 16-week Q4 in older 10-Ks; `pure` EPS units
    NVDA   January; years named ahead of the calendar; wrong SEC labels on untagged 10-Qs
    DE     October; Revenues against SalesRevenueNet; rounding-only revisions; 10-K/A rows
    GOOGL  three share classes: no cover share count, CommonStockSharesOutstanding present
"""

import json
import lzma
import sys
from pathlib import Path

import yaml

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
CACHE = ROOT / "data" / "raw" / "_json" / "companyfacts"
COMPANIES = {"AAPL": 320193, "COST": 909832, "NVDA": 1045810, "DE": 315189, "GOOGL": 1652044}
FORMS = {"10-K", "10-Q", "10-K/A", "10-Q/A"}
ENDS_FROM = "2017-06-01"


def wanted_concepts() -> set[tuple[str, str]]:
    document = yaml.safe_load((ROOT / "config" / "concept_map.yaml").read_text())
    concepts = {tuple(c.split(":", 1)) for m in document["metrics"].values() for c in m["concepts"]}
    for changes in document.get("overrides", {}).values():
        concepts |= {tuple(c.split(":", 1)) for o in changes.values() for c in o["concepts"]}
    return {(taxonomy, name) for taxonomy, name in concepts}


def trim(payload: dict, keep: set[tuple[str, str]]) -> dict:
    facts: dict = {}
    for taxonomy, name in sorted(keep):
        body = payload["facts"].get(taxonomy, {}).get(name)
        if body is None:
            continue
        units = {
            unit: [r for r in rows if r["form"] in FORMS and r["end"] >= ENDS_FROM]
            for unit, rows in body["units"].items()
        }
        units = {unit: rows for unit, rows in units.items() if rows}
        if units:
            facts.setdefault(taxonomy, {})[name] = {"label": body.get("label"), "units": units}
    return {"cik": payload["cik"], "entityName": payload["entityName"], "facts": facts}


def main() -> int:
    keep = wanted_concepts()
    for ticker, cik in COMPANIES.items():
        source = CACHE / f"CIK{cik:010d}.json"
        if not source.exists():
            sys.stderr.write(f"missing {source}: run the facts ingest (or make run-task) first\n")
            return 1
        trimmed = trim(json.loads(source.read_text()), keep)
        data = json.dumps(trimmed, separators=(",", ":"), sort_keys=True).encode()
        target = HERE / f"companyfacts_{ticker}.json.xz"
        target.write_bytes(lzma.compress(data, preset=9))
        rows = sum(
            len(r)
            for t in trimmed["facts"].values()
            for c in t.values()
            for r in c["units"].values()
        )
        sys.stdout.write(
            f"{ticker}: {rows:,} rows, {len(data) // 1024} KB json, "
            f"{target.stat().st_size // 1024} KB xz\n"
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
