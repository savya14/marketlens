"""The load test of the site and of its API (spec launch.md 10).

    make load-test                               the site on http://localhost:8080
    make load-test SITE=http://localhost:9000    another one

Two kinds of visitors, each a round of its own. `Pages` opens the pages of the site, `Api` asks the
public /v1 routes. A round fails if one answer fails, or if Locust itself was too busy for its times
to be believed. With up to 50 visitors it also fails if more than 5 of 100 answers take longer than
200 ms: that is the target of TRD 10. With more visitors the times are reported and not judged.

- Every visitor waits a random time before each request, one second on average, so 50 visitors are
  50 independent requests a second. With Locust's `constant_throughput` they click in the same
  instant instead, and the times then show the queue that the test itself has made.
- The companies, filings and sections are asked from the running app before the round starts.
- The first ten seconds are not counted, but an answer that fails in them still fails the round.
- A page is its HTML. What a browser loads after it is not counted here: the scripts, and the
  requests to /v1 that belong to the `Api` round.

The rate limits of the app must be raised for the test, see `load-test` in the Makefile.
"""

import json
import logging
import random
import sys
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any
from urllib.request import urlopen

import gevent
from locust import FastHttpUser, events, task

TARGET_P95_MS = 200
TARGET_VISITORS = 50  # one request a second each
WARM_UP_SECONDS = 10
SETUP_TIMEOUT_SECONDS = 10
MOST_COMPARED = 5  # the API's own limit
WINDOW = 20_000  # characters of a section, what the filing page asks for

log = logging.getLogger("load")


@dataclass(frozen=True)
class Known:
    """What the running app has, so that every request asks for something that exists."""

    tickers: list[str]
    metrics: list[str]
    filings: list[str]
    sections: list[tuple[str, str]]  # accession number and Item


def comparison(known: Known) -> str:
    companies = random.sample(known.tickers, min(MOST_COMPARED, len(known.tickers)))
    metric = random.choice(known.metrics)
    return f"/v1/financials/compare?tickers={','.join(companies)}&metric={metric}"


def section(known: Known) -> str:
    accession, item = random.choice(known.sections)
    return f"/v1/filings/{accession}/sections/{item}?offset=0&length={WINDOW}"


# The name of a line in the report, and how to make one address of it.
Routes = dict[str, Callable[[Known], str]]

PAGES: Routes = {
    "/": lambda known: "/",
    "/companies/[ticker]": lambda known: f"/companies/{random.choice(known.tickers)}",
    "/companies/[ticker]/financials": lambda known: (
        f"/companies/{random.choice(known.tickers)}/financials"
    ),
    "/compare": lambda known: "/compare",
    "/filings/[accession]": lambda known: f"/filings/{random.choice(known.filings)}",
}

# Every public route; a test compares the names with the API's schema.
API: Routes = {
    "/v1/companies": lambda known: "/v1/companies?limit=200",
    "/v1/companies/{ticker}": lambda known: f"/v1/companies/{random.choice(known.tickers)}",
    "/v1/companies/{ticker}/filings": lambda known: (
        f"/v1/companies/{random.choice(known.tickers)}/filings"
    ),
    "/v1/companies/{ticker}/financials": lambda known: (
        f"/v1/companies/{random.choice(known.tickers)}/financials"
        f"?{random.choice(('period=annual&years=5', 'period=quarterly&years=2'))}"
    ),
    "/v1/filings": lambda known: "/v1/filings",
    "/v1/filings/{accession}": lambda known: f"/v1/filings/{random.choice(known.filings)}",
    "/v1/filings/{accession}/sections/{item}": section,
    "/v1/financials/compare": comparison,
    "/v1/status": lambda known: "/v1/status",
}


