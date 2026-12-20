"""The admin endpoints (spec xbrl-facts.md 8): auth that fails closed, ingest, idempotency, jobs.

Real Postgres and Redis; the app is called through httpx's ASGI transport with Settings replaced
by dependency override, and the task publisher replaced so nothing reaches a broker.
"""

from collections.abc import AsyncIterator, Callable
from typing import Any

import httpx
import pytest
import pytest_asyncio
from redis.asyncio import Redis
from structlog.testing import capture_logs

from marketlens.api.deps import close_clients, get_publisher
from marketlens.api.main import create_app
from marketlens.core.config import Settings, get_settings
from marketlens.db.job_runs import create_job, finish_job
from marketlens.db.models import Company
from marketlens.db.session import create_engine, create_session_factory

TOKEN = "t" * 40
AUTH = {"Authorization": f"Bearer {TOKEN}"}
UNIVERSE = ("AAPL", "MSFT", "NVDA")


class Published:
    def __init__(self) -> None:
        self.calls: list[tuple[str, list[Any], str]] = []

    def __call__(self, settings: Settings, name: str, args: list[Any], task_id: str) -> None:
        self.calls.append((name, args, task_id))


@pytest_asyncio.fixture(autouse=True)
async def clean_redis(redis_client: Redis) -> AsyncIterator[None]:
    yield
    await close_clients()


@pytest.fixture
def published() -> Published:
    return Published()


@pytest.fixture
def make_client(
    migrated_database_url: str, redis_url: str, published: Published
) -> Callable[..., httpx.AsyncClient]:
    def make(**overrides: Any) -> httpx.AsyncClient:
        values: dict[str, Any] = {
            "database_url": migrated_database_url,
            "redis_url": redis_url,
            "admin_token": TOKEN,
        }
        values.update(overrides)
        settings = Settings(_env_file=None, **values)
        app = create_app()
        app.dependency_overrides[get_settings] = lambda: settings
        app.dependency_overrides[get_publisher] = lambda: published
        return httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test")

    return make


@pytest_asyncio.fixture
async def client(make_client: Callable[..., httpx.AsyncClient]) -> AsyncIterator[httpx.AsyncClient]:
    async with make_client() as http_client:
        yield http_client


@pytest_asyncio.fixture
async def universe(migrated_database_url: str) -> None:
    engine = create_engine(migrated_database_url)
    try:
        async with create_session_factory(engine)() as session:
            for i, ticker in enumerate(UNIVERSE, start=1):
                session.add(Company(cik=f"{i:010d}", ticker=ticker, in_universe=True))
            session.add(Company(cik="0000000099", ticker="OUT", in_universe=False))
            await session.commit()
    finally:
        await engine.dispose()


# --------------------------------------------------------------------------------------
# Who may call
# --------------------------------------------------------------------------------------

ROUTES = [("POST", "/v1/admin/ingest"), ("GET", "/v1/admin/jobs"), ("GET", "/v1/admin/jobs/1")]


@pytest.mark.parametrize(("method", "path"), ROUTES)
async def test_without_a_configured_token_every_admin_route_answers_503(
    make_client: Callable[..., httpx.AsyncClient], method: str, path: str
) -> None:
    async with make_client(admin_token=None) as http_client:
        for headers in ({}, AUTH):
            response = await http_client.request(method, path, headers=headers, json={})

            assert response.status_code == 503
            assert response.headers["content-type"].startswith("application/problem+json")
            assert response.json()["title"] == "Admin disabled"


@pytest.mark.parametrize(("method", "path"), ROUTES)
@pytest.mark.parametrize(
    "headers",
    [
        {},
        {"Authorization": "Bearer wrong"},
        {"Authorization": f"Basic {TOKEN}"},
        {"Authorization": TOKEN},
    ],
    ids=["none", "wrong", "wrong-scheme", "no-scheme"],
)
async def test_a_missing_or_wrong_token_is_401_with_a_challenge(
    client: httpx.AsyncClient, method: str, path: str, headers: dict[str, str]
) -> None:
    response = await client.request(method, path, headers=headers, json={})

    assert response.status_code == 401
    assert response.headers["www-authenticate"] == "Bearer"
    body = response.json()
    assert body["status"] == 401 and body["request_id"] == response.headers["x-request-id"]


async def test_the_right_token_gets_in_and_the_log_names_it_by_a_hash_never_in_full(
    client: httpx.AsyncClient,
) -> None:
    with capture_logs() as logs:
        response = await client.get("/v1/admin/jobs", headers=AUTH)

    assert response.status_code == 200
    actions = [e for e in logs if e["event"] == "admin_action"]
    assert len(actions) == 1 and actions[0]["path"] == "/v1/admin/jobs"
    assert TOKEN not in repr(logs)


async def test_the_token_is_only_checked_by_the_admin_routes(client: httpx.AsyncClient) -> None:
    assert (await client.get("/health")).status_code == 200


