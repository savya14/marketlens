# Spec: `ingestion/edgar_client.py`

Status: draft for implementation (W2). Source: TRD section 4 ("Rate-limited EDGAR client"), PRD section on SEC fair access.
Acceptance: `tests/integration/test_edgar_client.py` and `tests/integration/test_edgar_token_bucket.py` pass.

The client is the only code that talks to the SEC. It enforces the SEC's fair-access rules for every worker
at once, retries what is safe to retry, stops on what is not, and never downloads the same document twice.

## 1. What it talks to

| Endpoint | URL | Notes |
|---|---|---|
| Ticker map | `https://www.sec.gov/files/company_tickers.json` | `{"0": {"cik_str": 320193, "ticker": "AAPL", "title": "Apple Inc."}, ...}` |
| Submissions | `https://data.sec.gov/submissions/CIK0000320193.json` | CIK padded to 10 digits. `filings.recent` holds parallel arrays for about the latest 1,000 filings |
| Submissions page | `https://data.sec.gov/submissions/<filings.files[].name>` | Older filings, listed under `filings.files` |
| Company facts | `https://data.sec.gov/api/xbrl/companyfacts/CIK0000320193.json` | Large (several MB), so use a longer read timeout than for the others |
| Archives | `https://www.sec.gov/Archives/edgar/data/320193/000032019324000123/<filename>` | CIK **unpadded**, accession number **without dashes** |

Fair access: at most 10 requests/second, and a declared `User-Agent` with a contact email. The SEC does not document
the status code or duration of a block; we treat 403 as "stop" because it is the usual symptom and the safe reading.

## 2. Public interface

All in `marketlens.ingestion.edgar_client`. Async, because HTTP clients are async (TRD 2).

```python
class EdgarClient:
    def __init__(
        self,
        *,
        user_agent: str | None,
        redis: Redis,                      # redis.asyncio.Redis
        cache_dir: Path,
        max_rps: float = 8,
        transport: httpx.AsyncBaseTransport | None = None,
        clock: Callable[[], float] = time.time,
        sleep: Callable[[float], Awaitable[None]] = asyncio.sleep,
        max_attempts: int = 5,
    ) -> None: ...

    async def __aenter__(self) -> Self: ...
    async def __aexit__(self, *exc: object) -> None: ...
    async def aclose(self) -> None: ...

    async def get_ticker_map(self) -> dict[str, Any]: ...
    async def get_submissions(self, cik: int | str) -> dict[str, Any]: ...
    async def get_submissions_page(self, cik: int | str, name: str) -> dict[str, Any]: ...
    async def get_company_facts(self, cik: int | str) -> dict[str, Any]: ...
    async def get_filing_document(self, cik: int | str, accession_no: str, filename: str) -> Path: ...
    async def clear_block(self) -> None: ...   # operator reset of the 403 stop flag


class RedisTokenBucket:
    def __init__(self, redis: Redis, key: str, rate_per_second: float) -> None: ...
    async def try_acquire(self) -> float: ...  # 0.0 = granted, otherwise seconds to wait
    async def acquire(self) -> None: ...       # try_acquire in a loop, sleeping the returned wait


class EdgarError(MarketLensError):             # base; also raised for unexpected 4xx
    status_code: int | None                    # HTTP status that caused it, if any
class EdgarConfigError(EdgarError): ...        # missing or invalid User-Agent
class EdgarNotFound(EdgarError): ...           # 404
class EdgarUnavailable(EdgarError): ...        # 429, 5xx, timeouts, transport errors, retries exhausted
class EdgarBlocked(EdgarError): ...            # 403, or the shared stop flag is set
```

- `MarketLensError` is in `marketlens.core.errors`.
- JSON methods return the parsed JSON (typed models belong to `filings.py` and `xbrl.py`).
- `get_filing_document` returns the `Path` of the cached file; the bytes are stored exactly as received (no decoding).
- `transport`, `clock` and `sleep` exist so tests can control the network and time. `sleep` is used **only** for
  retry backoff. The token bucket waits in real time, because it depends on Redis time.
- The caller owns `redis`; `aclose()` closes only the HTTP client.

### Inputs

- `cik`: an `int`, or a `str` of digits. Normalise to an int. Pad to 10 digits for `data.sec.gov` URLs and cache
  names, unpadded for Archives. Anything else (negative, non-digit, empty) raises `ValueError`.
- `accession_no`: dashed form `NNNNNNNNNN-YY-NNNNNN` (matches the DB natural key); anything else raises `ValueError`.
  The Archives URL uses it without dashes.
