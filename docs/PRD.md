# MarketLens — Product Requirements Document (PRD)

| | |
| --- | --- |
| **Project** | MarketLens — research assistant for US equities built on SEC filings |
| **Document** | Product Requirements Document (PRD) |
| **Version** | 1.0 (first complete draft) |
| **Date** | 2 October 2026 |
| **Author** | Savya |
| **Companion** | [Technical Requirements Document](TRD.md) |

> MarketLens is a research tool. It gives no personal investment advice and never places trades.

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

MarketLens helps people research and follow US stocks: open a stock and see its price, its numbers, what changed and why; add the stocks you own and get a daily briefing on them. The goal, set on 2026-12-20, is to match what StocksBrew (stocksbrew.online) offers, in seven stages that each work on their own. What stays ours is proof: every statement links to its source, and accuracy is measured and published. It is also a portfolio project, so each stage has to show a skill with a measurable result.

### Problem

Annual and quarterly reports are long, and the useful signal is buried: a new risk factor, a shift in management's tone, a number that moved. Most AI stock tools summarize with an LLM but rarely show where an answer came from or how often it is right. MarketLens makes every answer traceable to a filing section, and publishes its own accuracy numbers.

### What MarketLens does

The stage in brackets is when it arrives (section 8).

- **Stock page** (3): price chart, key facts, valuation, earnings, financials, filings and what changed.
- **Today and My stocks** (3 and 4): what changed, across every covered company without an account, and a daily briefing on the stocks you own or watch with one. Email alerts.
- **Explore** (5): news, calendar, screener, markets, insider trades, fund holdings and congressional trades.
- **Calls** (6): buy more, keep or sell some, from a published rule, with the reasons and the full past record.
- **Agents** (6): standing checks that report back, and an MCP server so Claude or other agents can use MarketLens.
- **Change detection:** new, removed and modified risk factors between consecutive 10-Ks, with diffs.
- **Filing Q&A:** ask a question about a company and get an answer that cites the exact filing, section and passage.
- **Grounded numbers:** financial figures come from SEC XBRL structured data, not from an LLM reading text.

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

Stages 1 and 2 cover 50 US large-cap companies with filings from fiscal 2020 onward, stage 3 about 500, and stage 7 every US-listed stock. The backend, pipelines and ML are written in Python; the web UI is Next.js with TypeScript (ADR-014). Everything is free until stage 7, which adds a paid plan.

**Where it runs (Savya, 2026-12-22):** the full app runs on the user's own computer in Docker, with a ready-made database. A free showcase site on GitHub Pages has a video and three demos that refresh themselves. There is no server and nothing to pay for (`docs/specs/launch.md`).

## 2. Goals, non-goals and principles

Version 1 succeeds if it answers filing questions accurately with citations, detects risk-factor changes reliably, and runs end to end from one command, with numbers to prove each.

### Goals

| ID  | Goal                                        | Target                                                                            |
|-----|---------------------------------------------|-----------------------------------------------------------------------------------|
| G1  | Accurate, cited answers to filing questions | Retrieval recall@5 ≥ 0.85; numeric answers ≥ 95% correct on XBRL-backed questions |
| G2  | Reliable risk-factor change detection       | Precision ≥ 0.85 and recall ≥ 0.80 on a hand-labeled set                          |
| G3  | A working system anyone can run             | One command installs the full app on a clean computer; a public showcase site with demos that refresh themselves |
| G4  | Interview-ready evidence                    | Ablation tables, load-test results and a decision log in the repo                 |
| G5  | Close the model-training gap                | One fine-tuned model that beats its baselines on macro-F1                         |

### Non-goals

