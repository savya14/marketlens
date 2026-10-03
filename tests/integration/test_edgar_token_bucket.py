"""RedisTokenBucket against a real Redis (docs/specs/edgar-client.md, section 6).

Timing assertions are lower bounds with some slack. A bucket that is too slow is not a
correctness bug, one that is too fast is, so these tests never assert a tight upper bound.
"""

import asyncio
import time
from collections.abc import Callable

import pytest
from redis.asyncio import Redis

from marketlens.ingestion.edgar_client import RedisTokenBucket

KEY = "test:bucket"


async def test_first_acquire_is_granted_immediately(redis_client: Redis) -> None:
    bucket = RedisTokenBucket(redis_client, KEY, rate_per_second=10)

    assert await bucket.try_acquire() == 0.0


async def test_second_acquire_must_wait_less_than_one_interval(redis_client: Redis) -> None:
    bucket = RedisTokenBucket(redis_client, KEY, rate_per_second=10)
    await bucket.try_acquire()

    wait = await bucket.try_acquire()

    assert 0 < wait <= 0.1 + 0.001


async def test_waiting_the_returned_time_gets_a_token(redis_client: Redis) -> None:
    bucket = RedisTokenBucket(redis_client, KEY, rate_per_second=10)
    await bucket.try_acquire()
    wait = await bucket.try_acquire()

    await asyncio.sleep(wait + 0.02)

    assert await bucket.try_acquire() == 0.0


async def test_idle_time_does_not_build_up_a_burst(redis_client: Redis) -> None:
    # Capacity is one token: after a long pause only one request goes straight through.
    bucket = RedisTokenBucket(redis_client, KEY, rate_per_second=10)
    await bucket.try_acquire()
    await asyncio.sleep(0.35)

    assert await bucket.try_acquire() == 0.0
    assert await bucket.try_acquire() > 0


async def test_sequential_acquires_are_spaced_by_the_rate(redis_client: Redis) -> None:
    bucket = RedisTokenBucket(redis_client, KEY, rate_per_second=20)

    start = time.monotonic()
    for _ in range(10):
        await bucket.acquire()
    elapsed = time.monotonic() - start

    assert elapsed >= 0.40  # nine gaps of 50 ms is 0.45 s


async def test_grants_never_burst_within_a_window(redis_client: Redis) -> None:
    bucket = RedisTokenBucket(redis_client, KEY, rate_per_second=20)
    grants: list[float] = []

    async def take() -> None:
        await bucket.acquire()
        grants.append(time.monotonic())

    await asyncio.gather(*(take() for _ in range(30)))

    grants.sort()
    # At 20/s, any 20 further grants must take close to a full second.
    for i in range(len(grants) - 20):
        assert grants[i + 20] - grants[i] >= 0.9


async def test_buckets_on_separate_connections_share_one_limit(
    make_redis: Callable[[], Redis],
) -> None:
    # Two "workers", each with its own connection and bucket object, sharing a key.
    await make_redis().flushdb()
    first = RedisTokenBucket(make_redis(), KEY, rate_per_second=20)
    second = RedisTokenBucket(make_redis(), KEY, rate_per_second=20)

    start = time.monotonic()
    await asyncio.gather(
        *(first.acquire() for _ in range(5)),
        *(second.acquire() for _ in range(5)),
    )
    elapsed = time.monotonic() - start

    assert elapsed >= 0.40  # ten grants, nine gaps of 50 ms


async def test_different_keys_are_independent(redis_client: Redis) -> None:
    one = RedisTokenBucket(redis_client, "test:bucket:one", rate_per_second=1)
    other = RedisTokenBucket(redis_client, "test:bucket:other", rate_per_second=1)
    await one.try_acquire()

    assert await other.try_acquire() == 0.0


async def test_state_is_one_key_that_expires(redis_client: Redis) -> None:
    bucket = RedisTokenBucket(redis_client, KEY, rate_per_second=10)

    await bucket.acquire()

    assert [k.decode() for k in await redis_client.keys("*")] == [KEY]
    assert await redis_client.pttl(KEY) > 0


@pytest.mark.parametrize("rate", [0, -1, -0.5])
async def test_rate_must_be_positive(redis_client: Redis, rate: float) -> None:
    with pytest.raises(ValueError):
        RedisTokenBucket(redis_client, KEY, rate_per_second=rate)