def look_up(ask: Callable[[str], Any]) -> Known:
    """Ask the app what it has: its companies, their metrics, and its newest filings with text."""
    tickers = [company["ticker"] for company in ask("/v1/companies?limit=200")["companies"]]
    if not tickers:
        raise ValueError("the app has no companies")
    metrics = [m["metric"] for m in ask(f"/v1/companies/{tickers[0]}/financials")["metrics"]]
    filings, sections = [], []
    for filing in ask("/v1/filings?limit=50")["filings"]:
        accession = filing["accession_no"]
        items = [s["item_code"] for s in ask(f"/v1/filings/{accession}")["sections"]]
        if items:
            filings.append(accession)
            sections += [(accession, item) for item in items]
    if not metrics or not sections:
        raise ValueError("the app has no financials or no filing with text")
    return Known(tickers, metrics, filings, sections)


def problems(
    visitors: int, requests: int, failures: int, p95_ms: float, locust_too_busy: bool
) -> list[str]:
    """Why a round does not count, or fails; empty when it is fine."""
    found = []
    if requests == 0:
        found.append("no request was counted")
    if failures:
        found.append(f"{failures} answers failed; if they are 429s, the rate limits are not raised")
    if visitors <= TARGET_VISITORS and p95_ms > TARGET_P95_MS:
        found.append(f"p95 is {p95_ms:.0f} ms, the target is {TARGET_P95_MS} ms")
    if locust_too_busy:
        found.append("Locust used a whole processor core, so its times say nothing about the app")
    return found


class Visitor(FastHttpUser):
    abstract = True
    routes: Routes
    known: Known

    def wait_time(self) -> float:
        return random.expovariate(1)

    def on_start(self) -> None:
        gevent.sleep(self.wait_time())

    @task
    def ask(self) -> None:
        name = random.choice(list(self.routes))
        self.client.get(self.routes[name](self.known), name=name)


class Pages(Visitor):
    routes = PAGES


class Api(Visitor):
    routes = API


@dataclass
class Round:
    """What the verdict needs and Locust's own statistics do not hold."""

    failed_before: int = 0  # answers that failed in the seconds that are not counted
    busiest: float = 0.0  # Locust's own processor use, in percent of one core


this_round = Round()


@events.test_start.add_listener
def prepare(environment: Any, **_: Any) -> None:
    site = environment.host.rstrip("/")

    def ask(path: str) -> Any:
        with urlopen(site + path, timeout=SETUP_TIMEOUT_SECONDS) as answer:
            return json.load(answer)

    try:
        Visitor.known = look_up(ask)
    except (OSError, ValueError, KeyError) as error:
        # Locust logs an exception of a listener and goes on without what it should have made.
        sys.exit(f"cannot start: {site} does not answer as MarketLens does ({error})")

    def begin_to_count() -> None:
        this_round.failed_before = environment.stats.total.num_failures
        environment.stats.reset_all()

    gevent.spawn_later(WARM_UP_SECONDS, begin_to_count)


@events.usage_monitor.add_listener
def watch(cpu_usage: float, **_: Any) -> None:
    this_round.busiest = max(this_round.busiest, cpu_usage)


@events.quitting.add_listener
def judge(environment: Any, **_: Any) -> None:
    total = environment.stats.total
    p50, p95, p99 = (total.get_response_time_percentile(share) or 0 for share in (0.5, 0.95, 0.99))
    failures = total.num_failures + this_round.failed_before
    log.info(
        f"{total.num_requests} requests, {total.total_rps:.1f} a second, "
        f"p50 {p50:.0f} p95 {p95:.0f} p99 {p99:.0f} max {total.max_response_time:.0f} ms, "
        f"{failures} failed; Locust used up to {this_round.busiest:.0f}% of a core"
    )
    found = problems(
        environment.parsed_options.num_users,
        total.num_requests,
        failures,
        p95,
        environment.runner.cpu_warning_emitted,
    )
    for problem in found:
        log.error(f"FAILED: {problem}")
    if found:
        environment.process_exit_code = 1
