# Spec: W5a stored sections and the public read API

Status: approved by Savya through the W5a session prompt, 2026-12-20.
Source: TRD section 3 ("Filings and financials"), section 4 ("Filing pipeline", "Idempotency"), section 8 (conventions and endpoints),
section 10 (testing, performance), PRD F1, F4 (FR-4.1 to 4.3) and "Screens", ADR-014 ("API changes"), `docs/specs/item-parser.md`
sections 1 to 4, `docs/specs/xbrl-facts.md` 3.2 and 6.11. Every `ingestion/`, `api/`, `db/` and `workers/` path means
`src/marketlens/...`.

## 1. Scope

| Piece | What | Where |
|---|---|---|
| Schema | `filing_sections`; `filings.parse_status` and `filings.item_statuses` | migration `0006`, `db/models/` |
| Section storage | Run the Item parser on a downloaded filing and store what it found | `ingestion/sections.py` |
| Pipeline | A `parse_sections` task on the `cpu` queue, after download in the daily chain; a CLI for the backfill | `workers/`, `docker-compose.yml`, `Makefile` |
| API foundations | One engine and one Redis client per process, `/ready`, cursors, ticker lookup, rate limit, cache headers | `api/` |
| Read endpoints | Companies, filings, section text in windows, financials and compare | `api/routers/` |
| Contract | Schemathesis over every public route; an OpenAPI snapshot | `tests/contract/` |

Not in scope: chunks, embeddings, search and Q&A (W5 to W7), accounts (W7c), `web/`, Caddy and deployment (W7b, W8b-1). Two things the
TRD's endpoint table promised are left out on purpose: the **last close** on the company profile (prices are After v1.0) and the
**anchor** parameter of the section endpoint (a chunk id needs chunks, which W5 adds). The Item parser is frozen: this unit calls
`parse_items` and changes nothing in it.

## 2. Schema (migration `0006`)

### 2.1 `filing_sections`

One row per Item the parser found. An Item it did not find has no row; its status is in `filings.item_statuses`.

| Column | Type | Notes |
|---|---|---|
| `id` | bigint identity, PK | kept by a re-parse (an upsert, 3.2), so `chunks.section_id` can reference it in W5 |
| `filing_id` | bigint, FK to `filings`, `ON DELETE CASCADE` | a section has no meaning without its filing |
| `item_code` | text | `1`, `1A`, `7`, `7A`, `8`, `I.2`, `II.1A` (`ITEM_CODES`) |
| `section_kind` | text | `business`, `risk_factors`, `mdna`, `market_risk`, `financials` (3.1) |
| `title` | text | the heading as printed; a record of the document, never used as a name |
| `text` | text | `visible_text(document)[char_start:char_end]` |
| `char_start`, `char_end`, `char_count` | int | offsets into the visible text, valid for the filing's `parser_version` |
| `parse_method` | text | `heading`, `section_title`, `llm_assisted` (not built) |
| `parse_confidence` | float | 0.5 to 1: the parser returns nothing below 0.5 |
| `paragraph_starts` | int[], nullable | added by migration `0007` (W8a, `web-pages.md` 5): where lines start in `text`, the first always 0 |

`UNIQUE (filing_id, item_code)`. CHECKs: the code, the kind and the method are known; `char_start >= 0`; `char_end > char_start`;
`char_count = char_end - char_start`; `char_count = length(text)`; confidence between 0.5 and 1. The `length(text)` check is what makes
the window endpoint safe: it serves `total_chars` from `char_count` without reading the text, so the two must never disagree.

### 2.2 New columns on `filings`

| Column | Type | Notes |
|---|---|---|
| `parse_status` | text, null | `ok`, `partial`, `unsupported` (item-parser.md 4.7). NULL until parsed |
| `item_statuses` | jsonb, null | Item code to its status, for example `{"7": {"status": "found"}, "7A": {"status": "combined", "combined_into": "7"}}`. NULL until parsed |

