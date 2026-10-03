# ADR-008: Own EDGAR client instead of a library

- **Status:** Accepted
- **Date:** 2026-10-03
- **Deciders:** Savya

## Context

Week 2 needed one component to read three SEC endpoints (submissions, company facts, Archives documents) for 50 companies, from Celery workers, within the SEC's fair-access rules. Requirements: one request rate shared by every worker process, a stop when the SEC blocks us, a disk cache that survives restarts, and tests that never call the SEC. The Item parser is a separate decision (ADR-013, to be written in Week 3) and is not made here.

## Options considered

No library was installed or tried. The reasons below come from our requirements, not from testing them, and are unverified.

| Option | Strengths | Why not chosen |
| --- | --- | --- |
| **Own client on httpx, Redis and tenacity** (chosen) | Exactly our rate limit, block handling, cache layout and test seams | We maintain it (see costs) |
| **edgartools** | Parses filings into objects, wide coverage of forms and XBRL statements | Fetching and parsing come together; unverified whether its rate limit can be shared by several processes through Redis |
| **sec-edgar-downloader** | Simple download of filings to disk | Unverified whether it fits our layout, cross-process limit or injected transport; it does not parse |
| **Paid filing APIs** | No scraping rules, often pre-parsed | Cost; data and uptime we do not control; the TRD plans edgartools only as a parser coverage baseline (ADR-013) |

## Decision

Write `ingestion/edgar_client.py` (async, httpx) as the only code that talks to the SEC.

- **Rate limit:** a Redis Lua token bucket with capacity 1, using Redis `TIME`, shared by every process. `SEC_MAX_RPS` is 8, under the SEC's 10.
- **Block handling:** a 403 sets a shared `edgar:blocked` flag (1 hour) and raises `EdgarBlocked`, which is never retried. 429, 5xx and timeouts retry with jittered backoff.
- **Cache:** filing documents are stored forever under `{RAW_DATA_DIR}/{cik10}/{accession}/{filename}`; JSON has a TTL. Writes are atomic.
- **Testing:** the transport is injectable, so tests use `httpx.MockTransport` with real, trimmed SEC responses and hand-built error cases.

## Consequences

**What this makes possible**
- **No SEC call in any test.** 88 client tests and all 739 tests run offline; CI needs no network access to the SEC.
- **Idempotent ingestion.** A cached document is served without a request, so a re-run costs nothing.
- **Real-data quirks handled in one place.** Found in real responses: extra submissions pages are bare columns with no `recent` wrapper; CIKs are integers in the ticker map and company facts but zero-padded strings in submissions; a page's `filingTo` understates its rows (a JPMorgan page held rows filed a day later), so discover skips pages with a 7-day margin; a ticker can move to a new parent (XOM in July 2026), which the `no_annual_report` check caught.

**What it costs**
- **Maintenance.** The client is 524 lines with about 1,560 lines of tests. Every SEC change is ours to find and fix.
- **Features libraries have and we lack** (library side unverified): parsing of financial statements, other forms (Form 4, 13F), full-text search. Ours: no amendments (10-K/A, 10-Q/A), no predecessor CIKs, only the primary document of a filing, no request metric yet.
- **Handling the SEC does not document.** The status and duration of a block are unknown, so the 403 and 429 rules are a conservative guess.
- **Narrow coverage.** Only 50 companies and three forms have run through it. Other filers may show quirks we have not met.

## Evidence

- **Verified live:** 50 companies, 6,676 filings; a re-run inserted 0. Download of 1,541 documents (5.99 GB), 0 failures, a re-run selected 0. The run took about 3 minutes, held at about 8 documents per second by the bucket. Celery then ran sync, discover and download end to end.
- **Verified in tests only:** the bucket is shared by two clients with separate Redis connections (`test_two_clients_share_one_limit`, one process); the 403 flag and its expiry; retry and error mapping.
- **Not verified:** rate across several OS processes against the live SEC (the live download was one process, four downloads at once); any 403 or 429 from the real SEC; edgartools or any other library against our requirements.

## Revisit when

- The SEC blocks us or changes its access rules, and the fix is large.
- The universe grows beyond the large caps, or the project needs forms we do not fetch, and a library covers them at lower cost than extending the client.
- The W3 coverage comparison with edgartools shows it parses fetched filings better; adopt it for parsing only, and keep this client for fetching.