- **No claim that a call predicts returns.** Calls (stage 6) come from a published rule, are the same for every reader, and carry their whole record, good or bad. No advice based on one person's situation.
- **No trading.** No order placement, brokerage or bank connection. Practice accounts use paper money only.
- **No tick data.** End-of-day prices first; delayed prices during the day only if the source allows showing them.
- **No Indian markets in v1.** US filings give free, structured text data (see ADR-001).
- **No payments before stage 7**, and none until every data source in use allows commercial use.
- **No code copied from StocksBrew.** It is AGPL-3.0, which could bind this project too. Features and ideas only.
- **No fine-tuning of the answer-generating LLM.** Training effort goes into the classifier.

### Guiding principles

1. **Evidence over impressions.** Every answer cites its source. Every model has a baseline.
2. **Measure before adding.** No queue, cache or service is added without a measured reason.
3. **Idempotent pipelines.** Rerunning any job leaves the database in the same state.
4. **Swappable boundaries.** Data providers and LLM providers sit behind interfaces.
5. **Own the hard parts.** Write the EDGAR client, section parser, retrieval and diff logic yourself. Use libraries for plumbing.
6. **Write down decisions.** Every non-obvious choice gets an ADR or a decision-log entry, including what was rejected.
7. **Plain answer first.** A page opens with what it says in a sentence, then the numbers, then the source. Those sentences are built from stored values by tested rules. An LLM writes only where it cites its sources: Ask, and why a price moved.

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
| US-14 | Investor        | Open one page and see what changed in the companies I follow, each with its proof    | My weekly check takes minutes and I trust it  | P0       |
| US-15 | Investor        | Open a stock and see its price, key facts and what changed on one page               | I don't need three other sites                | P0       |
| US-16 | Investor        | Enter what I own and get a briefing on what moved it and why                         | I know what needs my attention today          | P1       |
| US-17 | Investor        | See a clear call on a stock, its reasons, and how past calls turned out              | I can judge how much to rely on it            | P1       |
| US-18 | Investor        | See what insiders, funds and members of Congress bought and sold                     | I can follow people I find interesting        | P2       |

## 4. Feature requirements

Twenty-one feature areas, prioritized P0 (must ship in v1), P1 (should ship) and P2 (only after everything else works). Each area lists its requirements and the acceptance criteria that mark it done.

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
| F13 | What changed: the feed and the Today page | P0       | F1, F3, F4 |
| F14 | Stock page                                | P0       | F4, F5     |
| F15 | My stocks and the daily briefing          | P1       | F5, F9     |
| F16 | Explore: calendar, markets, themes        | P2       | F5, F6     |
| F17 | Insiders, funds and Congress              | P2       | F1         |
| F18 | Calls with a public record                | P1       | F4, F5     |
| F19 | Strategies, backtests and practice        | P2       | F5, F18    |
| F20 | Agents                                    | P2       | F9, F13    |
| F21 | Plans and payments                        | P2       | F9         |

Section 8 says which stage each area belongs to. F14 to F21 are written as short requirements on purpose: each stage starts with a spec that settles the details. F11 and F12 have no page: FastAPI `/docs` and the README serve them.

### Matching StocksBrew, feature by feature

Read from its README and live pages on 2026-12-20. This list is the meaning of "match"; what it adds later is not followed automatically.

| StocksBrew has                                                   | MarketLens                     | Stage |
|------------------------------------------------------------------|--------------------------------|-------|
| Financials from filings, compare, filings                        | F4, built; filing viewer built | 1     |
| Ask                                                              | F2, citing the exact passage   | 2     |
| Stock page: chart, key stats, valuation, earnings, what changed  | F14, F5, F13, F3               | 3     |
| Analyst targets                                                  | F14, only with a licensed source | 3   |
| Portfolio, analytics, alerts, tax view                           | F15, F9                        | 4     |
| Daily briefing, and why stocks moved                             | F15; "why" needs news (F6)     | 4, 5  |
| News, calendar, screener (also in plain English), themes, signals, markets | F6, F5, F16, F8      | 5     |
| Insider trades, fund portfolios, congressional trades            | F17                            | 5     |
| Calls: buy more, keep, sell some                                 | F18                            | 6     |
| Strategies, backtests, practice account                          | F19                            | 6     |
| Agents; REST API, MCP server, command line tool                  | F20, F10                       | 6     |
| Every US stock; Free and Pro plans                               | F1, F21                        | 7     |