Both are set together or not at all (a CHECK). Why they exist: without them the API could only answer a bare 404 for an Item with no
row, and the filing viewer has to say "Item 7 is incorporated by reference"; and parser coverage becomes a SQL query (3.4) instead of a
20-minute script.

## 3. Storing sections

### 3.1 Kinds

`section_kind_for(item_code)`: `1` is `business`; `1A` and `II.1A` are `risk_factors`; `7` and `I.2` are `mdna`; `7A` is
`market_risk`; `8` is `financials`. One filter value then covers both forms, which is why retrieval filters use the kind and never the code.

### 3.2 One filing

1. Read the file at `RAW_DATA_DIR / raw_path` and run `parse_items` (CPU work, in a worker process).
2. In one transaction: upsert the found sections on `(filing_id, item_code)`; delete the filing's rows for Items no longer found; set
   `status = parsed`, `parser_version`, `parsed_at`, `parse_status`, `item_statuses`, and clear `error`.

A file that is missing or unreadable sets `status = failed` and `error = '<ExceptionName>: <message>'`; sections stored by an earlier
parse stay, because they are still true for the `parser_version` they carry. Any other exception is a bug in the parser (it never raises
on odd input), so it stops the run; every filing finished before it is kept.

Postgres cannot store a NUL character in text. Each one is replaced by a space, one character for one, so offsets do not move.

### 3.3 Which filings

10-K and 10-Q with a file on disk (`raw_path` set) that are `downloaded`, or parsed by a `parser_version` other than the current one
(version-driven reprocessing, TRD 4), or `failed` after the download (so a later run retries them). `--all` takes every one. Order: new
downloads first, then stale ones, then failed ones, newest first inside each group, so a small limit always serves tonight's filings first.

### 3.4 Coverage in SQL

```sql
select form_type, count(*) filter (where parse_status = 'ok') as covered, count(*) as parsed
from filings where parse_status is not null group by form_type;
```

### 3.5 Running it

- `make parse-sections ARGS="--limit 20"` runs `python -m marketlens.ingestion.sections [--limit N] [--forms 10-K,10-Q] [--all]` on the
  host, with a process pool for parsing. Only the parent process writes to the database.
- The task `marketlens.parse_sections` runs on the `cpu` queue in `worker-cpu`, one filing at a time, at most 500 per run. It is the
  third link of the daily chain: discover, download, parse. `worker-cpu` never calls the SEC, so it starts without `SEC_USER_AGENT`.

## 4. API conventions

- **Public and read-only.** Every route here is a `GET` without authentication. Only universe companies are served: a company that left
  the universe is a 404 everywhere.
- **Errors** are problem JSON (RFC 9457, `application/problem+json`) with `type`, `title`, `status`, `detail` and `request_id`; a
  validation error adds `errors`. 400: malformed cursor. 404: unknown ticker, accession or Item, with the reason. 422: a parameter out of
  range or an unknown metric. 429: rate limited. 500: a bug or a lost database, without the cause. 503: `/ready` only.
- **Pagination.** `cursor` and `limit` (default 50, 1 to 200). The cursor is opaque: base64url JSON of the last row's sort key and id. The
  next page is a keyset condition (`(filing_date, id) < (:date, :id)`), never an `OFFSET`, so a page costs the same however deep it is and
  a filing inserted meanwhile cannot shift it. `next_cursor` is null on the last page.
- **Rate limit.** 120 requests a minute per client address (`PUBLIC_RATE_LIMIT_PER_MINUTE`) over all the public `/v1` GET routes
  together, as a token bucket in Redis that holds one minute's worth. Over it: 429 with `Retry-After`. `client_ip` is the one
  place that reads the address: the one Caddy forwards, or the socket's (`web-setup.md` 2). If Redis is down the limiter lets
  requests through and logs it: the data is in Postgres, and TRD 10 asks for degraded service, not an outage. Admin routes, `/health` and
  `/ready` are not limited.
