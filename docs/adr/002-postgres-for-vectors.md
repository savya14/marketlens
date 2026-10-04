# ADR-002: One PostgreSQL with pgvector and TimescaleDB

- **Status:** Accepted
- **Date:** 2026-10-02
- **Deciders:** Savya

## Context

MarketLens stores three kinds of data:

1. **Relational:** companies, filings, sections, financial facts, users, watchlists, alerts, job runs.
2. **Time series:** daily prices, indicators and news sentiment for 50 companies.
3. **Vectors:** chunk embeddings for retrieval. The TRD estimates about 180,000 chunks at 384 dimensions, roughly 280 MB of vectors.

Retrieval is filter-heavy: almost every search is limited by company, fiscal year, form type and Item, and results are joined back to filing metadata for citations. Hybrid search also needs full-text search alongside vectors. Everything runs on one small VM, operated by one person.

## Options considered

| Option | Strengths | Why not chosen |
| --- | --- | --- |
| **PostgreSQL + pgvector + TimescaleDB** (chosen) | One system for all three data types; filters, joins and full-text in SQL; one backup, one migration tool | — |
| **PostgreSQL + a dedicated vector database** (Qdrant, Pinecone, Chroma) | Built for vectors; scales out across machines for very large collections; managed options | A second system to run, back up and keep in sync. Filtering by filing metadata means duplicating it or joining across systems. Not needed at about 180,000 vectors |
| **PostgreSQL + a separate time-series database** (InfluxDB) | Purpose-built for time series | Daily bars for 50 companies is small. TimescaleDB gives hypertables and continuous aggregates inside Postgres |

## Decision

Use one PostgreSQL 16 database with the pgvector and TimescaleDB extensions, via the `timescale/timescaledb-ha` image pinned by digest.

- **Vectors:** stored in the `chunks` table with an HNSW index (cosine distance). pgvector must be 0.8 or later for iterative index scans, which keep filtered searches from returning fewer than k results.
- **Full-text:** a generated `tsvector` column with a GIN index in the same table, so dense and sparse search run against the same rows with the same filters.
- **Time series:** prices and indicators as hypertables; daily sentiment as a continuous aggregate.
- **Image variant:** the `-ha` image, not `-oss`, because continuous aggregates are not in the open-source-only build.

## Consequences

**What this makes possible**
- **Consistency.** A filing's status and its chunks change in one transaction, so the index never points at half-processed filings.
- **Simple filtered retrieval.** Metadata filters and joins are ordinary SQL. Filter columns are copied onto `chunks`, so search needs no joins at all.
- **One of everything to operate:** one connection pool, one Alembic migration history, one backup and restore, one container.
- **Lower cost** on a single VM.

**What it costs**
- **Filtered vector search needs care.** HNSW with strict filters can return too few results. Mitigated with iterative scans, tuning `ef_search`, and explicit tests for narrow filters.
- **Postgres full-text is not BM25.** `ts_rank_cd` ranks differently from BM25, so sparse retrieval may be weaker than in a search engine. Measured in ablation A1.
- **Index builds compete for memory.** Building HNSW on a small VM is slow. Mitigated by embedding and indexing locally, then restoring the database to the server.
- **A large image.** The `-ha` image is about 2 GB, which slows the first pull (CI showed this was acceptable: the full test job took 46 seconds).
- **Licence.** TimescaleDB's community features use the Timescale License, which allows this use but not offering TimescaleDB itself as a hosted database service.

## Evidence

- **Verified:** pgvector 0.8.6 and TimescaleDB 2.30.2 on PostgreSQL 16.15, running natively on arm64. The migration test `test_pgvector_is_0_8_or_later_after_upgrade` passes locally and in GitHub Actions. A persistence test confirmed the data volume survives a restart.
- **Not yet verified:** the `chunks` table, the HNSW index, filtered-search recall, query latency and all size figures. The 180,000-vector, 280 MB and under-3 GB numbers are TRD estimates, to be replaced with measurements after Week 5.

## Revisit when

- The collection grows past about 10 million vectors.
- Vector search p95 latency stays above 100 ms at target load after index tuning.
- Filtered retrieval cannot reach recall@5 of 0.85 because of index limitations rather than chunking or embedding quality.
- The system needs to run across more than one database machine.