Ours and not theirs: word-level diffs of risk factors, answers that cite the passage, and published accuracy results.

### F1. Company universe and filing ingestion (P0)

- **FR-1.1** Maintain a company master table (CIK, ticker, name, sector, SIC code) from the SEC's ticker-to-CIK mapping. The universe is listed in a config file: 50 tickers at first, about 500 in stage 3, every US-listed stock in stage 7.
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
- **FR-9.4** Alerts appear in an in-app feed and, if the user turns it on, by email. Every email has a working unsubscribe link.

**Acceptance:** a user can sign up, keep a watchlist, and delete the account with its data. An alert appears within 30 minutes of a filing becoming available on EDGAR, and the same event never creates two alerts for one user.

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

### F13. What changed: the feed and the Today page (P0)

- **FR-13.1** List changes across the universe, newest first, of three types: a new filing (10-K, 10-Q or 8-K), risk-factor changes in a 10-K (from F3), and a reported number that moved against the same period a year earlier (from F4).
- **FR-13.2** Every change links to its proof: the filing, the risk-factor diff, or both reported values with their source filings. A change without proof is not shown.
- **FR-13.3** Each change is one plain sentence made from stored values by a fixed rule, with no LLM and no opinion about the share price. The thresholds for "moved" are written down and shown on the page.
- **FR-13.4** Anyone can read the feed for every covered company (stage 3). A signed-in user sees the stocks they own or watch (stage 4).
- **FR-13.5** Changes from one filing are grouped. When nothing changed recently, the page says so and shows the last change of each company instead of an empty list.

**Acceptance:** on 50 feed items checked by hand, every statement matches its linked source. Running the pipeline again creates no duplicate items. A 10-K is in the feed the morning after it is filed.

### F14. Stock page (P0, stage 3)

- **FR-14.1** One page per stock: price and change, a chart over 1 week to the longest range we hold with filing and earnings dates marked, key facts, financials, earnings history, filings and what changed.
- **FR-14.2** Valuation (market value, price to earnings, price to sales, free cash flow yield, dividend yield) is computed from our own XBRL figures and the price, with the formula and dates shown.
- **FR-14.3** Compare with the sector and with close rivals.
- **FR-14.4** Analyst targets and earnings estimates appear only if a source allows showing them; otherwise the section is left out, not filled with guesses.

**Acceptance:** valuation figures for 20 stocks checked by hand against their inputs. Every price shows its date. Missing data is shown as missing, never as zero.

### F15. My stocks and the daily briefing (P1, stage 4)

- **FR-15.1** A signed-in user enters holdings (shares, cost, date) and watched stocks. Nothing connects to a broker.
- **FR-15.2** Value, gain and loss, split by sector, and return against the S&P 500.
- **FR-15.3** A briefing every trading day: what moved, what changed in filings, what is coming. From stage 5 it also says why, citing the news it used, or says that no reason was found.
- **FR-15.4** A tax view with holding periods and realised gains, labelled as information. Rules by country are out of scope at first.
- **FR-15.5** Export and delete everything the user entered.

**Acceptance:** returns match a hand-worked example with a purchase, a sale, a dividend and a split. Holdings never appear in a URL, a log or a shared cache.

### F16. Explore: calendar, markets, themes (P2, stage 5)

- **FR-16.1** A calendar of earnings, dividends and economic releases. An estimated date is labelled as an estimate.
- **FR-16.2** A market page by sector, with the stocks that moved each one, and theme pages that group stocks.
- **FR-16.3** The screener (F5) also accepts a sentence. The sentence is turned into visible filters that the user can change.