- **Caching.** `Cache-Control: public, max-age=300` on every successful read. Section windows use `max-age=86400` and a strong `ETag`
  made of the accession, Item, `parser_version`, window and a constant for the shape of the response; `If-None-Match` gives a 304
  without reading the text. Errors carry no cache header.
- **Connections.** One SQLAlchemy engine and one Redis client per process and URL (`api/deps.py`), closed at shutdown.

## 5. Endpoints

### 5.1 Operations

`GET /health`: 200 `{"status": "ok"}`; liveness, touches nothing.

`GET /ready`: `SELECT 1` on Postgres and `PING` on Redis, at the same time, two seconds each at most. 200
`{"status": "ready", "checks": {"postgres": "ok", "redis": "ok"}}`, or a 503 problem whose `detail` and `failed` name what failed.

### 5.2 Companies

**`GET /v1/companies?query=&cursor=&limit=`**: the universe, sorted by ticker. `query` (up to 100 characters) matches the start of the
ticker or any part of the name, in any case. Response: `companies[]` (`ticker`, `name`, `cik`, `sector`, `industry`, `exchange`) and
`next_cursor`.

**`GET /v1/companies/{ticker}`**: the list fields plus `sic` and `fiscal_year_end` (`MMDD`), `latest_filings` (the 5 latest 10-K and 10-Q filings,
5.3) and `fiscal_years` (years with resolved metrics, newest first). The ticker matches in any case. 404 names an unknown one.

**`GET /v1/companies/{ticker}/filings?form=&from=&to=&cursor=&limit=`**: newest first by `filing_date`, then id. `form` is `10-K`, `10-Q` or
`8-K`; without it the list holds 10-K and 10-Q (8-Ks are discovered but not downloaded, and there are three of them for every periodic
report). `from` and `to` are inclusive filing dates, written `YYYY-MM-DD` only.

```json
{"filings": [{"accession_no": "0000320193-25-000079", "ticker": "AAPL", "company_name": "Apple Inc.", "form_type": "10-K",
  "filing_date": "2025-10-31", "period_of_report": "2025-09-27", "fiscal_year": 2025, "fiscal_period": "FY",
  "parse_status": "ok", "sec_url": "https://www.sec.gov/Archives/edgar/data/320193/000032019325000079/aapl-20250927.htm"}],
 "next_cursor": "WyIyMDI1LTEwLTMxIiwxMjNd"}
```

### 5.3 Filings

**`GET /v1/filings?form=&cursor=&limit=`**: the same items across the universe, for the landing page. Same default forms.

**`GET /v1/filings/{accession}`**: one filing's item fields, `item_statuses` (2.2; null until parsed) and `sections` in document order
without their text: `item_code`, `section_kind`, `title`, `char_count`, `parse_method`, `parse_confidence`.

**`GET /v1/filings/{accession}/sections/{item}?offset=0&length=20000`**: a window of one section's text (ADR-014).

- `offset` (0 or more) and `length` (1 to 100,000) count characters, and the window is cut in SQL with `substr`, so a section of 962,324
  characters (Southern Company FY2018, Item 7) never reaches the API whole.
- Response: `accession_no`, `item_code`, `section_kind`, `title`, `parse_method`, `parse_confidence`, `text`, `offset`, `length` (of the
  text returned), `total_chars`, `next_offset` (null at the end), `paragraph_starts` (where lines start in `text`, which has no line breaks;
  added in W8a, `web-pages.md` 5). An `offset` past the end gives an empty text, a null `next_offset` and null `paragraph_starts`.
- Item codes are written as stored: `1A`, `7`, `I.2`, `II.1A`.
- 404, with the reason in `detail`: an unknown accession; a code the form does not have; a filing not parsed yet; and for an Item without
  a section its status: content elsewhere in the document (`pointer`), in an exhibit (`by_reference`), in another Item (`combined`), or
  not found by the parser (`not_found`).

