<!-- DRAFT: written from the TRD, PRD and decision log. Rewrite in your own words, then delete this comment. -->

# ADR-002: One Postgres with pgvector and TimescaleDB

- **Status:** Accepted
- **Date:** 2026-10-02
- **Related:** [TRD](../TRD.md) (sections 3, 4, 5, 10 and 11), [PRD](../PRD.md) (guiding principles), [decision log](../decision-log.md)

## Context

The system stores four kinds of data: relational records (companies, filings, sections), time series (daily prices and indicators), vectors (embeddings of filing chunks and risk factors) and text for full-text search. Some writes must be atomic. For example, domain events go into an outbox table in the same transaction as the data that caused them (TRD section 4), so an event cannot be lost between "data saved" and "alert sent".

The TRD estimates about 180,000 chunks (300 company-years at roughly 600 chunks each), about 280 MB of vectors before the index, and a whole database under 3 GB. These are estimates to be replaced with real numbers after v0.1.

## Decision

Use one PostgreSQL 16 database with:

- **pgvector** for embeddings (HNSW index, cosine distance);
- **TimescaleDB** for time series (hypertables for prices and indicators, and a continuous aggregate for `sentiment_daily`);
- **built-in full-text search** (`tsvector`) for the keyword half of hybrid retrieval.

Locally and in CI the database runs from `timescale/timescaledb-ha:pg16.15-ts2.30.2`, pinned by digest.

## Alternatives considered

- **A dedicated vector database (Qdrant or Chroma) plus a separate time-series store.** Rejected because:
  - 180,000 vectors is a small volume, and the PRD says no service is added without a measured reason.
  - Vectors and their metadata would live in different systems, so there is no transactional join between them and they have to be kept consistent by hand.
  - It means two more stores to run, back up and restore.
- **The `-oss` build of the TimescaleDB image.** Rejected because it lacks continuous aggregates, which `sentiment_daily` needs (decision log, 2026-10-02).

## Consequences

Good:

- One backup: a nightly `pg_dump` covers everything (TRD section 10).
- Filter columns (company, fiscal year, form, Item) are copied onto each chunk row, so a filtered vector search needs no join (TRD section 3).
- Tests run against a real Postgres from the same image, not a mock.
- The whole stack starts with one `docker compose` command.

Costs and risks:

- Metadata filters combined with an HNSW index can return fewer than k results. The TRD mitigates this with pgvector's iterative index scans, which need version 0.8 or later, and requires filtered queries to be tested explicitly.
- Postgres, the reranker and FinBERT are the memory users on the single VM (TRD section 11), so vector queries and the index compete with everything else for RAM.
- A dedicated vector database may offer vector-specific tooling that Postgres does not. Here hybrid search is built in application code, with reciprocal rank fusion over the dense and full-text results (TRD section 5).
- The pgvector and TimescaleDB versions are tied to one image. pgvector's version is not part of the image tag (the image installs it from the Postgres package repository), so the digest pin and the version test below are what protect us.

## Evidence

Verified in this repository:

- The image is `timescale/timescaledb-ha:pg16.15-ts2.30.2`, pinned by digest, with pgvector 0.8.6 and TimescaleDB 2.30.2, and it runs natively on arm64 ([decision log, 2026-10-02](../decision-log.md)).
- Migration `0001` installs the `vector` extension, and a permanent test (`test_pgvector_is_0_8_or_later_after_upgrade`) asserts the version is 0.8 or later. It passes on a Mac and in CI on a GitHub-hosted Linux runner.

Not verified yet: the `chunks` table, the HNSW index, filtered-search recall, the hypertables, and every performance and size figure above. Those arrive in Weeks 4 and 12.

## Revisit when

- The data approaches about 10 million vectors (the TRD's trigger).
- Filtered-search tests fail even with iterative index scans.
- The retrieval latency budget cannot be met with Postgres alone.