**Acceptance:** on 50 test sentences, at least 45 give the intended filters.

### F17. Insiders, funds and Congress (P2, stage 5)

- **FR-17.1** Insider trades from SEC Form 4, separating open-market purchases from grants and planned sales.
- **FR-17.2** Fund portfolios from 13F filings, with the quarter they describe and the delay stated.
- **FR-17.3** Congressional trades from the official disclosures, once the limits on their use are checked (section 7).

**Acceptance:** 50 rows per source match the original document.

### F18. Calls with a public record (P1, stage 6)

- **FR-18.1** Each covered stock gets buy more, keep or sell some from a rule over measured factors. The rule is published; no LLM decides a call.
- **FR-18.2** Each call shows its date, its reasons, what would change it, and what speaks against it.
- **FR-18.3** Every call ever made is stored and cannot be edited. A public page shows how they turned out against the S&P 500, the bad ones too.
- **FR-18.4** The call is the same for everyone and at the same time, whatever plan they are on.

**Acceptance:** a walk-forward backtest with costs is published, including if it finds no edge. The engine runs privately for 8 weeks before the first public call. The rules on publishing stock recommendations are checked first (section 7).

### F19. Strategies, backtests and practice (P2, stage 6)

- **FR-19.1** Rule-based strategies, with backtested and live results kept apart.
- **FR-19.2** A user can backtest a simple rule and use a practice account with paper money.

**Acceptance:** no backtest uses data from after its decision date, proved by a test. Stocks that no longer trade are included, or the page states that they are missing.

### F20. Agents (P2, stage 6)

- **FR-20.1** A user writes a standing check in plain English ("tell me when NVDA adds a risk factor about export rules"). It runs on a schedule and ends every run with a result, including "nothing to do".
- **FR-20.2** Agents only read and report. Text from filings and news can never change what they do.

**Acceptance:** 20 test checks fire when they should and stay silent when they should. Each run's cost is recorded and capped per user.

### F21. Plans and payments (P2, stage 7)

- **FR-21.1** A free plan that is useful alone, and a paid plan that lifts limits. Limits live in one table that the API enforces and the pricing page shows.
- **FR-21.2** A payment provider handles cards; MarketLens never sees them. Cancelling takes one step.
- **FR-21.3** Never behind payment: sources, the date of any figure, a call and its record, and the user's own data.

**Acceptance:** subscribe, renew, fail and cancel are tested in the provider's test mode. Every data source in use allows commercial use in writing.

## 5. Key user flows and screens

The UI is a public Next.js web app over the FastAPI backend, served from the same origin (ADR-014). The table lists the pages up to stage 4; each later stage adds its own in its spec. Every page works without signing in except My stocks and the account.

### Screens

| Page                 | What it shows                                                                                                                                                       | Priority |
|----------------------|---------------------------------------------------------------------------------------------------------------------------------------------------------------------|----------|
| Landing page         | Company search, a live example answer, and the latest changes across the universe with a link to Today                                                              | P0       |
| Today                | What changed, newest first, grouped by filing, each with its proof. Every covered company, or the daily briefing on your own stocks when signed in (stages 3 and 4) | P0       |
| My stocks            | Holdings and watched stocks with value, gain, return against the S&P 500, alerts and a tax view. Needs an account (stage 4)                                         | P1       |
| Stock page           | The company overview built in W8a, plus price chart, key facts, valuation, earnings and what changed (stage 3); links to Ask and Risk changes                       | P0       |
| Ask                  | Question box, scope selectors (tickers, years, forms), answer with inline \[n\] citations, expandable source passages, route badge, response time, feedback buttons | P0       |
| Filing viewer        | Section navigation for one filing; the cited passage highlighted when opened from a citation                                                                        | P0       |
| Risk changes         | Two-year selector; counts by change type and category; new, removed and modified risk factors with diffs                                                            | P0       |
| Financials           | Metric table and chart; compare up to five companies                                                                                                                | P1       |
| Sign-up and login    | Email and password; account deletion. Needed for My stocks, alerts and agents                                                                                       | P1       |
| Legal                | Privacy note and the research-only, not-investment-advice statement                                                                                                 | P0       |