### 5.4 Financials

**`GET /v1/companies/{ticker}/financials?metrics=&period=annual&years=5`**

- `metrics`: comma-separated names from `config/concept_map.yaml`, default all 18; 422 lists the valid names for an unknown one.
- `period`: `annual` (default) or `quarterly`. `years`: 1 to 20 (default 5), counted back from the latest fiscal year that has data for
  the metrics and period asked for.
- Response: `ticker`, `name`, `period`, `metrics[]` with `metric`, `label`, `unit` and `values[]`, oldest first. A metric without data
  is there with an empty `values`.

| Value field | Notes |
|---|---|
| `fiscal_year`, `fiscal_period` | `FY`, or `Q1` to `Q4` |
| `period_start`, `period_end` | `period_start` is null for a balance-sheet metric |
| `value` | a decimal **string**, exact. The column is `numeric(30,6)`; a JSON number becomes a 64-bit float in every JavaScript client, which holds about 15 significant digits |
| `unit`, `split_factor` | `split_factor` is a decimal string too (xbrl-facts.md 6.11) |
| `derivation`, `restated` | `reported`, `ytd_difference`, `fy_minus_9m` |
| `source_concept`, `source_accession`, `source_url` | the link is built from the CIK and the accession, because the source can be an amendment that is not in `filings` |
| `served_from` | `"FY"` on a Q4 that is the year-end balance, else null |
| `count_date` | `shares_outstanding` only: the date the shares were counted, else null |

Two rules from STATUS:

- A balance-sheet metric has no stored Q4: the year-end balance is the `FY` row. The quarterly series serves that row as `Q4` with
  `served_from: "FY"`.
- `shares_outstanding` is often the cover-page count, taken weeks after the period end. `count_date` is the `period_end` of the fact it
  came from (the first id of `source_fact_ids`).

**`GET /v1/financials/compare?tickers=&metric=&years=5&period=annual`**: 1 to 5 tickers (FR-4.3) and one metric. Response: `metric`, `label`,
`unit`, `period`, `series[]` with `ticker`, `name` and the same `values[]`, in the order asked for. Years count back from each
company's own latest year, so `years=1` gives each its newest value. A company without data has an empty series. An unknown ticker is a 404.

**`GET /v1/status`** (W8b-1, `launch.md` 5): how old the data is. `newest_filing` (filing date of the newest 10-K or 10-Q, or null), `last_update` (when
the last complete update ended, or null) and `state`: `idle`, `updating` or `failed`. It never says why an update failed.

### 5.5 Errors, caching and examples

| Endpoint | Errors besides 422 and 429 | `max-age` |
|---|---|---|
| `/health` | none, and no 422 or 429 | none |
| `/ready` | 503, and no 422 or 429 | none |
| `/v1/companies`, `/v1/filings` | 400 cursor | 300 |
| `/v1/companies/{ticker}`, `.../financials`, `/v1/financials/compare` | 404 ticker | 300 |
| `/v1/companies/{ticker}/filings` | 400 cursor, 404 ticker | 300 |
| `/v1/filings/{accession}` | 404 accession | 300 |
| `/v1/filings/{accession}/sections/{item}` | 404 accession, Item or no text; 304 | 86,400 |
| `/v1/status` | none, and no 422 | none (`no-store`) |

Real answers of the local stack on 2026-12-20, with each list cut to its last entry:

`GET /ready`: 200

```json
{"status": "ready", "checks": {"postgres": "ok", "redis": "ok"}}
```

`GET /v1/companies?query=nv`: 200

```json
{"companies": [{"ticker": "NVDA", "name": "NVIDIA CORP", "cik": "0001045810", "sector": "Information Technology", "industry": null, "exchange": null}], "next_cursor": null}
```

`GET /v1/companies/nvda`: 200