- `filename` and `name`: must not be empty or contain `/`, `\` or `..`, so a response can never write outside the
  cache. Violations raise `ValueError`.
- Validation happens before any cache or network access.
- `user_agent`: `None`, blank, or no email-like token raises `EdgarConfigError` in `__init__`. The same value is
  sent as the `User-Agent` header on every request.

## 3. Request flow

For each `get_*` call:

1. Validate inputs.
2. Serve from the disk cache if the entry is fresh (section 5). Cache hits make no request, take no token, and
   work even while the stop flag is set.
3. If the stop flag `edgar:blocked` exists in Redis, raise `EdgarBlocked` (no request, no token).
4. Up to `max_attempts` times: take one token from the bucket, send the request, handle the response (section 4).
5. On 200, write the cache and return.

Every actual HTTP attempt, including each retry, takes a token. Redirects are not followed, because the SEC does not
redirect these paths and a redirect would be an unmetered request.

## 4. Response handling

| Outcome | Behaviour |
|---|---|
| 200 | Return, and cache. Only 200 responses are ever cached. |
| 404 | `EdgarNotFound`. No retry. Not cached. |
| Other 4xx except 403 and 429 | `EdgarError` with `status_code`. No retry. |
| 3xx | `EdgarError` with `status_code`. No retry, and the redirect is not followed. |
| 429 | Retry. `Retry-After` (integer seconds) is a floor for the wait before the next attempt. If it is larger than 60 s, raise `EdgarUnavailable` immediately without sleeping, so the Celery task retries later. An unparsable `Retry-After` is ignored. |
| 5xx | Retry with exponential backoff and full jitter, each wait capped at 60 s. |
| `httpx.TimeoutException`, `httpx.TransportError` | Same as 5xx. |
| Retries exhausted | `EdgarUnavailable`. Exactly `max_attempts` requests were made (default 5, per TRD). `status_code` is the last HTTP status, or `None` if the last failure was a timeout or transport error, in which case that `httpx` exception is the `__cause__`. |
| 403 | See below. |

Use `tenacity` or a hand-written loop; the observable behaviour is what the tests check.

### 403: stop all SEC work

A 403 usually means a missing User-Agent or a block. The title of the SEC's page tells which; it goes into the log line and the error, the rest of the
page does not, because it can name the address the request came from. Retrying makes a block worse, so:

1. Do not retry and do not sleep.
2. Set Redis key `edgar:blocked` with a 1 hour TTL, so the system recovers without a human but does not hammer the
   SEC meanwhile. `clear_block()` deletes the key for an operator who has fixed the cause.
3. Log event `edgar_blocked` at **error** level (structlog) with the URL and status. This log line is the alert for
   now; the real alert integration comes with the alerts week.
4. Raise `EdgarBlocked`. It is deliberately **not** a subclass of `EdgarUnavailable`, so a caller that retries on
   `EdgarUnavailable` does not retry a block.

While the key exists, every client that shares the Redis raises `EdgarBlocked` at step 3 of the request flow.

## 5. Disk cache

Under `cache_dir`:

| What | Path | Freshness |
|---|---|---|
| Filing document | `{cik10}/{accession_no}/{filename}` | Forever (filings never change once filed) |
| Submissions | `_json/submissions/CIK{cik10}.json` | 10 minutes (TRD 4) |
| Submissions page | `_json/submissions/{name}` | 10 minutes |
| Company facts | `_json/companyfacts/CIK{cik10}.json` | 1 hour (proposal; TRD is silent) |
| Ticker map | `_json/ticker_map.json` | 24 hours (proposal; TRD is silent) |

- JSON entries are fresh while `clock() - file mtime < ttl`.
- Write to a temporary file in the same directory, then `os.replace`. A failed or half-finished download never
  becomes a cache entry, and a leftover temporary file is never read as one.
- A new client instance sees the existing cache.
- Concurrent identical requests may both fetch; the atomic replace makes that harmless. Single-flight within a
  process is optional and not tested.

## 6. Token bucket

`RedisTokenBucket` is the shared limiter: one bucket for all workers, so adding workers cannot raise the rate.
`EdgarClient` builds one with key `edgar:bucket` and `max_rps`.

- One Lua script, so check-and-take is atomic across workers. State lives under one Redis key, `key` itself
  (no helper keys), so the bucket is one key and one `PEXPIRE`.
- Time comes from Redis `TIME` inside the script, never from worker clocks, so clock skew between workers cannot
  matter.
- **Capacity is 1 token.** Requests are spaced at least `1/rate` apart. A bigger capacity would allow a burst of N
  followed by a full refill within the same second (8 at t=0 and 8 more at t=0.99 is 16 requests in one second),
  which breaks the SEC limit.
- `try_acquire()` returns `0.0` if a token was taken, else the seconds until one will be available. `acquire()` loops.
- The key has a `PEXPIRE` so an idle bucket disappears.
- `rate_per_second <= 0` raises `ValueError`.

## 7. Out of scope

- `edgar_requests_total{status}` metric (TRD 10) and the alert hook for 403.
- Celery tasks, `filings` table, retry at task level (the client raises; tasks decide).
- Moving the bucket into `core/` for other providers. Do that when a second user exists.
- A real worker check that `SEC_USER_AGENT` is set at startup (when the worker exists; `Settings.sec_user_agent` is
  optional and the client raises `EdgarConfigError` when it is missing).
