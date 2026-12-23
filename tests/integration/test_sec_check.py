"""scripts/sec_check.py: does the SEC answer this computer (spec launch.md 7.1)? Real Redis, and a
stand-in for the SEC: no test sends it a request."""

import json
from collections.abc import Callable
from functools import partial

import httpx
import pytest
from redis.asyncio import Redis

from marketlens.core.config import Settings
from marketlens.ingestion.edgar_client import BLOCK_KEY
from tests.helpers import load_script

script = load_script("sec_check")

ADDRESS = "somebody.private@example.test"
RATE_PAGE = "<html><title>SEC.gov | Request Rate Threshold Exceeded</title>from 192.0.2.7</html>"
Handler = Callable[[httpx.Request], httpx.Response]


def good(request: httpx.Request) -> httpx.Response:
    path = request.url.path
    if path.startswith("/submissions/"):
        body = json.dumps({"filings": {"recent": {"accessionNumber": ["1"]}}})
    elif "/companyfacts/" in path:
        body = json.dumps({"facts": {"us-gaap": {}}})
    else:
        body = "<html>NVIDIA CORP</html>"
    return httpx.Response(200, text=body)


def refuses(*hosts: str) -> Handler:
    def answer(request: httpx.Request) -> httpx.Response:
        if request.url.host in hosts:
            return httpx.Response(403, text=RATE_PAGE)
        return good(request)

    return answer


class Run:
    """One run of the script, as a command, with `handler` in place of the SEC."""

    def __init__(
        self,
        monkeypatch: pytest.MonkeyPatch,
        capsys: pytest.CaptureFixture[str],
        redis_url: str,
        handler: Handler,
    ) -> None:
        self.requests: list[httpx.Request] = []

        def record(request: httpx.Request) -> httpx.Response:
            self.requests.append(request)
            return handler(request)

        async def no_wait(_: float) -> None:
            return None

        settings = Settings(
            _env_file=None,
            database_url="postgresql+asyncpg://unused@localhost/unused",
            redis_url=redis_url,
            sec_user_agent=f"MarketLens {ADDRESS}",
        )
        client = partial(script.EdgarClient, transport=httpx.MockTransport(record), sleep=no_wait)
        monkeypatch.setattr(script, "EdgarClient", client)
        monkeypatch.setattr(script, "get_settings", lambda: settings)
        monkeypatch.setattr(script, "REQUESTS_PER_SECOND", 1000)
        self.exit_code = script.main()
        self.output = capsys.readouterr().out
        self.hosts = [request.url.host for request in self.requests]
        self.lines = [line for line in self.output.splitlines() if line.startswith("sec_check: ")]


@pytest.fixture
def run(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    redis_url: str,
    redis_client: Redis,  # empties Redis
) -> Callable[[Handler], Run]:
    return partial(Run, monkeypatch, capsys, redis_url)


def test_three_right_answers_are_a_success(run: Callable[[Handler], Run]) -> None:
    result = run(good)

    assert result.exit_code == 0
    assert result.hosts == ["data.sec.gov", "data.sec.gov", "www.sec.gov"]
    assert {r.headers["user-agent"] for r in result.requests} == {f"MarketLens {ADDRESS}"}
    assert [" ok (" in line for line in result.lines] == [True, True, True, False]
    assert result.lines[-1] == "sec_check: 3 of 3 answered"


def test_a_host_that_refuses_is_asked_once_and_the_other_one_still(
    run: Callable[[Handler], Run],
) -> None:
    result = run(refuses("data.sec.gov"))

    assert result.exit_code == 1
    assert result.hosts == ["data.sec.gov", "www.sec.gov"]
    assert "REFUSED: SEC returned 403" in result.lines[0]
    assert "(SEC.gov | Request Rate Threshold Exceeded)" in result.lines[0]
    assert "not asked, because the host refused" in result.lines[1]
    assert " ok (" in result.lines[2]
    assert result.lines[-1] == "sec_check: 1 of 3 answered"


def test_nothing_private_is_printed(run: Callable[[Handler], Run]) -> None:
    result = run(refuses("data.sec.gov", "www.sec.gov"))

    assert result.exit_code == 1
    assert ADDRESS not in result.output
    assert "192.0.2.7" not in result.output  # the address of the machine, on the SEC's page


def test_no_answer_is_a_failure(run: Callable[[Handler], Run]) -> None:
    def silent(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectTimeout("no answer", request=request)

    result = run(silent)

    assert result.exit_code == 1
    assert ["FAILED: gave up on" in line for line in result.lines] == [True, True, True, False]


@pytest.mark.parametrize("body", ["<html>Please wait</html>", "{}"])
def test_a_200_with_something_else_is_a_failure(run: Callable[[Handler], Run], body: str) -> None:
    result = run(lambda _: httpx.Response(200, text=body))

    assert result.exit_code == 1
    assert result.lines[-1] == "sec_check: 0 of 3 answered"


async def test_nothing_is_asked_while_the_sec_work_is_stopped(
    monkeypatch: pytest.MonkeyPatch, redis_url: str, redis_client: Redis
) -> None:
    await redis_client.set(BLOCK_KEY, "1", ex=60)
    monkeypatch.setattr(script, "EdgarClient", None)  # not even built
    settings = Settings(
        _env_file=None,
        database_url="postgresql+asyncpg://unused@localhost/unused",
        redis_url=redis_url,
        sec_user_agent=f"MarketLens {ADDRESS}",
    )

    (answer,) = await script.check(settings)

    assert answer.problem == "the SEC refused this computer in the last hour"
    assert await redis_client.exists(BLOCK_KEY) == 1
