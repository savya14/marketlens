"""Does the SEC answer this computer? (spec launch.md 7.1)

    uv run python scripts/sec_check.py

Asks, through the real client, for the three kinds of things a refresh of the data needs: a list of
filings and the figures of a company from data.sec.gov, and one report from www.sec.gov. One request
a second. The SEC may refuse computers whose address many people share, as those of GitHub are, and
the two hosts may decide differently, so both are asked even if the first refuses.

Prints one line for each and exits with 1 if any of them failed. A refusal comes with the title of
the SEC's page: "Undeclared Automated Tool" means that our contact address is wrong, anything about
the request rate means the address of this computer.
"""

import asyncio
import sys
import tempfile
import time
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from redis.asyncio import Redis

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from marketlens.core.config import Settings, get_settings  # noqa: E402
from marketlens.ingestion.edgar_client import (  # noqa: E402
    BLOCK_KEY,
    EdgarBlocked,
    EdgarClient,
    EdgarError,
)

# NVIDIA and its annual report for fiscal 2025. A filed document never changes.
CIK = 1045810
ACCESSION = "0001045810-25-000023"
DOCUMENT = "nvda-20250126.htm"
REQUESTS_PER_SECOND = 1


@dataclass(frozen=True)
class Answer:
    question: str
    problem: str | None  # None: the right answer came
    seconds: float

    def __str__(self) -> str:
        return f"{self.question:<32} {self.problem or 'ok'} ({self.seconds:.1f} s)"


async def filing_list(client: EdgarClient) -> bool:
    data = await client.get_submissions(CIK)
    return bool(data.get("filings", {}).get("recent", {}).get("accessionNumber"))


async def figures(client: EdgarClient) -> bool:
    data: dict[str, Any] = await client.get_company_facts(CIK)
    return "us-gaap" in data.get("facts", {})


async def report(client: EdgarClient) -> bool:
    path = await client.get_filing_document(CIK, ACCESSION, DOCUMENT)
    return b"NVIDIA" in await asyncio.to_thread(path.read_bytes)


# What is asked, of which host.
QUESTIONS: list[tuple[str, str, Callable[[EdgarClient], Awaitable[bool]]]] = [
    ("filing list", "data.sec.gov", filing_list),
    ("figures", "data.sec.gov", figures),
    ("report", "www.sec.gov", report),
]


async def ask(client: EdgarClient) -> list[Answer]:
    """Every question once, but no second one to a host that refused: that makes a block worse.

    The body is looked at too, because a page that asks for patience can also be a 200.
    """
    answers: list[Answer] = []
    refused: set[str] = set()
    for what, host, send in QUESTIONS:
        question = f"{what}, {host}"
        if host in refused:
            answers.append(Answer(question, "not asked, because the host refused", 0.0))
            continue
        started = time.monotonic()
        try:
            problem = None if await send(client) else "answered, but not with what was asked for"
        except EdgarBlocked as refusal:
            problem = f"REFUSED: {refusal}"
            refused.add(host)
            await client.clear_block()  # or the client would not ask the other host
        except EdgarError as error:
            problem = f"FAILED: {error}"
        answers.append(Answer(question, problem, time.monotonic() - started))
    return answers


async def check(settings: Settings) -> list[Answer]:
    """Ask with an empty cache, so that every answer comes from the SEC."""
    redis = Redis.from_url(str(settings.redis_url))
    try:
        if await redis.exists(BLOCK_KEY):
            # Set by a worker that shares this Redis. Asking again so soon makes a block worse.
            return [Answer("nothing asked", "the SEC refused this computer in the last hour", 0.0)]
        with tempfile.TemporaryDirectory() as cache:
            async with EdgarClient(
                user_agent=settings.sec_user_agent,
                redis=redis,
                cache_dir=Path(cache),
                max_rps=REQUESTS_PER_SECOND,
            ) as client:
                return await ask(client)
    finally:
        await redis.aclose()


def main() -> int:
    answers = asyncio.run(check(get_settings()))
    good = sum(answer.problem is None for answer in answers)
    for line in (*answers, f"{good} of {len(QUESTIONS)} answered"):
        sys.stdout.write(f"sec_check: {line}\n")
    return 0 if good == len(QUESTIONS) else 1


if __name__ == "__main__":
    sys.exit(main())