```json
{"ticker": "NVDA", "name": "NVIDIA CORP", "cik": "0001045810", "sector": "Information Technology", "industry": null, "exchange": null, "sic": null, "fiscal_year_end": "0131", "latest_filings": [{"accession_no": "0001045810-25-000230", "ticker": "NVDA", "company_name": "NVIDIA CORP", "form_type": "10-Q", "filing_date": "2025-11-19", "period_of_report": "2025-10-26", "fiscal_year": 2026, "fiscal_period": "Q3", "parse_status": "ok", "sec_url": "https://www.sec.gov/Archives/edgar/data/1045810/000104581025000230/nvda-20251026.htm"}], "fiscal_years": [2027, 2026, 2025]}
```

`GET /v1/companies/NVDA/filings?form=10-K&limit=1`: 200

```json
{"filings": [{"accession_no": "0001045810-26-000021", "ticker": "NVDA", "company_name": "NVIDIA CORP", "form_type": "10-K", "filing_date": "2026-02-25", "period_of_report": "2026-01-25", "fiscal_year": 2026, "fiscal_period": "FY", "parse_status": "ok", "sec_url": "https://www.sec.gov/Archives/edgar/data/1045810/000104581026000021/nvda-20260125.htm"}], "next_cursor": "WyIyMDI2LTAyLTI1Iiw0ODM1XQ"}
```

`GET /v1/filings?limit=1`: 200

```json
{"filings": [{"accession_no": "0000723125-26-000044", "ticker": "MU", "company_name": "MICRON TECHNOLOGY INC", "form_type": "10-Q", "filing_date": "2026-12-18", "period_of_report": "2026-12-03", "fiscal_year": 2027, "fiscal_period": "Q1", "parse_status": "ok", "sec_url": "https://www.sec.gov/Archives/edgar/data/723125/000072312526000044/mu-20261203.htm"}], "next_cursor": "WyIyMDI2LTEyLTE4Iiw0MjIwXQ"}
```

`GET /v1/filings/0001045810-25-000023`: 200

```json
{"accession_no": "0001045810-25-000023", "ticker": "NVDA", "company_name": "NVIDIA CORP", "form_type": "10-K", "filing_date": "2025-02-26", "period_of_report": "2025-01-26", "fiscal_year": 2025, "fiscal_period": "FY", "parse_status": "ok", "sec_url": "https://www.sec.gov/Archives/edgar/data/1045810/000104581025000023/nvda-20250126.htm", "item_statuses": {"1": {"status": "found", "combined_into": null}, "7": {"status": "found", "combined_into": null}, "8": {"status": "pointer", "combined_into": null}, "1A": {"status": "found", "combined_into": null}, "7A": {"status": "found", "combined_into": null}}, "sections": [{"item_code": "7A", "section_kind": "market_risk", "title": "Quantitative and Qualitative Disclosures about Market Risk", "char_count": 3304, "parse_method": "heading", "parse_confidence": 0.9}]}
```

`GET /v1/filings/0001045810-25-000023/sections/1A?offset=0&length=60`: 200

```json
{"accession_no": "0001045810-25-000023", "item_code": "1A", "section_kind": "risk_factors", "title": "Risk Factors", "parse_method": "heading", "parse_confidence": 0.9, "text": "Item 1A. Risk Factors The following risk factors should be c", "offset": 0, "length": 60, "total_chars": 110756, "next_offset": 60}
```

`GET /v1/companies/AAPL/financials?metrics=shares_outstanding&years=1`: 200

```json
{"ticker": "AAPL", "name": "Apple Inc.", "period": "annual", "metrics": [{"metric": "shares_outstanding", "label": "Shares outstanding", "unit": "shares", "values": [{"fiscal_year": 2026, "fiscal_period": "FY", "period_start": null, "period_end": "2026-09-26", "value": "14532259000", "unit": "shares", "derivation": "reported", "restated": false, "split_factor": "1", "source_concept": "us-gaap:CommonStockSharesOutstanding", "source_accession": "0000320193-26-000026", "source_url": "https://www.sec.gov/Archives/edgar/data/320193/000032019326000026/0000320193-26-000026-index.htm", "served_from": null, "count_date": "2026-09-26"}]}]}
```

