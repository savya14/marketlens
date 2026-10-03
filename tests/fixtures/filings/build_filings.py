"""Build the compressed filing fixtures in this directory from the documents in data/raw.

NOT part of the test suite: the file name does not match `test_*.py`, nothing runs at import, and
no test calls `main()`. Run it by hand when the selection changes:

    uv run python tests/fixtures/filings/build_filings.py

It reads selection.yaml (which filings, and why), finds each document under data/raw (the store
that `make download-filings` fills), and writes into this directory:

    <id>.htm.xz     the document, byte for byte, compressed with xz
    manifest.json   one entry per document: ids, sizes, SHA-256 of the original, sector, filer, why

It needs neither the database nor the SEC. Run again, it rewrites nothing that is already right:
xz output is deterministic, and a file whose decompressed bytes already match is left alone, so a
rebuild causes no git churn. Compressed files that are no longer in the selection are removed.

Why xz and one file per document: 188 MB of HTML becomes 7 MB, Python reads it with the standard
library (`lzma`), and adding or swapping one document changes one file. See the decision log.
"""

import argparse
import hashlib
import json
import lzma
import re
import sys
from collections.abc import Sequence
from pathlib import Path
from typing import Any

import yaml

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]

XZ_PRESET = 9 | lzma.PRESET_EXTREME
MAX_FILE_BYTES = 1_000_000  # one compressed document
MAX_TOTAL_BYTES = 10_000_000  # all of them; the pre-commit large-file hook skips this directory

FORMS = ("10-K", "10-Q")
ACCESSION = re.compile(r"^\d{10}-\d{2}-\d{6}$")
ARCHIVES_URL = "https://www.sec.gov/Archives/edgar/data/{cik}/{accession}/{filename}"
REQUIRED_KEYS = ("accession_no", "ticker", "form", "filed", "period", "tags", "why")


class FixtureError(ValueError):
    """The selection or the raw documents cannot produce a valid fixture set."""


def document_id(entry: dict[str, Any]) -> str:
    """`rtx-10k-2019-02-07`: ticker, form and filing date, which are unique within the set."""
    return f"{entry['ticker'].lower()}-{entry['form'].replace('-', '').lower()}-{entry['filed']}"


def load_selection(path: Path) -> list[dict[str, Any]]:
    """Read and check selection.yaml; raise FixtureError naming the first problem."""
    entries = yaml.safe_load(path.read_text())
    if not isinstance(entries, list) or not entries:
        raise FixtureError(f"{path} must be a non-empty list")
    seen_accessions: set[str] = set()
    seen_ids: set[str] = set()
    for position, entry in enumerate(entries, start=1):
        if not isinstance(entry, dict):
            raise FixtureError(f"entry {position} is not a mapping")
        missing = [key for key in REQUIRED_KEYS if key not in entry]
        if missing:
            raise FixtureError(f"entry {position} lacks {missing}")
        where = f"entry {position} ({entry['ticker']} {entry['form']} {entry['filed']})"
        if not ACCESSION.fullmatch(str(entry["accession_no"])):
            raise FixtureError(f"{where}: bad accession number {entry['accession_no']!r}")
        if entry["form"] not in FORMS:
            raise FixtureError(f"{where}: form must be one of {FORMS}")
        if not isinstance(entry["tags"], list) or not entry["tags"]:
            raise FixtureError(f"{where}: tags must be a non-empty list")
        if not str(entry["why"]).strip():
            raise FixtureError(f"{where}: every document needs a written reason")
        if entry["accession_no"] in seen_accessions:
            raise FixtureError(f"{where}: accession number listed twice")
        if document_id(entry) in seen_ids:
            raise FixtureError(f"{where}: same ticker, form and date as another entry")
        seen_accessions.add(entry["accession_no"])
        seen_ids.add(document_id(entry))
    return list(entries)


def find_document(raw_dir: Path, accession_no: str) -> Path:
    """The one file under `raw_dir/<cik>/<accession_no>/`; anything else is an error."""
    found = sorted(path for path in raw_dir.glob(f"*/{accession_no}/*") if path.is_file())
    if not found:
        raise FixtureError(f"no document for {accession_no} under {raw_dir}")
    if len(found) > 1:
        raise FixtureError(
            f"{accession_no} has several files under {raw_dir}: {[p.name for p in found]}"
        )
    return found[0]


