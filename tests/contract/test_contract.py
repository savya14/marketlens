"""Schemathesis over every public GET route (spec read-api.md 6), on real Postgres and Redis.

Required of every answer: not a 5xx, a documented status, the documented media type (so an error
is problem JSON) and a body that matches its schema. Hypothesis runs without randomness, so a
failure in CI is the same failure here.
"""

from typing import Any

import pytest
import schemathesis
from hypothesis import HealthCheck, settings
from schemathesis import Case
from schemathesis.checks import (
    content_type_conformance,
    negative_data_rejection,
    not_a_server_error,
    response_headers_conformance,
    response_schema_conformance,
    status_code_conformance,
    unsupported_method,
)
from schemathesis.schemas import BaseSchema

from tests.api_seed import NVDA_10K
from tests.contract.test_openapi_snapshot import PUBLIC

CHECKS = [
    not_a_server_error,
    status_code_conformance,
    content_type_conformance,
    response_headers_conformance,
    response_schema_conformance,
]
REAL = {"ticker": "NVDA", "accession": NVDA_10K, "item": "7"}
# One request per route whose answer is known to be a 200 with data in it.
KNOWN_GOOD: dict[str, dict[str, Any]] = {
    "/v1/companies": {"query": "nv"},
    "/v1/companies/{ticker}": {},
    "/v1/companies/{ticker}/filings": {"form": "10-K", "from": "2020-01-01", "limit": 2},
    "/v1/companies/{ticker}/financials": {"period": "quarterly", "years": 2},
    "/v1/filings": {"limit": 3},
    "/v1/filings/{accession}": {},
    "/v1/filings/{accession}/sections/{item}": {"offset": 10, "length": 500},
    "/v1/financials/compare": {"tickers": "NVDA,AAPL,JPM", "metric": "shares_outstanding"},
    "/v1/status": {},
}

schema = schemathesis.pytest.from_fixture("api_schema")
public_reads = schema.include(path_regex=r"^/v1/(?!admin)", method="GET")


def path_parameters(path: str) -> dict[str, str]:
    return {name: value for name, value in REAL.items() if f"{{{name}}}" in path}


@public_reads.parametrize()
@settings(
    max_examples=40,
    derandomize=True,
    deadline=None,
    database=None,
    suppress_health_check=list(HealthCheck),
)
def test_any_request_gets_a_documented_answer(case: Case) -> None:
    case.call_and_validate(
        checks=[*CHECKS, negative_data_rejection, unsupported_method],
    )
    if case.path_parameters:  # the same parameters again, on a company or filing that exists
        case.path_parameters = path_parameters(case.path)
        case.call_and_validate(checks=CHECKS)


def test_there_is_a_known_good_request_for_every_public_route() -> None:
    assert set(KNOWN_GOOD) == PUBLIC


@pytest.mark.parametrize("path", sorted(KNOWN_GOOD))
def test_a_200_with_real_data_matches_its_schema(api_schema: BaseSchema, path: str) -> None:
    operation = api_schema[path]["GET"]
    case = operation.Case(path_parameters=path_parameters(path), query=KNOWN_GOOD[path])

    response = case.call_and_validate(checks=CHECKS)

    assert response.status_code == 200
    assert all(value not in ([], "") for value in response.json().values())
    cached = response.headers["cache-control"][0].startswith("public, max-age=")
    assert cached is (path != "/v1/status")  # the state of an update must be of this moment
