"""load/locustfile.py (spec launch.md 10) without Locust: what it asks for, when a round fails."""

from collections.abc import Callable
from types import SimpleNamespace
from typing import Any

import pytest

from tests.contract.test_openapi_snapshot import PUBLIC
from tests.helpers import load_locustfile

ANSWERS: dict[str, Any] = {
    "/v1/companies?limit=200": {"companies": [{"ticker": "AAPL"}, {"ticker": "NVDA"}]},
    "/v1/companies/AAPL/financials": {"metrics": [{"metric": "revenue"}]},
    "/v1/filings?limit=50": {"filings": [{"accession_no": "read"}, {"accession_no": "not-read"}]},
    "/v1/filings/read": {"sections": [{"item_code": "1A"}, {"item_code": "7"}]},
    "/v1/filings/not-read": {"sections": []},
}


@pytest.fixture
def load() -> Any:
    return load_locustfile()


def test_the_api_round_asks_every_public_route(load: Any) -> None:
    assert set(load.API) == PUBLIC


def test_it_asks_only_for_filings_that_have_text(load: Any) -> None:
    assert load.look_up(ANSWERS.__getitem__) == load.Known(
        tickers=["AAPL", "NVDA"],
        metrics=["revenue"],
        filings=["read"],
        sections=[("read", "1A"), ("read", "7")],
    )


@pytest.mark.parametrize(
    ("path", "answer"),
    [
        ("/v1/companies?limit=200", {"companies": []}),
        ("/v1/companies/AAPL/financials", {"metrics": []}),
        ("/v1/filings?limit=50", {"filings": []}),
        ("/v1/filings/read", {"sections": []}),
    ],
)
def test_an_app_without_data_is_not_measured(load: Any, path: str, answer: Any) -> None:
    with pytest.raises(ValueError, match="the app has no"):
        load.look_up((ANSWERS | {path: answer}).__getitem__)


def test_a_comparison_never_has_more_companies_than_the_api_allows_or_one_twice(load: Any) -> None:
    for count in (1, 5, 50):
        known = load.Known([f"T{n}" for n in range(count)], ["revenue"], [], [])
        query = load.comparison(known).partition("?tickers=")[2]
        tickers = query.partition("&")[0].split(",")
        assert len(set(tickers)) == len(tickers) == min(count, 5)


def test_a_site_that_does_not_answer_stops_the_run(load: Any) -> None:
    nobody = SimpleNamespace(host="http://127.0.0.1:9/")

    with pytest.raises(SystemExit, match=r"cannot start: http://127\.0\.0\.1:9 does not answer"):
        load.prepare(nobody)


@pytest.mark.parametrize(
    ("numbers", "reason"),
    [
        ((50, 3000, 0, 200, False), None),
        ((50, 0, 0, 0, False), "no request was counted"),
        ((50, 3000, 1, 20, False), "1 answers failed"),
        ((50, 3000, 0, 210, False), "p95 is 210 ms"),
        ((50, 3000, 0, 20, True), "a whole processor core"),
        ((200, 12000, 0, 210, False), None),  # the target is for 50 requests a second
        ((200, 12000, 1, 20, False), "1 answers failed"),
    ],
)
def test_what_makes_a_round_fail(
    load: Any, numbers: tuple[int, int, int, float, bool], reason: str | None
) -> None:
    found = load.problems(*numbers)

    assert len(found) == (reason is not None)
    assert reason is None or reason in found[0]


@pytest.fixture
def finished() -> Callable[..., Any]:
    """A run of Locust at its end."""

    def make(p95: float = 20, failures: int = 0) -> Any:
        total = SimpleNamespace(
            num_requests=3000,
            num_failures=failures,
            total_rps=50.0,
            max_response_time=300.0,
            get_response_time_percentile=lambda share: p95,
        )
        return SimpleNamespace(
            stats=SimpleNamespace(total=total),
            runner=SimpleNamespace(cpu_warning_emitted=False),
            parsed_options=SimpleNamespace(num_users=50),
            process_exit_code=None,
        )

    return make


def test_a_good_round_leaves_the_exit_code_to_locust(
    load: Any, finished: Callable[..., Any]
) -> None:
    environment = finished()
    load.judge(environment)
    assert environment.process_exit_code is None


@pytest.mark.parametrize("numbers", [{"p95": 210}, {"failures": 1}])
def test_a_bad_round_ends_with_an_error(
    load: Any, finished: Callable[..., Any], numbers: dict[str, int]
) -> None:
    environment = finished(**numbers)
    load.judge(environment)
    assert environment.process_exit_code == 1


def test_an_answer_that_failed_during_the_warm_up_still_fails_the_round(
    load: Any, finished: Callable[..., Any]
) -> None:
    load.this_round.failed_before = 1
    environment = finished()
    load.judge(environment)
    assert environment.process_exit_code == 1
