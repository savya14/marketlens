# MarketLens

MarketLens is a research assistant for US equities built on SEC filings. It is being built to answer questions about a company with citations to the exact filing, section and passage, to take financial figures from SEC XBRL data rather than from an LLM, to detect new, removed and modified risk factors between consecutive 10-Ks, and to track price and news signals for a watchlist. It is in early development. Built so far: the local stack (Postgres with pgvector and TimescaleDB, Redis, the API, Celery workers); EDGAR ingestion for a 50-company universe (1,541 10-K and 10-Q filings); an Item parser that splits filings into sections (99.0% of 10-Ks, 98.0% of 10-Qs); SEC XBRL financial facts resolved into 18 standard metrics; and a public read API for companies, filings, the text of their sections, and financials with their sources. Next: the public data site (company pages, a financials table and a filing viewer), then chunks, embeddings and search. Not built yet: question answering with citations, risk-factor change detection and watchlists.

> Research and portfolio use only. MarketLens gives no investment advice.

## Run locally

Requires [Docker](https://docs.docker.com/get-docker/) (with Compose) and [uv](https://docs.astral.sh/uv/).

```bash
cp .env.example .env   # the placeholder passwords are fine for a local stack
make up                # builds and starts Postgres, Redis, the API and two workers
make migrate           # creates the database schema
curl localhost:8000/health
```

To fetch filings, set a real contact address in `SEC_USER_AGENT` (SEC requires one), then:

```bash
make sync-companies     # the 50 companies in config/universe.yaml
make discover-filings
make download-filings ARGS="--limit 20"
make parse-sections     # split the downloaded filings into their Items
curl 'localhost:8000/v1/filings?limit=5'
```

The read API is documented at `localhost:8000/docs` and in [its spec](docs/specs/read-api.md).

`make down` stops the stack; the data stays in Docker volumes.

## Tests

```bash
make test   # needs Docker: the integration tests start a throwaway Postgres
make lint
```

## Docs

- [Product requirements (PRD)](docs/PRD.md)
- [Technical requirements (TRD)](docs/TRD.md)