async def test_the_docs_describe_the_bearer_scheme(client: httpx.AsyncClient) -> None:
    schema = (await client.get("/openapi.json")).json()

    assert "HTTPBearer" in schema["components"]["securitySchemes"]
    assert schema["paths"]["/v1/admin/ingest"]["post"]["security"]


# --------------------------------------------------------------------------------------
# Ingest
# --------------------------------------------------------------------------------------


async def test_ingest_queues_one_job_per_ticker_and_publishes_them(
    client: httpx.AsyncClient, universe: None, published: Published
) -> None:
    response = await client.post(
        "/v1/admin/ingest", headers=AUTH, json={"tickers": ["MSFT", "AAPL"], "start_year": 2020}
    )

    assert response.status_code == 202
    body = response.json()
    assert len(body["batch_id"]) == 32
    assert [(j["ticker"], j["stage"], j["status"], j["reused"]) for j in body["jobs"]] == [
        ("MSFT", "facts", "queued", False),
        ("AAPL", "facts", "queued", False),
    ]
    assert [c[1] for c in published.calls] == [[j["job_id"]] for j in body["jobs"]]
    job = (await client.get(f"/v1/admin/jobs/{body['jobs'][0]['job_id']}", headers=AUTH)).json()
    assert job["params"] == {"ticker": "MSFT", "start_year": 2020} and job["status"] == "queued"


async def test_no_tickers_means_the_whole_universe_and_the_defaults_apply(
    client: httpx.AsyncClient, universe: None
) -> None:
    response = await client.post("/v1/admin/ingest", headers=AUTH, json={})

    assert [j["ticker"] for j in response.json()["jobs"]] == list(UNIVERSE)
    job = (await client.get("/v1/admin/jobs", headers=AUTH)).json()["jobs"][0]
    assert job["params"]["start_year"] == 2019


async def test_a_ticker_with_a_live_job_gets_that_job_back(
    client: httpx.AsyncClient, universe: None, published: Published
) -> None:
    first = (await client.post("/v1/admin/ingest", headers=AUTH, json={"tickers": ["AAPL"]})).json()

    again = (await client.post("/v1/admin/ingest", headers=AUTH, json={"tickers": ["AAPL"]})).json()

    assert again["jobs"][0]["job_id"] == first["jobs"][0]["job_id"] and again["jobs"][0]["reused"]
    assert len(published.calls) == 1


async def test_an_unknown_ticker_is_a_422_problem_and_queues_nothing(
    client: httpx.AsyncClient, universe: None, published: Published
) -> None:
    response = await client.post(
        "/v1/admin/ingest", headers=AUTH, json={"tickers": ["AAPL", "OUT", "ZZZ"]}
    )

    assert response.status_code == 422
    body = response.json()
    assert body["title"] == "Unknown ticker" and "OUT" in body["detail"] and "ZZZ" in body["detail"]
    assert published.calls == []
    assert (await client.get("/v1/admin/jobs", headers=AUTH)).json()["jobs"] == []


@pytest.mark.parametrize(
    "payload",
    [
        {"start_year": 2008},
        {"start_year": "soon"},
        {"stages": ["fetch"]},
        {"stages": []},
        {"tickers": [f"T{i}" for i in range(51)]},
        {"surprise": 1},
    ],
)
async def test_a_bad_request_is_a_422_problem_that_says_where(
    client: httpx.AsyncClient, payload: dict[str, Any]
) -> None:
    response = await client.post("/v1/admin/ingest", headers=AUTH, json=payload)

    assert response.status_code == 422
    body = response.json()
    assert body["title"] == "Invalid request" and body["errors"] and "request_id" in body


async def test_a_repeated_idempotency_key_returns_the_first_answer_and_starts_nothing(
    client: httpx.AsyncClient, universe: None, published: Published
) -> None:
    headers = {**AUTH, "Idempotency-Key": "batch-1"}
    first = await client.post("/v1/admin/ingest", headers=headers, json={"tickers": ["AAPL"]})
    jobs_before = (await client.get("/v1/admin/jobs", headers=AUTH)).json()["jobs"]

    replay = await client.post("/v1/admin/ingest", headers=headers, json={"tickers": ["MSFT"]})

    assert (
        "idempotent-replay" not in first.headers and replay.headers["idempotent-replay"] == "true"
    )
    assert replay.status_code == 202 and replay.json() == first.json()
    assert (await client.get("/v1/admin/jobs", headers=AUTH)).json()["jobs"] == jobs_before
    assert len(published.calls) == 1


