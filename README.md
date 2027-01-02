# MarketLens

[![CI](https://github.com/savya14/marketlens/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/savya14/marketlens/actions/workflows/ci.yml)
[![Latest release](https://img.shields.io/github/v/release/savya14/marketlens)](https://github.com/savya14/marketlens/releases/latest)
[![License: MIT](https://img.shields.io/github/license/savya14/marketlens)](LICENSE)

**Financial figures and reports of 50 large US companies, taken from their SEC filings. Every value shows the filing it comes from.**

[**Open the live site**](https://savya14.github.io/marketlens/) · [Watch the video](https://youtu.be/euL-kfdBa3o) · [Install it](#install) · [How it works](#how-it-works) · [The API](#the-api) · [Numbers](#numbers) · [Known limits](#known-limits)

[![The home page: "See the filing behind every number", the install command, and NVIDIA's figures in the app](docs/images/home.jpg)](https://savya14.github.io/marketlens/)

MarketLens downloads 10-K and 10-Q filings from the SEC, splits them into their sections, and turns the SEC's raw financial data into 18 standard metrics. You can look up a company, compare several, and read the reports themselves.

**Built with** Python 3.12, FastAPI, Celery, Redis, PostgreSQL 16, SQLAlchemy, Next.js, TypeScript, Caddy, Docker Compose and GitHub Actions.

> For research and portfolio use only. MarketLens gives no investment advice.

## The problem

Finance sites show you a number, but often not where it came from. Checking it means searching a long SEC filing yourself. Companies also report the same figure under different names, and the filings often give no separate value for the fourth quarter.

<p align="center">
  <a href="https://youtu.be/euL-kfdBa3o"><img src="docs/images/video.jpg" width="640" alt="Watch the video on YouTube: Where's Q4? NVIDIA's first three quarters of fiscal 2026 have a number, the fourth has none"></a>
</p>

<p align="center">
  <a href="https://youtu.be/euL-kfdBa3o">Watch the video on YouTube</a> (2 min 40 s)<br>
  NVIDIA's fourth quarter is missing from the SEC's data, and MarketLens works it out.
</p>

## What makes it different

- **Every number has a source.** Point at a value to see its filing.
- **Calculated values are marked.** A quarter worked out from longer periods never looks like a reported one.
- **No AI-made numbers.** All figures come from the SEC's own data, through fixed rules.
- **Doubtful values are left out.** If the rules find that a calculation cannot be trusted, the app shows nothing instead of a guess.

## Install

You need macOS or Linux with [Docker](https://docs.docker.com/get-docker/) running, about 2 GB of memory for Docker and 7 GB of free disk space.

```bash
curl -fsSL https://github.com/savya14/marketlens/releases/latest/download/install.sh | bash
```

Then open <http://localhost:8080>. The data of all 50 companies is included. The app can also fetch new filings by itself: for that, the installer asks for a contact email address, because the SEC wants one with every request. You can leave it empty.

The same command updates an installed app and keeps its data. If you installed it before `v0.2.2`, the [release notes](https://github.com/savya14/marketlens/releases/tag/v0.2.2) say how to get the corrected values.

## How it works

```mermaid
flowchart LR
    SEC[SEC EDGAR] --> IO["worker-io<br/>find and download filings,<br/>load financial data"]
    IO --> FILES[(Filing documents)]
    FILES --> CPU["worker-cpu<br/>split filings into sections"]
    IO --> PG[(PostgreSQL)]
    CPU --> PG
    PG --> API["FastAPI<br/>read API"]
    API --> WEB["Next.js<br/>pages"]
    API --> CADDY[Caddy]
    WEB --> CADDY
    CADDY --> USER([Browser])
    REDIS[(Redis<br/>queues, locks, rate limits)] -.- IO
    REDIS -.- CPU
    REDIS -.- API
```

Each part links to its code.

| Part | How it is built | Why |
|---|---|---|
| [**SEC client**](src/marketlens/ingestion/edgar_client.py) | One token bucket in Redis, shared by all workers: 8 requests a second. Failed requests are tried again with growing waits. A 403 stops all SEC requests for an hour. | The SEC allows 10 requests a second and can block a client that ignores this. |
| [**Background jobs**](src/marketlens/workers/tasks.py) | Celery with two queues, one for network work and one for parsing. Tasks are acknowledged after they finish, protected by a lock, and recorded in a table. | This work is too slow for a web request and can fail halfway. Tasks are designed so that running one again does no harm. |
| [**Filing parser**](src/marketlens/ingestion/parsers/items.py) | Finds sections such as Risk Factors by their headings, then by their titles and the filing's own index. | Filings have no common format. |
| [**Financial data**](src/marketlens/ingestion/metrics.py) | One source per metric and company. Missing quarters are calculated from longer periods and marked as calculated. Stock splits are adjusted. | Companies report the same thing in different ways. |
| [**Read API**](src/marketlens/api) | FastAPI with nine public routes, cursor pagination, ETags for section text, a rate limit for each address, and an OpenAPI schema that the tests check. | The web app uses the same API as everybody else. |
| [**Website**](web) | Next.js and TypeScript. The API types are generated from the OpenAPI schema. | A changed API breaks the build and not the page. |
| [**CI**](.github/workflows/ci.yml) | Every pull request runs the linters, the type checks and the tests, and installs the app with its real installer. | Nothing reaches `main` untested. |
| [**Releases**](.github/workflows/release-check.yml) | A version tag runs CI again and builds images for Intel and ARM. The release is then installed on a clean Linux machine before it becomes the latest one. | An installed app cannot be taken back, so it is tested the way a user gets it. |

The live site is a static copy of the app. [A daily workflow](.github/workflows/showcase.yml) gets new filings, builds the site again and publishes it.

## The API

The website reads its data from this API, and you can use it too. With the app installed, ask for NVIDIA's revenue by quarter:

```bash
curl "http://localhost:8080/v1/companies/NVDA/financials?metrics=revenue&period=quarterly"
```

Two of the values in the answer, with their most important fields:

```json
[
  {
    "fiscal_year": 2026,
    "fiscal_period": "Q3",
    "value": "57006000000",
    "derivation": "reported",
    "source_concept": "us-gaap:Revenues",
    "source_accession": "0001045810-25-000230",
    "source_url": "https://www.sec.gov/Archives/edgar/data/1045810/000104581025000230/0001045810-25-000230-index.htm"
  },
  {
    "fiscal_year": 2026,
    "fiscal_period": "Q4",
    "value": "68127000000",
    "derivation": "fy_minus_9m",
    "source_concept": "us-gaap:Revenues",
    "source_accession": "0001045810-26-000021",
    "source_url": "https://www.sec.gov/Archives/edgar/data/1045810/000104581026000021/0001045810-26-000021-index.htm"
  }
]
```

The third quarter is a reported value. The SEC data has no separate value for the fourth quarter, so MarketLens takes the year minus the first nine months and says so: `fy_minus_9m`. The [API spec](docs/specs/read-api.md) lists all routes.

## Numbers

| What | Result | What it means |
|---|---|---|
| Companies | 50 | Large US companies from 11 sectors |
| 10-K and 10-Q filings | 1,593, split into 3,915 stored sections | You can open one part, such as Risk Factors, without the whole report |
| Financial facts from the SEC | 721,276, turned into 26,347 metric values | Many raw facts become 18 metrics that can be compared |
| Filings where the parser found the expected sections | 99.0% of 10-Ks and 98.0% of 10-Qs | Filings have no common format, and the parser still finds its way |
| Response time at 50 requests a second (p95) | 16 ms for the API, 22 ms for the pages | 95 of 100 requests were answered within this time |
| Tests | 2,711 Python tests, 430 web unit tests and 105 browser tests | All run before every change to `main`, except the 71 browser tests of the live site |

- The data counts are those of the database that comes with `v0.2.2`.
- The parser was measured on all 1,593 filings. The result says that a section was found, not that its text is complete.
- The response times come from a [load test](docs/specs/launch.md#101-result) on one MacBook Air M4. The load generator ran on the same machine, and the rate limits were raised for it.

## Known limits

- **50 companies**, not the whole market.
- **Some quarters do not add up to their year.** This is so for 6 of 2,506 yearly values, five of General Electric and one of Morgan Stanley. The company restated the year and did not publish its quarters again. The app shows both as filed, with a note.
- **Some values are missing.** Visa's data gives one quarter's dividend per share for the whole of fiscal 2021, so that year is left out. Some companies lack a metric, such as gross profit.
- **Some sections are incomplete.** Management's discussion ends too early in Deere's 10-Ks from fiscal 2022 on, and is missing in JPMorgan's 10-Qs.
- **A killed task is not repeated at once.** If one task's process dies while its worker keeps running, its lock stays until it expires or the worker restarts.
- **The shared SEC limit** has not been tested against the live SEC with several worker processes at full speed.
- **No accounts and no hosted server.** The app runs on your own computer, and other computers cannot reach it.

Search inside filings, answers with citations and tracking of changed risk factors were planned at first. They are not built.

## Run from source

You need Docker and [uv](https://docs.astral.sh/uv/).

```bash
git clone https://github.com/savya14/marketlens.git
cd marketlens
cp .env.example .env   # the placeholder passwords are fine on your own computer
make up                # PostgreSQL, Redis, the API, the website and two workers
make migrate           # the database schema
```

The website is at <http://localhost:3000> and the API documentation at <http://localhost:8000/docs>. The database is empty at first.

<details>
<summary><b>Fill the database from the SEC</b></summary>

Set your contact address in `SEC_USER_AGENT` in `.env`, then run:

```bash
make up                                     # again, so the worker gets your address
make sync-companies                         # the 50 companies
make discover-filings                       # the list of their filings
make download-filings ARGS="--limit 20"     # the first 20 documents
make parse-sections                         # split them into sections
make run-task TASK=refresh_company_facts KWARGS='{"full": true}'   # the financial figures
```

</details>

`make down` stops everything and keeps the data.

```bash
make test   # needs Docker: the tests start their own PostgreSQL
make lint   # ruff and mypy --strict
```

## Design decisions

| Decision | Reason in short |
|---|---|
| [A custom SEC client](docs/adr/008-own-edgar-client.md) | Full control over the request limit, retries and the file cache |
| [A custom filing parser](docs/adr/013-own-item-parser.md) | Every section keeps its exact position in the filing's text, and no 22 extra packages are needed |
| [Next.js for the website](docs/adr/014-nextjs-frontend.md) | It talks only to the public API |
| [One PostgreSQL for everything](docs/adr/002-postgres-for-vectors.md) | One system to run, back up and migrate |

The details are in the specs for the [SEC client](docs/specs/edgar-client.md), the [parser](docs/specs/item-parser.md), the [financial data](docs/specs/xbrl-facts.md), the [API](docs/specs/read-api.md) and the [releases](docs/specs/launch.md).

Some comments and specs name a PRD, a TRD, a STATUS file or a decision log: working notes that are not in the repository.

## License

[MIT](LICENSE). The company logos belong to their owners.
