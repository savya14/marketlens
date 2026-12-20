"""The committed copy of the API's OpenAPI schema (spec read-api.md 6).

`make openapi` runs this module to rewrite tests/contract/openapi.json. The web app generates its
TypeScript types from that file (W7b), so a change to the contract shows up in a diff.
"""

import json
import sys
from pathlib import Path

from marketlens.api.main import create_app

SNAPSHOT = Path(__file__).with_name("openapi.json")


def render() -> str:
    """The live schema as the snapshot stores it; building it needs no settings or services."""
    return json.dumps(create_app().openapi(), indent=2, ensure_ascii=False) + "\n"


if __name__ == "__main__":
    SNAPSHOT.write_text(render(), encoding="utf-8")
    sys.stdout.write(f"wrote {SNAPSHOT}\n")