The Admin and Evaluation pages are dropped. The operator triggers ingestion and reads job status in FastAPI `/docs`, and reviewers read the eval report and ablation tables in the README.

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

### Flow C — New filing to alert (stage 4)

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

### Flow E — Check what changed

1. The user opens Today. Signed out, it covers every covered company; signed in, the stocks the user owns or watches.
2. Changes are listed newest first and grouped by filing: "Microsoft filed its 10-K: 4 new risk factors, operating cash flow up 12% on the year before."
3. The user opens a change and lands on its proof: the risk-factor diff, the filing section, or the two reported values with their filings.
4. From there the user can ask a question about that filing.

### UX rules

- Sources are always visible next to an answer, never hidden behind a click-to-reveal.
- Long operations show which stage they are in, not a bare spinner.
- Errors are written in plain language with a next step ("EDGAR is rate-limiting us; retrying in 30 s").
- Every page footer states: research only, not personal investment advice.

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
| Feed accuracy                  | Feed items whose statement matches the linked source                     | 50 of 50                              | Hand check of 50 items                  |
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

Later stages add sources, each approved before it is used:

| Needed for                      | Likely source                                         | To settle first                                                                                                      |
|---------------------------------|-------------------------------------------------------|----------------------------------------------------------------------------------------------------------------------|
| Prices on public pages (3)      | Not chosen. yfinance is for development only          | Terms that allow public display, history back to 2019, cost for 500 stocks and then for all                         |
| Earnings dates and results (3)  | SEC 8-K Item 2.02 and our XBRL figures                | Nothing for past results. Future dates and estimates need a licensed source or an "estimated" label                  |
| Analyst targets (3)             | Not chosen                                            | No free source with display rights is known to us                                                                    |
| News (5)                        | Not chosen. Finnhub's free tier is personal use only  | Terms for showing headlines with links                                                                               |
| Insider trades, 13F (5)         | SEC EDGAR                                             | Nothing: free and public, same fair-access rules                                                                     |
| Congressional trades (5)        | House and Senate disclosure sites                     | US law restricts commercial use of these reports; check it before the paid plan, and their rules on automated access |

### Constraints this creates

- **SEC rate limit is global, not per worker.** All workers share one Redis token bucket set below 10 requests per second ([TRD 4](TRD.md)).
- **Filing HTML is inconsistent.** Item headings vary across companies and years, so the parser needs fallbacks and a measured coverage rate.
- **XBRL concepts vary by company.** Revenue may be reported under several us-gaap concepts; a concept-mapping table resolves each metric ([TRD 3](TRD.md)).
- **yfinance is fragile.** Prices sit behind a `PriceProvider` interface with a second provider to be chosen (open question in section 8).
- **News polling must fit the free tier.** 50 tickers polled every 3 hours is about 400 calls a day; hourly polling only for watchlisted tickers.
- **LLM cost must be visible.** Every call logs tokens and estimated cost.

### Compliance and responsible use

- **Not personal investment advice.** A disclaimer appears on every page and in the README. A disclaimer alone may not be enough for calls.
- **Calls need a legal check before the first public one**, not only before charging: who may publish stock recommendations, both where the site is run from and where its readers are. This document does not answer that; ask someone qualified. If the answer is no, stage 6 ships the scorecard without a call.
- **SEC fair access.** Declared User-Agent, throttling below the limit, caching of every downloaded document so nothing is fetched twice.
- **Provider terms.** A source is used on a public page only if its terms allow that, and after the paid plan starts only if they allow commercial use. No scraping of sites whose terms forbid it. No redistribution of raw price or news feeds through the public API.
- **User data.** Collect only email, a hashed password, and from stage 4 the holdings the user types in. Users can delete their account and data. India's Digital Personal Data Protection Act applies to Indian users, so keep data minimal and deletable.
- **Prompt injection.** Filing and news text is untrusted input; it is never allowed to trigger tools or change instructions ([TRD 10](TRD.md)).

