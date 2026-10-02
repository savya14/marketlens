# MarketLens

MarketLens is a research assistant for US equities built on SEC filings. It is being built to answer questions about a company with citations to the exact filing, section and passage, to take financial figures from SEC XBRL data rather than from an LLM, to detect new, removed and modified risk factors between consecutive 10-Ks, and to track price and news signals for a watchlist. It is in early development: so far only the foundations exist (the local stack, the database schema and an API health endpoint), and no filings are ingested yet.

> Research and portfolio use only. MarketLens gives no investment advice.

## Run locally

Requires [Docker](https://docs.docker.com/get-docker/) (with Compose) and [uv](https://docs.astral.sh/uv/).

```bash
cp .env.example .env   # the placeholder passwords are fine for a local stack
make up                # builds and starts Postgres, Redis and the API
make migrate           # creates the database schema
curl localhost:8000/health
```

`make down` stops the stack; the data stays in Docker volumes.

## Tests

```bash
make test   # needs Docker: the integration tests start a throwaway Postgres
make lint
```

## Docs

- [Product requirements (PRD)](docs/PRD.md)
- [Technical requirements (TRD)](docs/TRD.md)
