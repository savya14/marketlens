# ADR-001: US equities via SEC EDGAR

- **Status:** Accepted
- **Date:** 2026-10-01
- **Deciders:** Savya

## Context

MarketLens is a portfolio project. Its value is in retrieval over company disclosures, answers that can be checked against a source, and evaluation with real numbers. That needs a market whose data is:

1. **Free and legally accessible** for a solo, non-commercial project.
2. **Structured text**, so filings can be split into known sections and cited precisely.
3. **Structured financials**, so numeric answers can be checked against an authoritative value instead of trusted from an LLM.

The project is Python-only, built by one person over about 18 working weeks.

## Options considered

| Option | Text data | Financial data | Main problem |
| --- | --- | --- | --- |
| **NSE/BSE (India)** | Annual reports and announcements as scattered PDFs with no consistent structure | Prices via broker APIs (for example Angel One SmartAPI) | NSE blocks scraping; showing exchange data publicly needs a redistribution licence; paid recommendations would fall under SEBI's research analyst rules |
| **Forex** | None: currencies have no filings | Easy to get | Removes the NLP and retrieval work, which is the point of the project; retail forex is also restricted for Indian residents |
| **US equities via SEC EDGAR** (chosen) | Every 10-K, 10-Q and 8-K as HTML, with standard Item numbering | XBRL company facts as JSON, per company | Filing HTML is inconsistent; requires following SEC fair-access rules |

## Decision

Cover US large-cap equities using SEC EDGAR: the `submissions` API for filing lists, the Archives for filing documents, and the `companyfacts` API for XBRL financials. Access follows SEC fair-access rules: a descriptive User-Agent with a contact email, and a shared rate limiter set to 8 requests per second, below the SEC's limit of 10.

## Consequences

**What this makes possible**
- **Section-aware retrieval and citations.** 10-Ks share a standard Item structure (1A Risk Factors, 7 MD&A), so chunks can be filtered by section and cited exactly.
- **Checkable numbers.** XBRL values give each numeric question an authoritative answer. That turns numeric accuracy into a real metric and makes the "LLM reads text vs facts tool" comparison (ablation A6) possible.
- **Risk-factor change detection.** Consecutive 10-Ks have comparable Item 1A sections, which is what the year-over-year diff needs.
- **No data cost** for any part of the filing pipeline.

**What it costs**
- **Messy HTML.** Item headings vary by company and year, so the parser needs fallbacks and a measured coverage rate (target: Items 1A and 7 found in 95% of 10-Ks).
- **Inconsistent XBRL concepts.** The same metric (revenue) appears under different us-gaap concepts across companies, which needs a concept-mapping file.
- **Unofficial price data.** Prices come from yfinance, which can break without notice, so it sits behind a provider interface.
- **A less familiar market.** US companies and fiscal calendars are less familiar to me than Indian ones, so fiscal-period handling must be tested rather than assumed.

## Evidence

- **Verified:** nothing yet. As of this ADR, no filing has been downloaded. The decision rests on the SEC's published API documentation and fair-access policy, not on a working pipeline.
- **To verify in Week 2–3:** every ticker in `config/universe.yaml` resolves to a CIK through the SEC ticker map, and the Item parser reaches 95% coverage.

## Revisit when

- The SEC changes its access rules or rate limits in a way that blocks the pipeline.
- Indian company filings become available in a structured, machine-readable form that is free to use (for example, XBRL filings becoming openly accessible), which would make an India version feasible.