def sector_by_ticker(universe_path: Path) -> dict[str, str]:
    companies = yaml.safe_load(universe_path.read_text())["companies"]
    return {company["ticker"]: company["sector"] for company in companies}


def is_inline_xbrl(data: bytes) -> bool:
    lowered = data.lower()
    return b"ix:nonnumeric" in lowered or b"xmlns:ix=" in lowered


def compress(data: bytes) -> bytes:
    return lzma.compress(data, preset=XZ_PRESET)


def already_right(path: Path, sha256: str) -> bool:
    """Whether `path` exists and decompresses to bytes with this SHA-256."""
    if not path.is_file():
        return False
    try:
        return hashlib.sha256(lzma.decompress(path.read_bytes())).hexdigest() == sha256
    except lzma.LZMAError:
        return False


def build(
    raw_dir: Path, out_dir: Path, selection_path: Path, universe_path: Path
) -> list[dict[str, Any]]:
    """Write the compressed documents and manifest.json to `out_dir`; return the manifest."""
    selection = load_selection(selection_path)
    sectors = sector_by_ticker(universe_path)
    manifest: list[dict[str, Any]] = []
    total = 0
    for entry in selection:
        if entry["ticker"] not in sectors:
            raise FixtureError(f"{entry['ticker']} is not in the universe file")
        source = find_document(raw_dir, entry["accession_no"])
        data = source.read_bytes()
        sha256 = hashlib.sha256(data).hexdigest()
        cik10 = source.parent.parent.name
        doc_id = document_id(entry)
        target = out_dir / f"{doc_id}.htm.xz"
        if not already_right(target, sha256):
            target.write_bytes(compress(data))
        xz_size = target.stat().st_size
        if xz_size > MAX_FILE_BYTES:
            raise FixtureError(f"{doc_id} compresses to {xz_size} bytes, over {MAX_FILE_BYTES}")
        total += xz_size
        filer_prefix = entry["accession_no"][:10]
        manifest.append(
            {
                "id": doc_id,
                "accession_no": entry["accession_no"],
                "ticker": entry["ticker"],
                "cik": cik10,
                "sector": sectors[entry["ticker"]],
                "form": entry["form"],
                "filed": entry["filed"],
                "period": entry["period"],
                "original_name": source.name,
                "source_url": ARCHIVES_URL.format(
                    cik=int(cik10),
                    accession=entry["accession_no"].replace("-", ""),
                    filename=source.name,
                ),
                "raw_size": len(data),
                "sha256": sha256,
                "file": target.name,
                "xz_size": xz_size,
                "filer_prefix": filer_prefix,
                "self_filed": filer_prefix == cik10,
                "inline_xbrl": is_inline_xbrl(data),
                "tags": list(entry["tags"]),
                "why": " ".join(str(entry["why"]).split()),
            }
        )
    if total > MAX_TOTAL_BYTES:
        raise FixtureError(f"the set compresses to {total} bytes, over {MAX_TOTAL_BYTES}")
    wanted = {item["file"] for item in manifest}
    for stale in sorted(out_dir.glob("*.htm.xz")):
        if stale.name not in wanted:
            stale.unlink()
    (out_dir / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n")
    return manifest


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Build the compressed filing fixtures.")
    parser.add_argument("--raw-dir", type=Path, default=ROOT / "data" / "raw")
    parser.add_argument("--out-dir", type=Path, default=HERE)
    parser.add_argument("--selection", type=Path, default=HERE / "selection.yaml")
    parser.add_argument("--universe", type=Path, default=ROOT / "config" / "universe.yaml")
    args = parser.parse_args(argv)
    try:
        manifest = build(args.raw_dir, args.out_dir, args.selection, args.universe)
    except FixtureError as exc:
        sys.stderr.write(f"error: {exc}\n")
        return 1
    raw = sum(item["raw_size"] for item in manifest)
    packed = sum(item["xz_size"] for item in manifest)
    sys.stdout.write(
        f"{len(manifest)} documents: {raw / 1e6:.1f} MB raw -> {packed / 1e6:.2f} MB compressed\n"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
