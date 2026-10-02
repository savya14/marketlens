<!-- DRAFT: written from the TRD, PRD and decision log. Rewrite in your own words, then delete this comment. -->

# ADR-001: US equities through SEC EDGAR

- **Status:** Accepted
- **Date:** 2026-10-01
- **Related:** [PRD](../PRD.md) (non-goals, section 7), [TRD](../TRD.md) (sections 3 and 4), [decision log](../decision-log.md)

## Context

MarketLens answers questions from company filings, shows which filing, section and passage each answer came from, and publishes its own accuracy numbers. Building and measuring that needs free, structured filing text and structured financial data, plus enough consistency across companies to write a parser and an evaluation set.

## Decision

Cover US large-cap companies using SEC EDGAR: 10-K, 10-Q and 8-K filings, and XBRL company facts. All of it is free and needs no API key. The v1 universe is 50 S&P 500 companies.

## Alternatives considered

- **NSE and BSE (Indian markets).** No free, structured filing text, and scraping NSE is blocked (decision log, 2026-10-01). Indian markets are an explicit v1 non-goal in the PRD.
- **Forex.** Currency pairs have no company filings, so there is no text to retrieve, cite or compare and no NLP work to show.

## Consequences

Good:

- Financial figures can come from XBRL structured data, not from a model reading text. The TRD plans a separate ADR for that routing (ADR-003, not written yet).
- 10-Ks follow a standard layout of Items, so sections can be located, chunked and cited.
- The evaluation set can be built from XBRL facts with known answers (TRD section 9).

Costs:

- US companies only.
- SEC fair access shapes the ingestion design: the limit is 10 requests per second for us as a whole, not per worker, and every request must carry a User-Agent that declares who is calling. The TRD answers this with one shared rate limiter set to 8 requests per second and a disk cache for downloaded filings (TRD section 4).
- Filing HTML is inconsistent, so the Item parser is real work. The PRD targets Items 1A and 7 extracted from at least 95% of 10-Ks.
- XBRL concepts vary by company and year, so a concept map resolves each metric (TRD section 3).

## Evidence

Verified in this repository: the 50-company universe, sector-balanced across all 11 GICS sectors, with its selection rules ([decision log, 2026-10-03](../decision-log.md); `config/universe.yaml`).

Not built yet: the EDGAR client (Week 2), the Item parser and XBRL ingestion (Week 3). Nothing has been downloaded from EDGAR so far, so this decision currently rests on the SEC's published access rules and data formats (PRD section 7), not on a working pipeline.

## Revisit when

A free, structured source of Indian company filings exists, or after v1.0 if coverage is extended beyond the US.
