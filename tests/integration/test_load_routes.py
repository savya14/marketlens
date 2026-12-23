"""load/locustfile.py (spec launch.md 10) against the real API: a changed answer or address would
otherwise show only on the day somebody measures."""

import asyncio
from typing import Any

import httpx

from tests.helpers import load_locustfile


async def test_every_address_of_the_api_round_is_answered(read_api: httpx.AsyncClient) -> None:
    load, loop = load_locustfile(), asyncio.get_running_loop()

    def ask(path: str) -> Any:
        """Locust's code waits for its answers, so it runs in a thread and asks in this loop."""
        answer = asyncio.run_coroutine_threadsafe(read_api.get(path), loop).result(timeout=30)
        assert answer.status_code == 200, f"{path}: {answer.text}"
        return answer.json()

    known = await asyncio.to_thread(load.look_up, ask)

    assert len(known.tickers) > 1 and len(known.metrics) > 1 and len(known.sections) > 1
    for make_address in load.API.values():
        for _ in range(3):  # the addresses are chosen at random
            await asyncio.to_thread(ask, make_address(known))