`GET /v1/companies/AAPL/financials?metrics=total_assets&years=2&period=quarterly`: 200

```json
{"ticker": "AAPL", "name": "Apple Inc.", "period": "quarterly", "metrics": [{"metric": "total_assets", "label": "Total assets", "unit": "USD", "values": [{"fiscal_year": 2026, "fiscal_period": "Q4", "period_start": null, "period_end": "2026-09-26", "value": "404548000000", "unit": "USD", "derivation": "reported", "restated": false, "split_factor": "1", "source_concept": "us-gaap:Assets", "source_accession": "0000320193-26-000026", "source_url": "https://www.sec.gov/Archives/edgar/data/320193/000032019326000026/0000320193-26-000026-index.htm", "served_from": "FY", "count_date": null}]}]}
```

`GET /v1/financials/compare?tickers=AAPL,RTX&metric=net_income&years=1`: 200

```json
{"metric": "net_income", "label": "Net income attributable to the parent", "unit": "USD", "period": "annual", "series": [{"ticker": "RTX", "name": "RTX Corp", "values": [{"fiscal_year": 2025, "fiscal_period": "FY", "period_start": "2025-01-01", "period_end": "2025-12-31", "value": "6732000000", "unit": "USD", "derivation": "reported", "restated": false, "split_factor": "1", "source_concept": "us-gaap:NetIncomeLoss", "source_accession": "0000101829-26-000006", "source_url": "https://www.sec.gov/Archives/edgar/data/101829/000010182926000006/0000101829-26-000006-index.htm", "served_from": null, "count_date": null}]}]}
```

`GET /v1/companies/ZZZZ`: 404

```json
{"type": "about:blank", "title": "Not found", "status": 404, "detail": "no company in the universe has the ticker 'ZZZZ'", "request_id": "59865b84869b4cdc93f2c911f4b959c3"}
```

## 6. Contract and performance

- `tests/contract/openapi.json` is the schema the web app's types are generated from (W7b). A test fails when the app's schema differs;
  `make openapi` rewrites it, so a change to the contract shows in the diff.
- Schemathesis calls every public GET route with generated input on a database seeded from the fixtures (five companyfacts payloads, three
  filings). Required: no 5xx, a documented status, a body that matches its schema, problem JSON on every error.
- A hand-run script calls each endpoint 200 times on the full local database and reports p50 and p95. Anything over 50 ms at p95 gets an
  `EXPLAIN ANALYZE` and the index it needs. This is a smoke test; the load test is W8b-1. The target is TRD 10's: p95 at or under 200 ms.
  Measured on 2026-12-20: the slowest route has a p95 of 30.8 ms, so no index was added (table in the decision log).
  The load test of 2026-12-23: p95 16 ms over all routes at 50 requests a second (`launch.md` 10.1).

## 7. Acceptance

1. Every downloaded 10-K and 10-Q is `parsed`, or `failed` with a message.
2. Coverage from SQL equals the parser's own report: 388 of 392 10-Ks and 1,126 of 1,149 10-Qs for the filings measured on 2026-10-08.
3. A second run over the same filings changes no row count, and every stored text equals its slice of `visible_text`.
4. Every endpoint of section 5 answers on the running stack, and the contract tests pass.
5. `make lint` is clean, `make test` is green, and coverage is not below the baseline.

## 8. Steps

S2 schema; S3 storage; S4 pipeline; S5 backfill and cross-check; S6 foundations; S7 companies and filings; S8 financials; S9 contract;
S10 measurement; S11 documents. One commit per logical change.

## Appendix A. How it works: one request, from route to SQL to response

The request is the filing viewer asking for the second window of NVIDIA's MD&A:

```text
GET /v1/filings/0001045810-25-000023/sections/7?offset=20000&length=20000
If-None-Match: "…"
```

1. **Middleware** (`api/problems.py`, `request_id_middleware`). Takes the caller's `X-Request-ID` or makes one, binds it to every log
   line of the request, and puts it on the response.
2. **Routing** (`api/routers/filings.py`, `get_section`). FastAPI matches the path and converts the parameters. `offset` must be 0 or
   more and `length` 1 to 100,000; anything else raises `RequestValidationError`, which `handle_validation` turns into a 422 problem. No
   code of ours has run yet.
3. **Router dependencies.** `limit_public_reads` (`api/rate_limit.py`) runs the Lua script `TAKE_TOKEN` in Redis for
   `client_ip(request)`: it refills the bucket for the time that passed and takes one token, in one atomic step. If the wait is not zero
   the answer is a 429 with `Retry-After`. `cache_publicly` sets `max-age=300`, which step 6 overwrites.
4. **The session** (`api/deps.py`, `get_session`). Opens a SQLAlchemy session on the process's one engine. No connection is taken yet;
   the first query takes one from the pool, and the end of the request gives it back.
5. **Query one: everything but the text.** One row, joining `filings` (by its unique `accession_no`), `companies` (to check
   `in_universe`) and, as a left join on the unique `(filing_id, item_code)`, the section:

   ```sql
   select f.form_type, f.parser_version, f.item_statuses,
          s.id, s.section_kind, s.title, s.char_count, s.parse_method, s.parse_confidence
   from filings f
   join companies c on c.id = f.company_id
   left join filing_sections s on s.filing_id = f.id and s.item_code = '7'
   where f.accession_no = '0001045810-25-000023' and c.in_universe;
   ```

   No row: a 404, "no filing". A row without a section: a 404 whose `detail` comes from `why_no_section`, which reads `item_statuses`
   ("Item 8 only points to another part of this document").
6. **The ETag.** `strong_etag` hashes the response shape version, accession, Item, `parser_version`, offset and length. If
   `If-None-Match` has it, the answer is a 304 here, and the text was never read.
7. **Query two: the window.** Postgres cuts the text, so only the window crosses the network:

   ```sql
   select substr(s.text, 20001, 20000) from filing_sections s where s.id = …;
   ```

   SQL counts from 1 and the API from 0, hence the `+ 1`. If `offset` is past `char_count` this query is skipped.
8. **The response.** `next_offset` is `offset + length(text)`, or null when that reaches `total_chars`. `SectionWindow` validates and
   serialises the body; `Cache-Control: public, max-age=86400` and the `ETag` go with it.

`GET /v1/companies/{ticker}/financials` has the same first four steps, then `load_series` (`api/routers/financials.py`) does its work in
one query: a subquery finds each company's latest fiscal year with data for the metrics and period, the main query keeps the rows within
`years` of it, and a left join to `financial_facts` on `source_fact_ids[1]` brings the count date of a share count. `to_value` renames a
year-end balance to Q4, formats the decimals and builds the sec.gov link.

## Appendix B. Interview questions

**1. Why store sections at all? You could parse the filing when someone asks for it.**
Parsing one filing takes about 0.4 s of CPU on average and up to 4 s for a bank, and it would happen inside a request handler. Stored, a
window is a primary-key lookup. It also gives coverage as a SQL query, and W5 needs a section id for its chunks to point at. The price is
114 MB for 3,915 sections, which hold 256 million characters (Postgres compresses them).

**2. How can you parse the same filing twice without creating duplicates or leaving stale rows?**
`store_result` does everything for one filing in one transaction: delete the rows of Items that are no longer found, upsert the others on
the unique key `(filing_id, item_code)`, then set the filing's status. I ran the whole backfill a second time and compared an MD5 over
every column of all 3,915 rows, ids included: identical. It is an upsert and not delete-and-insert so that a section keeps its id, and the
chunks that will reference it stay valid.

