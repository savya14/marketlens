"""The schema the web app is built against: it changes only on purpose, and it is complete."""

import json
from typing import Any

import pytest

from tests.contract.snapshot import SNAPSHOT, render

PUBLIC = {
    "/v1/companies",
    "/v1/companies/{ticker}",
    "/v1/companies/{ticker}/filings",
    "/v1/companies/{ticker}/financials",
    "/v1/filings",
    "/v1/filings/{accession}",
    "/v1/filings/{accession}/sections/{item}",
    "/v1/financials/compare",
    "/v1/status",
}
SCHEMA: dict[str, Any] = json.loads(render())
OPERATIONS = [
    pytest.param(path, operation, id=f"{method} {path}")
    for path, operations in SCHEMA["paths"].items()
    for method, operation in operations.items()
]


def test_the_snapshot_is_the_live_schema() -> None:
    assert SNAPSHOT.read_text(encoding="utf-8") == render(), (
        "the API's schema changed; if that is intended, run `make openapi` and commit the file"
    )


def test_the_public_routes_are_the_ones_the_spec_lists() -> None:
    assert {p for p in SCHEMA["paths"] if not p.startswith("/v1/admin")} == PUBLIC | {
        "/health",
        "/ready",
    }


@pytest.mark.parametrize(("path", "operation"), OPERATIONS)
def test_every_route_is_documented(path: str, operation: dict[str, Any]) -> None:
    known = {tag["name"] for tag in SCHEMA["tags"]}

    assert operation["summary"] and operation["description"]
    assert len(operation["tags"]) == 1 and set(operation["tags"]) <= known
    success = next(r for code, r in operation["responses"].items() if code.startswith("2"))
    assert success["content"]["application/json"]["schema"]
    if path in PUBLIC:
        assert {"200", "429"} <= set(operation["responses"])
        assert "422" in operation["responses"] or not operation.get("parameters")
        assert "404" in operation["responses"] or "{" not in path
        for parameter in operation.get("parameters", []):
            in_path = parameter["in"] == "path"
            assert not in_path or parameter["schema"]["examples"], parameter["name"]