## 8. Risks, release plan and open questions

The biggest risk is scope, not technology. Matching StocksBrew is far more work than the first plan, so it is cut into seven stages, each useful on its own if the next one slips. Stages 1 to 3 are planned week by week at 10–12 hours a week; stages 4 to 7 are not estimated yet, and the full match will not be done by the campus drive in July 2027.

How the order came about: on 2026-10-12 the public launch moved from the end to the end of v0.2, accounts and the MCP server follow it, and the risk-change and classifier work comes after those. On 2026-12-20 v0.2 was split in two, so that a live URL exists in January: v0.2a is the data site (companies, filings, financials) and v0.2b adds the answers. Also on 2026-12-20 the goal became matching StocksBrew, and everything after v0.2b was planned again. On 2026-12-22 the launch changed from a paid server to the full app on the user's computer plus a free showcase site.

### Release plan

| Stage | Release | What a user gets | Target | Done when |
|---|---|---|---|---|
| — | v0.1 Foundations | Nothing public | Done | Items parsed for 95% of 10-Ks |
| 1 | v0.2a Data site | The app to install: companies, financials, compare, filing viewer. The public showcase: a video and three demos | Out by 2027-01-25 | The showcase is public, a clean install works, and one measured p95 on the read endpoints, on the laptop |
| 2 | v0.2b Filing answers | Ask, with citations; answered questions as demos | Before 2027-03-03 | Recall@5 at 0.85, an eval report, a measured Q&A p95 |
| 3 | v0.3 Stock page | Prices, key facts, earnings, what changed, Today; about 500 stocks | Before July 2027 | F13 and F14 accepted; risk changes at precision 0.85 and recall 0.80; full eval published |
| 4 | v0.4 My stocks | Accounts, holdings, daily briefing, email alerts | Start before July if time allows | F9 and F15 accepted |
| 5 | v0.5 Explore | News, calendar, screener, markets, insiders, funds, Congress | After July | F5, F6, F16 and F17 accepted |
| 6 | v0.6 Calls and agents | Calls with their record, strategies, practice, agents, MCP | After stage 5 | F10, F18, F19 and F20 accepted |
| 7 | v1.0 Whole market | Every US-listed stock, free and paid plans | Last | F1 at full size and F21 accepted |

The risk-factor classifier (F7) and anomaly flags (F8) run beside the stages, with the 7th-semester mini project, and block none of them.

Each stage starts only after the previous gate is met, and starts with a spec. The metrics are in PRD section 6, and the week-by-week tasks are in TRD section 12. Nothing in v0.2 needs accounts: Ask, the filing viewer and the company page work without one, and the Q&A limit is per IP. Accounts and email alerts (stage 4), a hosted MCP endpoint (6) and paid plans (7) were planned around a server; since 2026-12-22 there is none, so the spec of each of those stages first settles how it works without one, or what a server would cost. The load targets of PRD section 6 are first measured on the read endpoints at the v0.2a launch (W8b-1), on Q&A at v0.2b (W8b-2), and again when coverage grows (stages 3 and 7).

Weeks are working weeks, not calendar weeks: pause the count during exams.

**Three decisions block a stage if they are late:**

1. **The price source, before stage 3.** Without one, the stock page ships without a price, chart or valuation. `/prices` and `/sentiment` are planned as public endpoints; they go public only if the source allows that.
2. **The legal check on calls, before stage 6.**
3. **Commercial terms for every source, before stage 7.**

**If time runs out before July,** stop after the price chart, what changed and the risk changes. Those give the strongest demo; coverage of 500 stocks can follow.