**3. What happens when you improve the parser?**
I raise `PARSER_VERSION`. `select_pending` picks every filing whose `parser_version` is different, after the new downloads and before the
failed ones, so the nightly task works through the backlog 500 at a time without delaying tonight's filings. The ETag contains the
version, so clients that cached old text get the new text at their next check.

**4. Why a process pool, and why do the workers not write to the database?**
Parsing is pure CPU work in Python, so threads would share one core because of the GIL. Eight processes did 686 s of CPU work in 125 s.
Only the parent writes: one connection, one place that handles errors, and a worker is a pure function from bytes to a result. The pool
uses `spawn`, because forking a process that already has an event loop and open sockets copies them in a broken state.

**5. What was wrong with the old database session, and how did you find out?**
`get_session` built a SQLAlchemy engine for every request and threw it away. An engine is a connection pool, so every request paid for a
TCP connection and a password handshake and no connection was ever reused. I saw it reading the code before building on it, then measured
both versions on the same data: the median fell from 17 to 29 ms per route to 2 to 9 ms, about 15 ms saved on every request.

**6. Why cursors instead of page numbers?**
`OFFSET 5000` makes Postgres read and drop 5,000 rows, and a filing that arrives between two requests shifts every later page, so the
reader sees one row twice. The cursor holds the last row's date and id, and the next page asks for `(filing_date, id) < (date, id)`. The id
is there because many filings share a date. The test reads the list with pages of 7 and of 200 and compares them.

**7. The cursor is only base64. Can a user tamper with it?**
Yes, and it does not matter: it holds a public sort key and an id, so a forged one can only start the list somewhere else. What matters is
that a bad one cannot cause an error, so `decode_cursor` checks the alphabet, the shape, the types and the bigint range, and answers 400.
I would sign it if it ever carried something the user must not choose, such as a filter on their own account.

**8. How does the rate limiter work, and what if Redis goes down?**
A token bucket per address: 120 tokens, refilled at two a second. It is a Lua script because read, compute and write must be one step; a
test fires 20 requests at once at a bucket of 5 and exactly 5 pass. Redis supplies the clock, so API processes cannot disagree. If Redis is
down, requests go through and it is logged: the data is in Postgres, and refusing everyone would turn a lost cache into an outage.

**9. Why are the financial values strings?**
The column is `numeric(30,6)` and JSON has only one number type, which JavaScript reads as a 64-bit float with about 15 significant
digits. A string keeps the exact filed value, and the client chooses how to round for display. I format with `format(value, "f")`, because
`Decimal.normalize()` rounds to 28 digits and can write `1E+9`.

**10. A balance sheet has no fourth quarter. What does the quarterly series show?**
A flow such as revenue has a Q4 of its own (reported, or the year minus nine months). A balance is an instant, and the one at the end of Q4
is the year-end balance, which is stored once, as `FY`. The API serves that row as Q4 and says so in `served_from: "FY"`, instead of
storing the same number twice and having to keep the two equal.

**11. How do you know the API does what its documentation says?**
Schemathesis reads the OpenAPI schema and generates requests, valid and invalid, for every public route, on a database seeded from real
fixtures. Every answer must have a documented status, match its schema, and never be a 5xx. On its first run it found that `?to=0` was
accepted as a date, because Pydantic reads a number as a Unix time. The schema is also committed, and a test fails if the code drifts from it.

**12. A section can be 962,324 characters long. What stops that from hurting you?**
The window is cut by Postgres with `substr`, so the API only ever holds the part it returns, at most 100,000 characters. `total_chars`
comes from the `char_count` column, which a CHECK constraint ties to `length(text)`, so the text is not read to count it. Postgres still has
to decompress the stored value up to the end of the window, so a window near the end of the longest section costs more: a median of 4.9 ms at character 900,000, against 3.2 ms for the first window of an ordinary Item 7.
