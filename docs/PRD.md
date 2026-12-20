# MarketLens — Product Requirements Document (PRD)

| | |
| --- | --- |
| **Project** | MarketLens — research assistant for US equities built on SEC filings |
| **Document** | Product Requirements Document (PRD) |
| **Version** | 1.0 (first complete draft) |
| **Date** | 2 October 2026 |
| **Author** | Savya |
| **Companion** | [Technical Requirements Document](TRD.md) |

> Research and portfolio use only. MarketLens gives no investment advice.

## Contents

- [1. Overview](#1-overview)
- [2. Goals, non-goals and principles](#2-goals-non-goals-and-principles)
- [3. Users, personas and user stories](#3-users-personas-and-user-stories)
- [4. Feature requirements](#4-feature-requirements)
- [5. Key user flows and screens](#5-key-user-flows-and-screens)
- [6. Success metrics](#6-success-metrics)
- [7. Data sources, constraints and compliance](#7-data-sources-constraints-and-compliance)
- [8. Risks, release plan and open questions](#8-risks-release-plan-and-open-questions)

## 1. Overview

MarketLens is a Python-built research assistant for US equities. It answers questions from SEC filings with citations, detects what changed between filings, and tracks price and news signals for a watchlist. It is a portfolio project first: every feature exists to demonstrate a skill with a measurable result.

### Problem

Annual and quarterly reports are long, and the useful signal is buried: a new risk factor, a shift in management's tone, a number that moved. Most AI stock tools summarize with an LLM but rarely show where an answer came from or how often it is right. MarketLens makes every answer traceable to a filing section, and publishes its own accuracy numbers.

### What MarketLens does

- **Filing Q&A:** ask a question about a company and get an answer that cites the exact filing, section and passage.
- **Grounded numbers:** financial figures come from SEC XBRL structured data, not from an LLM reading text.
- **Change detection:** new, removed and modified risk factors between consecutive 10-Ks, with diffs.
- **Watchlist:** a free account keeps a list of companies and shows their latest filings and risk-factor changes. Alerts come after v1.0.
- **Market signals** (after v1.0): daily prices, a technical screener, news sentiment (FinBERT) and anomaly flags.
- **Agent access:** an MCP server so Claude or other agents can query MarketLens as a tool.

### Portfolio goals

| Skill to demonstrate | Where it shows up                          | Evidence the project produces                        |
|----------------------|--------------------------------------------|------------------------------------------------------|
| Retrieval and RAG    | Hybrid search, reranking, metadata filters | Ablation table: recall@5 and MRR per retrieval setup |
| Evaluation rigor     | Golden question set, CI eval gate          | Versioned eval reports per commit                    |
| Model training       | Fine-tuned risk-factor classifier          | Macro-F1 against zero-shot and TF-IDF baselines      |
| Backend engineering  | FastAPI, Celery pipelines, idempotent jobs | Load-test results before and after fixes             |
| Data engineering     | EDGAR and XBRL ingestion, TimescaleDB      | Parser coverage, ingestion throughput                |
| MLOps                | MLflow, model versioning, Docker, CI/CD    | Reproducible training and eval runs                  |
| Agent tooling        | MCP server over the API                    | Recorded demo of an agent using it                   |

### Scope summary

Version 1 covers 50 US large-cap companies with filings from fiscal 2020 onward. The backend, pipelines and ML are written in Python; the public web UI is Next.js with TypeScript (ADR-014). The project is not a commercial product and gives no investment advice.

## 2. Goals, non-goals and principles

Version 1 succeeds if it answers filing questions accurately with citations, detects risk-factor changes reliably, and runs end to end from one command, with numbers to prove each.

### Goals

| ID  | Goal                                        | Target                                                                            |
|-----|---------------------------------------------|-----------------------------------------------------------------------------------|
| G1  | Accurate, cited answers to filing questions | Retrieval recall@5 ≥ 0.85; numeric answers ≥ 95% correct on XBRL-backed questions |
| G2  | Reliable risk-factor change detection       | Precision ≥ 0.85 and recall ≥ 0.80 on a hand-labeled set                          |
| G3  | A working, deployed system                  | `docker compose up` brings up every service; public demo URL                      |
| G4  | Interview-ready evidence                    | Ablation tables, load-test results and a decision log in the repo                 |
| G5  | Close the model-training gap                | One fine-tuned model that beats its baselines on macro-F1                         |

### Non-goals

- **No buy/sell calls.** No recommendations, price targets or "verdicts". MarketLens shows evidence; the user decides.
- **No trading.** No order placement or brokerage integration.
- **No real-time data.** Daily price bars only; no intraday or tick data.
- **No Indian markets in v1.** US filings give free, structured text data (see ADR-001).
- **No monetization.** No payments, subscriptions or pricing tiers. The site is free; sign-up exists only for the watchlist, and there is no paid tier.
- **No full-market coverage.** 50 companies prove the system; scale is tested with load tests, not data volume.
- **No fine-tuning of the answer-generating LLM.** Training effort goes into the classifier.

### Guiding principles

1. **Evidence over impressions.** Every answer cites its source. Every model has a baseline.
2. **Measure before adding.** No queue, cache or service is added without a measured reason.
3. **Idempotent pipelines.** Rerunning any job leaves the database in the same state.
4. **Swappable boundaries.** Data providers and LLM providers sit behind interfaces.
5. **Own the hard parts.** Write the EDGAR client, section parser, retrieval and diff logic yourself. Use libraries for plumbing.
6. **Write down decisions.** Every non-obvious choice gets an ADR or a decision-log entry, including what was rejected.

## 3. Users, personas and user stories

The primary user is a self-directed investor who wants filing-level insight without reading whole filings. The secondary audience is the interviewer reviewing the project, and the product is designed for both.

### Personas

| Persona                          | Who they are                                     | What they need                                                       | What frustrates them today                             |
|----------------------------------|--------------------------------------------------|----------------------------------------------------------------------|--------------------------------------------------------|
| Self-directed investor (primary) | Holds a handful of US stocks, checks them weekly | What changed in a company and why it matters, with proof             | Filings are too long; AI summaries can't be verified   |
| Finance or CS student            | Learning to analyse companies                    | Answers that point into the source so they can learn to read filings | Generic tools hide the source text                     |
| Agent developer                  | Uses Claude Desktop, Claude Code or similar      | Company research as a tool their agent can call                      | Has to paste data into chats by hand                   |
| Project reviewer (interviewer)   | Has 2–5 minutes with the repo                    | Architecture, results and decisions at a glance                      | Projects with no numbers and no explanation of choices |
| Operator (you)                   | Runs the system                                  | Trigger ingestion, see job status, debug failures                    | Silent pipeline failures                               |

### User stories

| ID    | As a…           | I want to…                                                                           | So that…                                      | Priority |
|-------|-----------------|--------------------------------------------------------------------------------------|-----------------------------------------------|----------|
| US-01 | Investor        | Ask "What are Apple's main supply-chain risks?" and get a cited answer               | I can trust and verify it                     | P0       |
| US-02 | Investor        | Ask "What was Microsoft's revenue in fiscal 2024?" and get the exact reported figure | Numbers are never hallucinated                | P0       |
| US-03 | Investor        | See which risk factors are new, removed or changed versus last year                  | I spot what management started worrying about | P0       |
| US-04 | Student         | Click a citation and read the passage in its section                                 | I can check the context myself                | P0       |
| US-05 | Investor        | Be told clearly when the filings don't answer my question                            | I don't get a confident made-up answer        | P0       |
| US-06 | Reviewer        | Read the README's architecture, eval results and decisions in two minutes            | I can judge the engineering quickly           | P0       |
| US-07 | Operator        | Trigger ingestion for new tickers and watch job status                               | I can add coverage and debug failures         | P0       |
| US-08 | Investor        | Compare a metric across companies and years                                          | I can benchmark peers                         | P1       |
| US-09 | Investor        | See a daily price chart with indicators                                              | I see price context next to filing events     | P1       |
| US-10 | Investor        | Run a screen such as "RSI below 30 and price above the 200-day average"              | I can find setups quickly                     | P1       |
| US-11 | Investor        | See a news-sentiment trend for a company                                             | I notice shifts in coverage                   | P1       |
| US-12 | Investor        | Add companies to a watchlist and get alerts on filings, risk changes and anomalies   | I don't have to check manually                | P1       |
| US-13 | Agent developer | Connect my agent to MarketLens through MCP                                           | My agent can research my watchlist            | P2       |

## 4. Feature requirements

Twelve feature areas, prioritized P0 (must ship in v1), P1 (should ship) and P2 (only after everything else works). Each area lists its requirements and the acceptance criteria that mark it done.

| ID  | Feature area                              | Priority | Depends on |
|-----|-------------------------------------------|----------|------------|
| F1  | Company universe and filing ingestion     | P0       | —          |
| F2  | Filing Q&A with citations                 | P0       | F1         |
| F3  | Risk-factor change detection              | P0       | F1         |
| F4  | Financials view from XBRL                 | P1       | F1         |
| F5  | Market data and technical screener        | P1       | —          |
| F6  | News sentiment                            | P1       | —          |
| F7  | Risk-factor classifier (training project) | P1       | F3         |
| F8  | Anomaly detection                         | P1       | F5, F6     |
| F9  | Accounts, watchlist and alerts            | P1       | F1, F3, F8 |
| F10 | MCP server                                | P2       | F2, F4, F9 |
| F11 | Admin and operations                      | P0       | F1         |
| F12 | Evaluation suite                          | P0       | F2, F3     |

F5, F6 and F8 move to After v1.0, with the alerts of F9 and the `get_watchlist_alerts` and `run_screen` tools of F10 (section 8). Their requirements stay below unchanged. F11 and F12 have no page: FastAPI `/docs` and the README serve them.

### F1. Company universe and filing ingestion (P0)

- **FR-1.1** Maintain a company master table (CIK, ticker, name, sector, SIC code) from the SEC's ticker-to-CIK mapping. The v1 universe is 50 tickers listed in a config file.
- **FR-1.2** Ingest 10-K, 10-Q and 8-K filings from fiscal 2020 onward for every company in the universe.
- **FR-1.3** Parse 10-Ks into Items 1, 1A, 7, 7A and 8, and 10-Qs into Part I Item 2 and Part II Item 1A.
- **FR-1.4** Ingest XBRL company facts for the core financial metrics.
- **FR-1.5** Poll EDGAR for new filings from watchlisted companies on a schedule.

**Acceptance:** ingesting a ticker twice creates no duplicates. Items 1A and 7 are extracted from at least 95% of 10-Ks in the universe. Every failed job is visible with its error message.

### F2. Filing Q&A with citations (P0)

- **FR-2.1** Accept a natural-language question scoped to one or more tickers, with optional fiscal years and form types.
- **FR-2.2** Route each question: metric questions go to XBRL facts, narrative questions to retrieval, comparisons to both, out-of-scope questions to a refusal.
- **FR-2.3** Every factual sentence carries at least one citation; each citation opens the source passage within its filing section.
- **FR-2.4** Answer "not found in the filings" when the retrieved context does not support an answer.
- **FR-2.5** Show the route taken, the sources used and the response time.
- **FR-2.6** Store thumbs-up and thumbs-down feedback per answer.

**Acceptance:** meets the G1 targets. p95 latency is 8 s or less. At least 90% of unanswerable questions in the golden set are correctly refused.

### F3. Risk-factor change detection (P0)

- **FR-3.1** Split Item 1A into individual risk factors, each with its heading and body.
- **FR-3.2** Match each risk factor to the previous fiscal year's 10-K and label it new, removed, modified or unchanged.
- **FR-3.3** Show a word-level diff for modified risk factors.
- **FR-3.4** Summarize changes by risk category (from F7).

**Acceptance:** meets the G2 targets. Risk-factor splitting is checked by hand on 20 filings with at least 90% of boundaries correct.

### F4. Financials view from XBRL (P1)

- **FR-4.1** Show annual and quarterly series for about 15 core metrics: revenue, gross profit, operating income, net income, diluted EPS, total assets, total liabilities, shareholders' equity, cash, operating cash flow, capital expenditure, R&D expense, shares outstanding, long-term debt, dividends declared per share and total dividends paid.
- **FR-4.2** Compute derived figures: gross, operating and net margins, year-on-year growth, free cash flow.
- **FR-4.3** Compare one metric across up to five companies.

**Acceptance:** every displayed value matches the reported XBRL value, or is derived by the documented rule (a discrete quarter from year-to-date figures, or a fourth quarter as the year minus nine months) and labelled as derived; each links to its source filing.

### F5. Market data and technical screener (P1)

- **FR-5.1** Store daily OHLCV bars for the universe from January 2019 onward, updated after each US market close.
- **FR-5.2** Compute SMA (20, 50, 200), EMA (12, 26), RSI (14), MACD, Bollinger Bands, ATR (14), 52-week high and low, and 20-day volume ratio.
- **FR-5.3** Run screens that combine indicator and fundamental filters, with saved presets.

**Acceptance:** indicators match a reference implementation to within 1e-6 on test fixtures. A screen across the universe returns in under 1 s.

### F6. News sentiment (P1)

- **FR-6.1** Fetch company news headlines every hour.
- **FR-6.2** Score each headline with FinBERT (positive, negative, neutral, with probabilities).
- **FR-6.3** Show daily average sentiment and a 7-day trend per company.

**Acceptance:** articles are deduplicated by URL. Every score records the model version that produced it.

### F7. Risk-factor classifier — the training project (P1)

- **FR-7.1** Define a 10-category risk taxonomy (listed in TRD 6).
- **FR-7.2** Fine-tune a small encoder model on labeled risk factors, compared with a zero-shot LLM and a TF-IDF plus logistic regression baseline.
- **FR-7.3** Run batch inference on CPU for all ingested risk factors.

**Acceptance:** meets G5. The model, its training data version and its metrics are registered in MLflow.

### F8. Anomaly detection (P1)

- **FR-8.1** Score each company-day with an Isolation Forest over price, volume and sentiment features.
- **FR-8.2** Show each flag with the features that contributed most.

**Acceptance:** a daily anomaly list exists. Evaluation against injected synthetic anomalies and known earnings dates is documented, including false positives.

### F9. Accounts, watchlist and alerts (P1)

- **FR-9.1** Users register and log in.
- **FR-9.2** Each user keeps a watchlist of up to 20 companies.
- **FR-9.3** Alert types: new filing, risk-factor change, anomaly flag, sentiment shift, and price crossing a chosen indicator.
- **FR-9.4** Alerts appear in an in-app feed; email delivery is P2.

**Acceptance:** an alert appears within 30 minutes of a filing becoming available on EDGAR. The same event never creates two alerts for one user.

### F10. MCP server (P2)

- **FR-10.1** Expose read-only tools: search companies, ask filings, get financials, get risk changes, get watchlist alerts, run a screen.
- **FR-10.2** Authenticate with a per-user API key.

**Acceptance:** works end to end from Claude Desktop; a recorded demo is linked in the README.

### F11. Admin and operations (P0)

- **FR-11.1** Trigger ingestion for a list of tickers and see job progress.
- **FR-11.2** List recent jobs with status, duration and error.
- **FR-11.3** Expose service metrics (latency, job failures, ingestion lag, LLM cost).

**Acceptance:** any failure in the last 24 hours can be found and explained from the admin views and logs alone.

### F12. Evaluation suite (P0)

- **FR-12.1** A versioned golden set of 200 questions with expected answers or expected source sections.
- **FR-12.2** Retrieval evaluation runs in CI on every pull request; full answer evaluation runs on demand.
- **FR-12.3** Ablation results are published in the README.

**Acceptance:** a pull request that lowers recall@5 by more than 3 points fails CI. Details are in TRD 9.

## 5. Key user flows and screens

The UI is a public Next.js web app over the FastAPI backend, served from the same origin (ADR-014). It has nine pages, and the Ask and Risk Changes pages carry the demo. Every page except the watchlist and account works without signing in.

### Screens

| Page                 | What it shows                                                                                                                                                       | Priority |
|----------------------|---------------------------------------------------------------------------------------------------------------------------------------------------------------------|----------|
| Landing page         | Company search, a live example answer, and a feed of the latest filings and risk-factor changes across the universe                                                 | P0       |
| Company overview     | Name, sector; key financials; latest filings; risk-change summary with links to Ask and Risk changes                                                                | P0       |
| Ask                  | Question box, scope selectors (tickers, years, forms), answer with inline \[n\] citations, expandable source passages, route badge, response time, feedback buttons | P0       |
| Filing viewer        | Section navigation for one filing; the cited passage highlighted when opened from a citation                                                                        | P0       |
| Risk changes         | Two-year selector; counts by change type and category; new, removed and modified risk factors with diffs                                                            | P0       |
| Financials           | Metric table and chart; compare up to five companies                                                                                                                | P1       |
| Watchlist            | Add or remove companies; their latest filings and risk-factor changes. Needs an account                                                                             | P1       |
| Sign-up and login    | Email and password; account deletion. Exists only for the watchlist                                                                                                 | P1       |
| Legal                | Privacy note and the research-only, not-investment-advice statement                                                                                                 | P0       |

The Admin and Evaluation pages are dropped. The operator triggers ingestion and reads job status in FastAPI `/docs`, and reviewers read the eval report and ablation tables in the README. The Screener page and the alert feed come after v1.0 (section 8).

### Flow A — Ask a question

1. The user opens Ask, picks one or more tickers and optionally fiscal years and form types.
2. The user types a question and submits.
3. The page shows progress by stage: understanding the question, retrieving, reranking, writing the answer.
4. The answer appears with inline citations and a route badge (Financial data, Filings, or Both).
5. The user expands a source to read the passage, or opens it in the filing viewer with the passage highlighted.
6. The user leaves feedback, which is stored with the answer log.

### Flow B — Review risk-factor changes

1. From a company page, the user opens Risk changes.
2. The page defaults to the two most recent 10-Ks.
3. Counts show at the top: new, removed, modified, unchanged, plus a breakdown by category.
4. The user expands a modified risk factor to see the word-level diff.
5. A "what does this mean" button sends the diff to Ask with a prepared question.

### Flow C — New filing to alert (after v1.0)

1. The scheduler polls EDGAR for watchlisted companies.
2. A new filing is found, ingested, parsed and indexed.
3. If it is a 10-K, risk-factor diffing runs against the previous year.
4. The alert engine creates one alert per watching user: "MSFT filed a 10-K: 4 new risk factors."
5. The alert appears in the user's feed with a link to the Risk changes page.

### Flow D — Operator adds coverage

1. The operator sends tickers and a start year to the admin ingest endpoint in FastAPI `/docs`.
2. The API queues one ingestion job per company and returns job IDs.
3. The jobs endpoint shows progress per stage: fetch, parse, chunk, embed, facts.
4. Failures show the stage and the error, and the retry endpoint re-queues the job.

### UX rules

- Sources are always visible next to an answer, never hidden behind a click-to-reveal.
- Long operations show which stage they are in, not a bare spinner.
- Errors are written in plain language with a next step ("EDGAR is rate-limiting us; retrying in 30 s").
- Every page footer states: research only, not investment advice.

## 6. Success metrics

Success is judged on three kinds of numbers: answer quality, engineering health, and evidence that real people used it. All targets are for v1 and will be revised once the first baseline run exists.

### Answer and model quality

| Metric                         | Definition                                                               | v1 target                             | Measured by                             |
|--------------------------------|--------------------------------------------------------------------------|---------------------------------------|-----------------------------------------|
| Retrieval recall@5             | Share of golden questions whose gold section appears in the top 5 chunks | ≥ 0.85                                | Retrieval eval, every PR                |
| MRR@10                         | Mean reciprocal rank of the first gold chunk                             | ≥ 0.70                                | Retrieval eval, every PR                |
| Numeric accuracy               | Metric answers within 0.5% of the XBRL value                             | ≥ 95%                                 | Full eval                               |
| Citation precision             | Cited passages that actually support the sentence                        | ≥ 90%                                 | LLM judge, validated on 50 human labels |
| Refusal accuracy               | Unanswerable questions correctly refused                                 | ≥ 90%                                 | Full eval                               |
| Risk-change precision / recall | Against 100 hand-labeled risk-factor pairs                               | ≥ 0.85 / ≥ 0.80                       | Change-detection eval                   |
| Classifier macro-F1            | On a 500-item hand-verified test set                                     | Beats the best baseline by ≥ 5 points | MLflow run                              |

### Engineering health

| Metric                         | v1 target                                                             |
|--------------------------------|-----------------------------------------------------------------------|
| Q&A latency, p95               | ≤ 8 s at 10 concurrent users                                          |
| Non-LLM API latency, p95       | ≤ 200 ms at 50 requests per second                                    |
| Filing-to-alert lag            | ≤ 30 minutes                                                          |
| Daily pipeline success rate    | ≥ 99% of scheduled jobs over 30 days                                  |
| Test coverage                  | ≥ 75% line coverage on `src/`                                         |
| LLM cost per answered question | Measured and reported; target under \$0.01                            |
| Cold setup time                | A new machine runs the full stack from the README in under 15 minutes |

### Usage and portfolio evidence

| Metric              | v1 target                                                               |
|---------------------|-------------------------------------------------------------------------|
| Real users          | 10 people outside the author ask at least 3 questions each              |
| Feedback collected  | 50 rated answers                                                        |
| Published write-up  | One technical blog post on the retrieval ablations                      |
| Interview readiness | Every ADR can be explained without notes, including the rejected option |

## 7. Data sources, constraints and compliance

All v1 data comes from free sources. The SEC is the backbone; every other source sits behind an interface so it can be swapped when it breaks or changes its limits.

### Sources

| Source                                                                                                       | Data                                                                          | Access                                | Known limits                                                                                                                            | Used for             |
|--------------------------------------------------------------------------------------------------------------|-------------------------------------------------------------------------------|---------------------------------------|-----------------------------------------------------------------------------------------------------------------------------------------|----------------------|
| [SEC EDGAR APIs](https://www.sec.gov/search-filings/edgar-application-programming-interfaces) (data.sec.gov) | Filing lists per company (`submissions`), XBRL company facts (`companyfacts`) | Free, no key                          | 10 requests per second; descriptive User-Agent with contact email required ([fair access](https://www.sec.gov/os/accessing-edgar-data)) | F1, F2, F3, F4       |
| SEC Archives (sec.gov/Archives)                                                                              | Filing documents (HTML)                                                       | Free, no key                          | Same fair-access rules                                                                                                                  | F1, F2, F3           |
| SEC ticker map (`company_tickers.json`)                                                                      | Ticker to CIK mapping                                                         | Free, no key                          | Same fair-access rules                                                                                                                  | F1                   |
| yfinance (unofficial Yahoo Finance wrapper)                                                                  | Daily OHLCV, splits, dividends                                                | Free, no key                          | Unofficial and can break without notice; research use only                                                                              | F5, F8               |
| Finnhub company news                                                                                         | Headlines, sources, URLs, timestamps                                          | Free API key                          | About 60 calls per minute on the free tier; reported daily caps vary, so verify on signup; personal, non-commercial use                 | F6, F8               |
| LLM API (Groq by default, Claude as alternative)                                                             | Answer generation, query parsing, eval judging                                | Paid per token (Groq has a free tier) | Rate limits per provider plan                                                                                                           | F2, F7 baseline, F12 |
| Hugging Face models                                                                                          | Embeddings, reranker, FinBERT, classifier base model                          | Free, run locally                     | CPU inference speed                                                                                                                     | F2, F6, F7           |

### Constraints this creates

- **SEC rate limit is global, not per worker.** All workers share one Redis token bucket set below 10 requests per second ([TRD 4](TRD.md)).
- **Filing HTML is inconsistent.** Item headings vary across companies and years, so the parser needs fallbacks and a measured coverage rate.
- **XBRL concepts vary by company.** Revenue may be reported under several us-gaap concepts; a concept-mapping table resolves each metric ([TRD 3](TRD.md)).
- **yfinance is fragile.** Prices sit behind a `PriceProvider` interface with a second provider to be chosen (open question in section 8).
- **News polling must fit the free tier.** 50 tickers polled every 3 hours is about 400 calls a day; hourly polling only for watchlisted tickers.
- **LLM cost must be visible.** Every call logs tokens and estimated cost.

### Compliance and responsible use

- **Not investment advice.** No buy, sell or hold calls, no price targets. A disclaimer appears on every page and in the README.
- **SEC fair access.** Declared User-Agent, throttling below the limit, caching of every downloaded document so nothing is fetched twice.
- **Provider terms.** Free-tier data is used for a non-commercial project only; no redistribution of raw price or news feeds through the public API.
- **User data.** Collect only email and a hashed password. Users can delete their account and data. India's Digital Personal Data Protection Act applies to Indian users, so keep data minimal and deletable.
- **Prompt injection.** Filing and news text is untrusted input; it is never allowed to trigger tools or change instructions ([TRD 10](TRD.md)).

## 8. Risks, release plan and open questions

The biggest risk is scope, not technology. The plan ships five releases over about 21 weeks at 10–12 hours a week, and v0.2 is a public, measured portfolio piece on its own, about week 13 of the plan, if later work slips. The order was changed on 2026-10-12: the public launch moved from the end to the end of v0.2, accounts and the MCP server follow it, and the risk-change and classifier work comes after those. On 2026-12-20 v0.2 was split in two, so that a live URL exists in January: v0.2a is the data site (companies, filings, financials) and v0.2b adds the answers.

### Release plan

```mermaid
flowchart LR
  A["v0.1 Foundations<br/>weeks 1–4"] -- "Items parsed for 95% of 10-Ks" --> B1["v0.2a Data site, public<br/>W5a, W7b, W8a, W8b-1<br/>live by 2027-01-25"]
  B1 -- "live URL, one measured p95 on the read endpoints" --> B2["v0.2b Filing answers<br/>W5, W6, W7, W8, W8b-2<br/>before 2027-03-03"]
  B2 -- "recall@5 at 0.85, eval report out, a measured Q&A p95" --> C["v0.3 Accounts and agents<br/>W7c, W16, W17"]
  C -- "sign-in, watchlist, API keys, MCP demo" --> D["v0.4 Risk changes<br/>W9 to W12"]
  D -- "precision 0.85, beats baselines" --> E["v1.0 Release<br/>W19"]
  E -- "full eval, 10 real users" --> F(["Done"])
```

Each release starts only after the previous gate is met. The full gate criteria are in PRD section 6, and the week-by-week tasks are in TRD section 12. Nothing in v0.2 needs accounts: Ask, the filing viewer and the company page are public and anonymous, and the anonymous Q&A limit is per IP. The load targets of PRD section 6 are first measured on the read endpoints at the v0.2a launch (W8b-1), on Q&A at v0.2b (W8b-2), and again at v1.0.

Weeks are working weeks, not calendar weeks: pause the count during exams. Two buffer weeks follow v1.0.

### After v1.0

These areas were in the first plan as a separate Market signals release and parts of v1.0. They move out when the Next.js frontend is added (ADR-014), because the 21-week plan has no room for them. Nothing is deleted: their requirements stay in section 4 and their designs in the TRD.

- **Market data and the screener (F5).** Daily prices, indicators, the price chart with indicator toggles, the Screener page. User stories US-09 and US-10.
- **News sentiment (F6).** Headlines scored by FinBERT, the sentiment trend. US-11.
- **Anomaly detection (F8).** The Isolation Forest, its flags and the markers on the price chart.
- **Alerts (FR-9.3, FR-9.4).** The outbox, the alert engine, alert rules and the alert feed, with Flow C. The alert half of US-12.
- **Grafana dashboards.** The `/metrics` endpoint and the logs stay.
- **MCP tools** `get_watchlist_alerts` and `run_screen`, which arrive with their features.

Before any page that shows prices or news goes public, settle the provider terms in section 7: free-tier data is for non-commercial use, with no redistribution of raw price or news feeds through the public API. The first plan marked `/prices` and `/sentiment` as public endpoints, and a public site makes that worse.

### Risks

| Risk                                                     | Likelihood | Impact | Mitigation                                                                                                         |
|----------------------------------------------------------|------------|--------|--------------------------------------------------------------------------------------------------------------------|
| Scope creep                                              | High       | High   | P2 features are frozen until v1.0; one release in progress at a time                                               |
| Project time collides with DSA, exams and placement prep | High       | High   | Cap at 10–12 hours a week; v0.2a is a live site on its own and v0.2 a complete demo                                                      |
| Section parsing is harder than expected                  | High       | Medium | Fixture-driven tests; accept 95% coverage, log failures, fall back to a named-section search for the rest (LLM-assisted boundary detection is not built in v0.1) |
| You can't explain AI-generated code in interviews        | Medium     | High   | Write the core modules by hand; review every generated diff; keep the decision log current                         |
| yfinance breaks                                          | Medium     | Medium | `PriceProvider` interface; cached history; second provider ready                                                   |
| Golden set is biased because you wrote it                | Medium     | Medium | At least 50 questions written by three other people; a held-out split never used for tuning                        |
| CPU inference too slow on the deployed server            | Medium     | Medium | Embed documents offline in batch; only query embedding runs online; ONNX runtime if needed                         |
| Cloud credits run out                                    | Medium     | Medium | One small VM, stopped when idle; recorded demo video as fallback                                                   |
| LLM cost or rate limits                                  | Medium     | Low    | Answer cache, small model for routing, Groq free tier                                                              |

### Open questions

- [ ] Which second price provider backs up yfinance (Stooq, Tiingo, Alpha Vantage)?
- [x] Which 50 companies? Proposal: the largest S&P 500 companies by market cap, spread over at least 8 sectors.
- [ ] Groq or Claude for answer generation? Decide from the first eval run's quality and cost per question.
- [ ] Are 8-K filings indexed for Q&A in v1, or used only for alerts?
- [ ] What is Finnhub's actual daily cap on the free tier after signup?
- [x] Is Streamlit enough for the final UI, or does a separate frontend come after v1.0? No: a Next.js frontend replaces Streamlit before W8 (ADR-014, 2026-10-08).