async def test_different_keys_are_different_requests_and_a_key_is_not_stored_in_clear(
    client: httpx.AsyncClient, universe: None, redis_client: Redis
) -> None:
    await client.post(
        "/v1/admin/ingest", headers={**AUTH, "Idempotency-Key": "a"}, json={"tickers": ["AAPL"]}
    )
    other = await client.post(
        "/v1/admin/ingest", headers={**AUTH, "Idempotency-Key": "b"}, json={"tickers": ["MSFT"]}
    )

    assert "idempotent-replay" not in other.headers
    keys = [k.decode() for k in await redis_client.keys("marketlens:idem:*")]
    assert len(keys) == 2 and all(k.split(":")[-1] not in ("a", "b") for k in keys)
    assert await redis_client.ttl(keys[0]) > 0


async def test_a_key_over_128_characters_is_rejected(
    client: httpx.AsyncClient, universe: None
) -> None:
    response = await client.post(
        "/v1/admin/ingest", headers={**AUTH, "Idempotency-Key": "k" * 129}, json={}
    )

    assert response.status_code == 422


# --------------------------------------------------------------------------------------
# Jobs
# --------------------------------------------------------------------------------------


async def seed_jobs(url: str, count: int) -> list[int]:
    engine = create_engine(url)
    try:
        async with create_session_factory(engine)() as session:
            ids = []
            for i in range(count):
                job = await create_job(session, "company_facts" if i % 2 else "other", {"i": i})
                if i % 3 == 0:
                    await finish_job(session, job.id, status="failed", error="X: y")
                ids.append(job.id)
            await session.commit()
            return ids
    finally:
        await engine.dispose()


async def test_jobs_come_newest_first_with_every_column(
    client: httpx.AsyncClient, migrated_database_url: str
) -> None:
    ids = await seed_jobs(migrated_database_url, 3)

    page = (await client.get("/v1/admin/jobs", headers=AUTH)).json()

    assert [j["id"] for j in page["jobs"]] == ids[::-1] and page["next_cursor"] is None
    assert set(page["jobs"][0]) == {
        "id", "job_type", "params", "status", "attempt", "created_at", "started_at",
        "finished_at", "error", "stats", "celery_task_id",
    }  # fmt: skip


async def test_jobs_can_be_filtered_by_status_and_type(
    client: httpx.AsyncClient, migrated_database_url: str
) -> None:
    await seed_jobs(migrated_database_url, 6)

    failed = (await client.get("/v1/admin/jobs?status=failed", headers=AUTH)).json()["jobs"]
    typed = (await client.get("/v1/admin/jobs?job_type=company_facts", headers=AUTH)).json()["jobs"]

    assert failed and all(j["status"] == "failed" and j["error"] == "X: y" for j in failed)
    assert typed and all(j["job_type"] == "company_facts" for j in typed)


async def test_an_unknown_status_is_a_422(client: httpx.AsyncClient) -> None:
    response = await client.get("/v1/admin/jobs?status=stuck", headers=AUTH)

    assert response.status_code == 422 and "queued" in response.json()["detail"]


async def test_pages_follow_the_cursor_until_the_end(
    client: httpx.AsyncClient, migrated_database_url: str
) -> None:
    ids = await seed_jobs(migrated_database_url, 5)

    first = (await client.get("/v1/admin/jobs?limit=2", headers=AUTH)).json()
    second = (
        await client.get(f"/v1/admin/jobs?limit=2&cursor={first['next_cursor']}", headers=AUTH)
    ).json()
    last = (
        await client.get(f"/v1/admin/jobs?limit=2&cursor={second['next_cursor']}", headers=AUTH)
    ).json()

    seen = [j["id"] for page in (first, second, last) for j in page["jobs"]]
    assert seen == ids[::-1] and last["next_cursor"] is None


@pytest.mark.parametrize("query", ["limit=0", "limit=201", "cursor=0", "limit=x"])
async def test_bad_paging_is_a_422(client: httpx.AsyncClient, query: str) -> None:
    assert (await client.get(f"/v1/admin/jobs?{query}", headers=AUTH)).status_code == 422


async def test_one_job_by_id_and_a_missing_one_is_a_404_problem(
    client: httpx.AsyncClient, migrated_database_url: str
) -> None:
    (job_id,) = await seed_jobs(migrated_database_url, 1)

    found = await client.get(f"/v1/admin/jobs/{job_id}", headers=AUTH)
    missing = await client.get("/v1/admin/jobs/9999", headers=AUTH)

    assert found.status_code == 200 and found.json()["id"] == job_id
    assert missing.status_code == 404 and missing.json()["title"] == "Not found"
    assert missing.headers["content-type"].startswith("application/problem+json")


# --------------------------------------------------------------------------------------
# Request ids
# --------------------------------------------------------------------------------------


async def test_a_callers_request_id_is_echoed_and_otherwise_one_is_made(
    client: httpx.AsyncClient,
) -> None:
    echoed = await client.get("/health", headers={"X-Request-ID": "abc-123"})
    made = await client.get("/health")

    assert echoed.headers["x-request-id"] == "abc-123"
    assert len(made.headers["x-request-id"]) == 32
    assert (await client.get("/nope")).json()["title"] == "HTTP error"