### Risks

| Risk                                                     | Likelihood | Impact | Mitigation                                                                                                         |
|----------------------------------------------------------|------------|--------|--------------------------------------------------------------------------------------------------------------------|
| Scope creep                                              | High       | High   | One stage in progress at a time; the feature list in section 4 is fixed, and later StocksBrew additions are not followed |
| Breadth without depth: many thin pages, nothing to explain in an interview | High | High | Stages 1 to 3 keep the measured parts (retrieval, evals, risk changes); every area has its own acceptance test |
| No affordable price or news source allows public display | Medium     | High   | Settle it before the stage starts; ship the section empty rather than break a source's terms                       |
| Calls lose to the index, or may not be published         | High       | High   | 8 private weeks first, the whole record public, a legal check; fall back to a scorecard without a call             |
| Data outgrows a user's computer or the download          | Medium     | Medium | Filing documents stay on Savya's laptop; measure the database at 500 companies before releasing it (TRD 7)         |
| Nobody installs it: Docker and a download of over 1 GB   | High       | Medium | The showcase shows the product without installing anything; the video shows the full app                           |
| The demos stop refreshing (the SEC refuses GitHub's machines, or GitHub pauses the job) | Medium | Medium | Try it first; the last good demos stay, with their date; refresh from the laptop instead |
| Project time collides with DSA, exams and placement prep | High       | High   | Cap at 10–12 hours a week; v0.2a is a finished release on its own and v0.2 a complete demo                                               |
| Section parsing is harder than expected                  | High       | Medium | Fixture-driven tests; accept 95% coverage, log failures, fall back to a named-section search for the rest (LLM-assisted boundary detection is not built in v0.1) |
| The feed is quiet between filing seasons                 | High       | Medium | 8-Ks count as changes; with nothing recent, Today shows each company's last change instead of an empty page        |
| You can't explain AI-generated code in interviews        | Medium     | High   | Write the core modules by hand; review every generated diff; keep the decision log current                         |
| yfinance breaks                                          | Medium     | Medium | `PriceProvider` interface; cached history; second provider ready                                                   |
| Golden set is biased because you wrote it                | Medium     | Medium | At least 50 questions written by three other people; a held-out split never used for tuning                        |
| CPU inference too slow on a user's computer              | Medium     | Medium | Embed documents in batch before a release; only the question is embedded there; ONNX runtime if needed             |
| LLM cost or rate limits                                  | Medium     | Low    | Answer cache, small model for routing, Groq free tier                                                              |

### Open questions

- [ ] Which price source allows public display on a free site, and which one backs it up? yfinance alone does not settle it: it is research use only. Decide before stage 3, from a comparison of terms and prices.
- [x] Where does it run, and what does that cost per month? On the user's own computer, with a free showcase site on GitHub Pages. No paid cloud (Savya, 2026-12-22).
- [ ] What may be spent per month on price data, news and email? Decide before stage 3.
- [ ] Which licence does the repository get? It is public and has none, so nobody has clear permission to use the app. Decide before the first release.
- [ ] Whose LLM key does Ask use when the app runs on the user's computer? Proposed: the user's own. Decide before W7.
- [ ] May the site publish buy, keep and sell calls (section 7)? Decide before stage 6.
- [ ] Which news source allows showing headlines? Decide before stage 5.
- [x] Which 50 companies? Proposal: the largest S&P 500 companies by market cap, spread over at least 8 sectors.
- [ ] Groq or Claude for answer generation? Decide from the first eval run's quality and cost per question.
- [ ] Are 8-K filings indexed for Q&A in v1, or used only for alerts?
- [ ] What is Finnhub's actual daily cap on the free tier after signup?
- [x] Is Streamlit enough for the final UI, or does a separate frontend come after v1.0? No: a Next.js frontend replaces Streamlit before W8 (ADR-014, 2026-10-08).
