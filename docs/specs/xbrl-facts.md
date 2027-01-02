# Spec: W3b XBRL facts, resolved metrics and fiscal periods

Status: approved with the decisions of section 13 (Savya, 2026-10-08); being built in the steps of section 12. Where the body and a
decision differ, the decision wins and the body has been brought into line.
Source: TRD section 3 ("Filings and financials", "Rules that matter"), section 4 (company facts task, schedule), section 8 (admin
endpoints), section 10 (security), section 12 (the W3b line and the "Companies switch XBRL concepts" risk), PRD FR-1.4, F4 (FR-4.1
to 4.3), F11, ADR-003. Acceptance is in section 11. Every `ingestion/` path in this file means `src/marketlens/ingestion/`.

Claude implements it after you approve it, in the steps of section 12. Where a section says "(measured)", the figure comes from
data on disk on 2026-10-08, not from memory: SEC `companyfacts` for AAPL, COST, DE, NVDA, MSFT, GOOGL, META and BRK-B fetched
through our own client (cached under `data/raw/_json/companyfacts`, git-ignored), the committed JPMorgan fixture, and the cover
tags of all 1,541 downloaded 10-Ks and 10-Qs. The scripts are throwaway files in `scratch/` and are not committed. Eight
companies are a sample, not the universe: every concept choice in section 5 is checked against all 50 in step S4.

## 1. What it does

| Piece | What | Where |
|---|---|---|
| Facts ingestion | Fetch `companyfacts` for a company, flatten it, store every 10-K and 10-Q value in `financial_facts` | `ingestion/xbrl.py` |
| Concept map | Which us-gaap (and dei) concepts make up each of 16 canonical metrics, in priority order, with units | `config/concept_map.yaml` |
| Resolution | One value per metric and fiscal period in `metrics_resolved`, with discrete quarters derived where the filer reports only year-to-date | `ingestion/metrics.py` (new, pure) |
| Fiscal fill | `filings.fiscal_year` and `fiscal_period` from the cover-page tags, falling back to the facts | `ingestion/fiscal.py` (new) |
| Operations | `job_runs`, a Celery task per company, a daily refresh, `POST /v1/admin/ingest` and the jobs endpoints | `workers/tasks.py`, `api/` |

`ingestion/fiscal.py` and `ingestion/metrics.py` are not in the TRD layout (section 2 names only `xbrl.py`); both are small enough
that they are separate modules (approved, decision 12; the TRD layout now lists both).

Volume (measured): the 8 payloads hold 18,000 rows (META) to 35,500 (DE) of us-gaap and dei facts in 10-K and 10-Q forms, 199,000
in all, of which 102,000 end on or after 2018-01-01. For 50 companies that is about 1.2 million rows, or 0.6 million from 2018.
A payload is 2.7 to 5.2 MB of JSON; the backfill downloads about 200 MB.

## 2. Public interface

```python
# ingestion/xbrl.py
FACT_FORMS = ("10-K", "10-Q", "10-K/A", "10-Q/A")
FACT_TAXONOMIES = ("us-gaap", "dei")

class Fact(BaseModel):                       # one value of the payload, flattened (frozen)
    taxonomy: str; concept: str; unit: str   # "us-gaap", "Revenues", "USD"
    value: Decimal
    period_start: date | None                # None = an instant (balance-sheet date)
    period_end: date
    accession_no: str; form: str; filed_on: date
    filing_fy: int | None; filing_fp: str | None   # the FILING's labels, not the period's (6.1)
    frame: str | None

class FlattenResult(NamedTuple):             # facts + counters of what was skipped, by reason
    facts: list[Fact]; skipped: Counter[str]

def flatten_company_facts(payload: Mapping[str, Any], *, ended_on_or_after: date) -> FlattenResult   # pure
async def store_facts(session: AsyncSession, company_id: int, facts: Sequence[Fact]) -> StoreResult  # upsert
async def ingest_company_facts(settings: Settings, ticker: str, *, start_year: int,
                               transport: httpx.AsyncBaseTransport | None = None) -> FactsResult
    # one company: fetch -> flatten -> store -> fill_fiscal_periods -> resolve -> write metrics_resolved
```

```python
# ingestion/fiscal.py (new)
class CoverTags(NamedTuple):
    document_type: str | None; fiscal_year: int | None; fiscal_period: str | None
    year_end: tuple[int, int] | None         # (month, day) of CurrentFiscalYearEndDate
def read_cover_tags(document: bytes) -> CoverTags                                       # pure
def fiscal_label(form_type: str, period_of_report: date | None, tags: CoverTags) -> FiscalLabel | None   # validates
def label_from_facts(form_type: str, rows: Iterable[tuple[int | None, str | None]]) -> FiscalLabel | None
def nominal_year_end(year_end: tuple[int, int]) -> str                                  # "MMDD" (7.5)
async def fill_fiscal_periods(session: AsyncSession, settings: Settings, company_id: int) -> FillResult
```

```python
# ingestion/metrics.py (new, pure: rows in, rows out)
RESOLVER_VERSION = "1"                       # recorded on every metrics_resolved row
def load_concept_map(path: Path) -> ConceptMap                                          # validates (section 5)
def build_calendars(filings: Sequence[FilingRow], facts: Sequence[Fact]) -> dict[int, FiscalYear]   # 6.2
def resolve_company(ticker: str, facts: Sequence[Fact], calendars: Mapping[int, FiscalYear],
                    concept_map: ConceptMap) -> ResolveResult                           # rows + warnings
```

Celery tasks and HTTP endpoints are in section 8. No new dependency: `json`, `re`, `decimal`, `datetime`, PyYAML, SQLAlchemy,
FastAPI and Celery are already in the project.

## 3. Data model

One Alembic revision, `0004`, creates three tables and adds constraints to `filings` (3.6). Names follow the existing
`ck_<table>_<name>` convention.

### 3.1 `financial_facts`: every reported value

| Column | Type | Notes |
|---|---|---|
| `id` | bigint identity, PK | |
| `company_id` | bigint, FK `companies.id` | no ON DELETE, as for `filings` |
| `taxonomy`, `concept`, `unit` | text | `us-gaap`, `Revenues`, `USD`; units as the SEC writes them: `USD`, `shares`, `USD/shares`, `pure` |
| `value` | numeric(30, 6) | parsed as `Decimal(str(x))`, never as a float; values are in base units, not thousands (measured) |
| `period_start` | date, null | null = instant |
| `period_end` | date | |
| `accession_no` | text | the filing that reported it. **Not** a foreign key to `filings`: 10-K/A and 10-Q/A are not discovered, and facts before 2019 have no row there |
| `form` | text | `10-K`, `10-Q`, `10-K/A`, `10-Q/A` |
| `filed_on` | date | the SEC gives a date here, not a time (the TRD's `filed_at` becomes `filed_on`) |
| `filing_fy`, `filing_fp` | int null, text null | the SEC's `fy` and `fp`: **the filing's** fiscal year and period, kept as delivered under names that say so (the TRD calls them `fy` and `fp`) |
| `frame` | text null | `CY2024Q3`, `CY2024`, `CY2024Q3I` (6.3) |
| `ingested_at`, `updated_at` | timestamptz | `updated_at` set when a re-pull changes `value` or `frame` |

Constraints and indexes: `UNIQUE NULLS NOT DISTINCT (company_id, taxonomy, concept, unit, period_start, period_end, accession_no)`
(PostgreSQL 15 or later; we run 16; SQLAlchemy `postgresql_nulls_not_distinct=True`), so that two instants of one filing cannot
both be stored. Without `NULLS NOT DISTINCT` the NULL `period_start` makes every instant unique and the upsert would duplicate
them. Measured: no key repeats inside any of the 9 payloads. Index `(company_id, accession_no)` for the fallback of 7.4.

### 3.2 `metrics_resolved`: one value per metric and fiscal period

A table, not the TRD's view (section 3.7 says why).

| Column | Type | Notes |
|---|---|---|
| `id` | bigint identity, PK | |
| `company_id` | bigint, FK | |
| `metric` | text | a key of `concept_map.yaml` |
| `fiscal_year` | int | from the owning filing's cover tag (6.2) |
| `fiscal_period` | text | flows: `Q1` `Q2` `Q3` `Q4` `FY`; stocks: `Q1` `Q2` `Q3` `FY` (a stock at year end is stored as `FY`; the read layer shows it as `Q4` too) |
| `period_start`, `period_end` | date null, date | start is null for stocks |
| `value` | numeric(30, 6) | |
| `unit` | text | |
| `source_concept` | text | `us-gaap:Revenues`: which candidate won |
| `source_accession` | text | the filing of the chosen fact (the 10-K for a derived Q4) |
| `source_fact_ids` | bigint[] | `financial_facts.id` of every fact used: one for a reported value, two for a difference, four for a sum. Not enforceable as a foreign key |
| `derivation` | text | `reported`, `ytd_difference` (Q2, Q3, and Q1 in 6.12), `fy_minus_9m` (Q4), `sum_of_quarters` (FY, 6.12) |
| `restated` | boolean | the chosen value differs by more than 0.1% from the earliest filing's (6.5) |
| `split_factor` | numeric(20, 10), > 0, default 1 | what a share count was multiplied by and a per-share figure divided by to reach today's basis (6.11); 1 for money and for a figure printed after every split. For a derived value, the later figure's. Migration `0005` |
| `unit_scale` | numeric(20, 0), > 0, default 1 | what a share count was multiplied by because the company filed it in thousands or millions (6.13). Migration `0008` |
| `mixed_basis` | boolean, default false | the company restated only a part of this year, so its quarters do not add up to it (6.12); set on all five rows. Migration `0008` |
| `resolver_version` | text | `RESOLVER_VERSION`, so `make reprocess` can find stale rows |
| `resolved_at` | timestamptz | |

`UNIQUE (company_id, metric, fiscal_year, fiscal_period)`. Index `(metric, fiscal_year, fiscal_period)` for cross-company compare
and `(company_id, metric, period_end)` for series. A company's rows are replaced in one transaction (delete, insert), so a
re-run is idempotent and a concept dropped from the map leaves no orphan.

### 3.3 `job_runs`

TRD columns, plus `created_at` (a queued job has no `started_at`).

| Column | Type | Notes |
|---|---|---|
| `id` | bigint identity, PK | |
| `job_type` | text | `company_facts` in W3b |
| `params` | jsonb | `{"ticker": "AAPL", "start_year": 2019}` |
| `status` | text | CHECK in `queued`, `running`, `succeeded`, `failed`, `skipped` |
| `attempt` | int | 0 when queued; Celery's retry count + 1 while running |
| `created_at`, `started_at`, `finished_at` | timestamptz | |
| `error` | text null | `<ExceptionName>: <message>`; CHECK: only with status `failed`, as for `filings.error` |
| `stats` | jsonb | counts: facts fetched, stored, skipped by reason; filings labelled by tag and by facts; metric rows written; warnings (6.10) |
| `celery_task_id` | text null | |

Index `(job_type, status, created_at)`.

### 3.4 `filings`: constraints only (no new column)

```sql
ALTER TABLE filings ADD CONSTRAINT ck_filings_fiscal_period_known
  CHECK (fiscal_period IS NULL OR fiscal_period IN ('Q1', 'Q2', 'Q3', 'FY'));
ALTER TABLE filings ADD CONSTRAINT ck_filings_fiscal_period_matches_form
  CHECK (fiscal_period IS NULL OR (form_type IN ('10-K', '10-Q') AND (form_type = '10-K') = (fiscal_period = 'FY')));
ALTER TABLE filings ADD CONSTRAINT ck_filings_fiscal_year_plausible
  CHECK (fiscal_year IS NULL OR fiscal_year BETWEEN 2000 AND 2100);
```

The existing `fiscal_year_and_period_together` stays. Values seen in the 1,453 tagged documents (measured): `Q1` 356, `Q2` 392, `Q3` 354, `FY` 351 and no `Q4`, which is the "real values" STATUS waited for. Existing rows are all NULL, so the migration cannot fail.

### 3.5 Hypertable or not: no

`financial_facts` and `metrics_resolved` are plain tables.

- **Size.** About 1.2 million rows and well under 500 MB with indexes. TimescaleDB pays off from tens of millions of rows or a
  retention policy; neither is near. ADR-002 chose hypertables for prices and indicators, which are append-only by date.
- **The time column is the wrong one.** Chunking would be by `period_end`, but rows arrive in filing order: every 10-K re-reports
  two prior years, so inserts and upserts keep landing in old chunks. Chunk pruning and compression, the reasons to use one,
  would barely apply, and updating a compressed chunk is slow.
- **Constraints.** A hypertable's unique index must contain the partition column. Ours does (`period_end`), but the upsert and
  `NULLS NOT DISTINCT` are one more thing to get right for no gain, and `create_hypertable` is not something Alembic
  autogenerate understands.
- **Access pattern.** Queries are `company + concept + period`: a b-tree prefix, not a time-range scan.

Revisit above about 50 million rows (a few hundred companies with all taxonomies), or if a retention policy appears.

### 3.6 Migration `0004`, described

Upgrade: create `financial_facts`, `metrics_resolved`, `job_runs` with the constraints above; add the three `filings` CHECKs.
Downgrade: drop the three CHECKs, then the three tables (no data outside them depends on them). Written in step S1 with the models
in `db/models/` (`financial_fact.py`, `metric.py`, `job_run.py`) and tested against the real Postgres like the W2 migrations.

### 3.7 Differences from the TRD (accepted; the TRD and PRD were edited on 2026-10-08)

1. **TRD 3, "Rules that matter: Fiscal periods"** says to use the `fy` and `fp` fields from XBRL. In `companyfacts` they describe the
   filing, not the period (6.1), so that rule is wrong for facts. Proposed text: "A fact's period comes from its start and end
   dates and the company's fiscal calendar; fiscal labels come from the cover-page tags of the filing that owns the period."
2. **`metrics_resolved`** is a table (your instruction for this step), not a view. Resolution needs Python (derived quarters,
   per-company overrides, flags) and the PRD asks that every value link to its source; a table holds that provenance and can
   be tested row by row.
3. **`financial_facts`**: `fy`, `fp` renamed `filing_fy`, `filing_fp`; `filed_at` becomes `filed_on` (a date); `accession_no` is not
   a foreign key; `id` is added.
4. **`job_runs`**: `created_at` added.
5. **TRD 4** says "flatten every fact": we keep us-gaap and dei in four forms (4.2), which is all a core metric can come from.

## 4. companyfacts ingestion

### 4.1 What the payload is (measured)

`GET /api/xbrl/companyfacts/CIK##########.json` returns `{cik, entityName, facts: {taxonomy: {concept: {label, units: {unit: [fact]}}}}}`.
A fact is `{start?, end, val, accn, fy, fp, form, filed, frame?}`:

- It has only non-dimensional facts: the consolidated totals, no segment or class breakdowns. Company extension concepts are
  absent. So a metric a filer reports only under its own concept is a gap, not an error.
- The same period appears once **per filing that reports it**, with the same value (the next 10-K and two 10-Qs repeat it as a
  comparative). In the JPMorgan fixture 54 of its periods repeat; in AAPL 46 of 57 revenue periods do.
- `fy` and `fp` are the filing's. `frame` is on at most one of the repeats.
- Forms other than 10-K and 10-Q are in it: 8-K (AAPL 1,118 rows), DEF 14A, 424B2, S-1.
- Values are base units. `fy` can be null (15 of the fixture's 205 rows, all in DEF 14A and 424B2 forms).
- No key `(concept, unit, start, end, accn)` repeats, in any of the 9 payloads.
- The existing client already has `EdgarClient.get_company_facts(cik)` (shared token bucket, retries, disk cache with a one-hour
  TTL). Nothing in the client changes.

### 4.2 Flatten (`flatten_company_facts`, pure)

1. Keep taxonomies in `FACT_TAXONOMIES` and forms in `FACT_FORMS`. Count the rest as skipped by reason (`taxonomy`, `form`).
2. A row needs a numeric `val` (not a bool), an ISO `end`, an `accn` matching `^\d{10}-\d{2}-\d{6}$`, a `form` and a `filed`.
   `start`, `fy`, `fp` and `frame` are optional. A bad row is counted (`malformed`) and skipped; only a payload without a `facts`
   mapping raises (`FactsPayloadError`, a `MarketLensError`).
3. `Decimal(str(val))` for floats, `Decimal(val)` for ints.
4. Keep `period_end >= date(start_year - 1, 1, 1)`: the year before `start_year` stays for comparatives and the derivations of 6.7.
   Default `start_year` is 2019, the `DISCOVER_FROM` year of `filings`.
5. Exact duplicates (same natural key) cannot occur (4.1); if one does, the later-listed row wins and `duplicate` is counted.

### 4.3 Store (`store_facts`)

One transaction per company. Batches of 2,000 rows (asyncpg allows 32,767 bound parameters; a row is about 14).
`INSERT ... ON CONFLICT (natural key) DO UPDATE SET value, frame, filing_fy, filing_fp, updated_at ... WHERE
financial_facts.value IS DISTINCT FROM EXCLUDED.value OR financial_facts.frame IS DISTINCT FROM EXCLUDED.frame`. The frame check
matters: the SEC attaches a frame to an old row later (the AAPL quarter below got its frame in a filing a year after it).
Nothing is deleted: a fact missing from a later payload stays.

### 4.4 When it runs

- On demand: the admin endpoint (section 8), for any tickers; this is the backfill (50 requests and about 200 MB, a few minutes at the shared rate).
- Daily 04:00 UTC (TRD 4): the companies with a 10-K or 10-Q whose `filing_date` is in the last 7 days. It runs after the 03:00
  `daily-filings` chain, so the fiscal fill of 7.3 finds the new documents on disk.
- Sundays 04:30 UTC, every company (decision 10; now in the TRD). 10-K/A and 10-Q/A are not discovered (`filings` does not store
  them), yet an amendment is where a restated value comes from; 50 requests a week is nothing.

## 5. `concept_map.yaml`

```yaml
version: 1
metrics:
  revenue:
    label: Revenue
    kind: flow            # flow = a duration (income and cash-flow statements); stock = an instant (balance sheet)
    unit: USD             # USD | shares | USD/shares: facts in any other unit are ignored for this metric
    additive: true        # a discrete quarter may be derived by subtraction (6.7); false for per-share and weighted figures
    choice: period        # period (default): the first concept with a value, period by period; company: one concept for a company's whole series (6.6)
    concepts:             # priority order; "taxonomy:Concept"
      - us-gaap:Revenues
      - us-gaap:RevenueFromContractWithCustomerExcludingAssessedTax
      - us-gaap:RevenueFromContractWithCustomerIncludingAssessedTax
      - us-gaap:SalesRevenueNet
overrides:                # per company, by ticker (the TRD's per-company overrides)
  NVDA:
    capex: {mode: prepend, concepts: [us-gaap:PaymentsToAcquireProductiveAssets]}   # mode: replace | prepend
```

`load_concept_map` validates with pydantic at load: a known `kind` and `unit`, at least one concept, each concept
`taxonomy:Name` with taxonomy in `FACT_TAXONOMIES`, no duplicate within a metric, overrides naming a known metric. A test checks
that override tickers are in `universe.yaml`.

### 5.1 The metrics

FR-4.1 names 15 (its "dividends" became two metrics, decision 4); I add `diluted_shares` (EPS needs it, and shares outstanding has
gaps, below) and `cost_of_revenue` (decision 6), making 18. Every metric is a **reported** figure: nothing is computed from other metrics.

| Metric | Kind | Unit | Additive | Concepts, in order |
|---|---|---|---|---|
| `revenue` | flow | USD | yes | `Revenues`, `RevenueFromContractWithCustomerExcludingAssessedTax`, `...IncludingAssessedTax`, `SalesRevenueNet` |
| `cost_of_revenue` | flow | USD | yes | `CostOfRevenue`, `CostOfGoodsAndServicesSold` (reported only; in AAPL, COST, NVDA, MSFT, GOOGL, META of the 8, measured) |
| `gross_profit` | flow | USD | yes | `GrossProfit` (reported only: a gap where the filer prints no gross-profit line, decision 6) |
| `operating_income` | flow | USD | yes | `OperatingIncomeLoss` |
| `net_income` | flow | USD | yes | `NetIncomeLoss` (attributable to the parent; `ProfitLoss` includes minority interests and is a different quantity, so it is not a fallback) |
| `eps_diluted` | flow | USD/shares | **no** | `EarningsPerShareDiluted` |
| `diluted_shares` | flow | shares | **no** | `WeightedAverageNumberOfDilutedSharesOutstanding` |
| `operating_cash_flow` | flow | USD | yes | `NetCashProvidedByUsedInOperatingActivities` |
| `capex` | flow | USD | yes | `PaymentsToAcquirePropertyPlantAndEquipment`, `PaymentsToAcquireProductiveAssets` (positive, as reported) |
| `rnd_expense` | flow | USD | yes | `ResearchAndDevelopmentExpense` |
| `dividends_per_share` | flow | USD/shares | yes | `CommonStockDividendsPerShareDeclared`, `CommonStockDividendsPerShareCashPaid` (declared per share) |
| `dividends_paid` | flow | USD | yes | `PaymentsOfDividends`, `PaymentsOfDividendsCommonStock` (total, from the cash-flow statement, positive as reported) |
| `total_assets` | stock | USD | | `Assets` |
| `total_liabilities` | stock | USD | | `Liabilities` |
| `shareholders_equity` | stock | USD | | `StockholdersEquity`, `StockholdersEquityIncludingPortionAttributableToNoncontrollingInterest` |
| `cash` | stock | USD | | `CashAndCashEquivalentsAtCarryingValue`, `CashCashEquivalentsRestrictedCashAndRestrictedCashEquivalents` |
| `long_term_debt` | stock | USD | | `LongTermDebtNoncurrent`, `LongTermDebt` |
| `shares_outstanding` | stock | shares | | `choice: company`: `us-gaap:CommonStockSharesOutstanding`, else `dei:EntityCommonStockSharesOutstanding` (6.6) |

Dividends: two metrics, declared per share and total paid (decision 4). Shares outstanding: the period-end `us-gaap` count; the `dei`
cover count only for a company with no `us-gaap` series at all, and then for its whole series, so a series never mixes the two dates
(decision 5). The consequence is a thin series, not a mixed one, for DE (3 `us-gaap` rows since 2023) and NVDA (7).

### 5.2 What the 8 payloads show about gaps (measured, facts since 2023)

| Finding | Consequence |
|---|---|
| `Revenues` in COST, DE, NVDA, GOOGL, BRK-B; the contract-revenue concept in AAPL, MSFT, META, COST, GOOGL, BRK-B; `SalesRevenueNet` in none after 2023 | the order matters, and both concepts are needed |
| `GrossProfit` only in AAPL, NVDA, MSFT | `gross_profit` is a gap for 5 of 8, accepted in v1; `cost_of_revenue` is stored as its own reported metric, and nothing computes gross profit from it (decision 6) |
| `OperatingIncomeLoss`: DE has 8 rows, BRK-B none | financials and insurers have gaps by nature |
| NVDA has no `PaymentsToAcquirePropertyPlantAndEquipment`; it uses `PaymentsToAcquireProductiveAssets` | the second candidate is needed, as a company override or in the shared list |
| `CommonStockSharesOutstanding`: AAPL, COST, MSFT, GOOGL have it; DE 3 rows, NVDA 7, META and BRK-B none. `dei:EntityCommonStockSharesOutstanding`: AAPL, COST, DE, NVDA, MSFT, none for GOOGL, META, BRK-B (multi-class cover counts carry a class dimension, which `companyfacts` drops) | `shares_outstanding` is a gap for META and BRK-B, accepted: no row, with the reason `no_series` in the coverage table, and no cover-text parser (decision 5); `diluted_shares` is the usable series there |
| `LongTermDebtNoncurrent` and `LongTermDebt`: none in DE or BRK-B | gap, or an override found in S4 |
| `NetCashProvidedByUsedInOperatingActivitiesContinuingOperations` and `RevenueFromContractWithCustomerIncludingAssessedTax` appear in none of the 8 | the first is dropped from the list; the second stays for the 42 companies not sampled |

A gap is a missing row, never a zero or a guess. `scripts/facts_coverage.py` (a hand-run tool, in the TRD's `scripts/`) prints the
company-by-metric table of which fiscal years resolved and which concept won; step S4 runs it over all 50 and fixes the map.

### 5.3 Which concept won, and continuity

Per company and metric, `job_runs.stats` records `concept_usage` (how many periods each concept supplied). When two candidates both
have a value for a period and differ, the lower-priority one is dropped and `concept_conflict` is counted (measured: DE `Revenues`
24,082 M against `SalesRevenueNet` 21,489 M for fiscal 2007, the first being total revenues; MSFT fiscal 2016 contract revenue
91,154 M against 85,320 M; priority order picks the right one in both). The TRD risk "companies switch XBRL concepts" gets a
continuity check in the coverage script: an annual `revenue` or `net_income` that moves by more than 60% year on year is listed
for reading. The 60% is a first guess.

## 6. Resolution rules

### 6.1 Periods come from dates, not from `fy` and `fp`

`fy` and `fp` are the **filing's** labels. AAPL's first quarter of fiscal 2019 (2018-09-30 to 2018-12-29, the same revenue) appears in
four filings with `(fy, fp)` = (2019, Q1), (2019, FY), (2020, Q1), (2020, FY); only the last carries a frame (`CY2018Q4`), and
COST's 16-week fourth quarter of fiscal 2020 (2020-05-11 to 2020-08-30, 53,383 M) arrives in the 10-K with `fp = FY` and frame `CY2020Q3`.
(measured) Grouping by `fy`/`fp` would merge four different things. So:

- A fact's **period** is `(period_start, period_end)`, or `period_end` alone for an instant.
- Its **fiscal label** is that of the filing that *owns* the period (6.2), taken from `filings` and ultimately from the cover tags.
  `filing_fy` and `filing_fp` are stored but never used to label a period.

### 6.2 The fiscal calendar

For each company and fiscal year, from `filings` (10-K and 10-Q rows with a fiscal label and a `period_of_report`):

```
FiscalYear(fy) = { Q1_end, Q2_end, Q3_end, FY_end, FY_start }
```

`Qn_end` and `FY_end` are the `period_of_report` of the 10-Q or 10-K labelled `fy`/`Qn` or `fy`/`FY`. `FY_start` is the start of
the longest duration fact in the 10-K's own accession that ends at `FY_end` (49 to 53 weeks), else the previous `FY_end` plus a
day. A fiscal year with no 10-K in `filings` has no `FY_end`; one with a 10-K but fewer than three 10-Qs (the first year of
discovery) resolves its `FY` and the quarters it has, and no `Q4`. Two filings with one label: the later `filing_date` wins and
`duplicate_label` is counted (a transition-period 10-KT would show up here).

**Why the calendar and not durations in days.** Quarters are 12 or 16 weeks at Costco (84 and 112 days), years are 52 or 53
weeks at AAPL, COST, NVDA and DE. A rule like "a 3-month fact has 80 to 100 days" misreads Costco. Dates from the filer's own
filings are exact, and the sample shows it works exactly: all 442 year-to-date (6- and 9-month) facts of 8 companies start on the
fiscal year's start date, and all 402 discrete quarters start the day after the previous balance-sheet date. The tolerance is 0
days; a fact that does not match is counted as `odd_period` and skipped.

### 6.3 Shapes

For a fact ending at `e`, let `p` be the calendar period ending at `e` (`Q1`..`Q3`, or `FY`):

| Fact | Condition | Shape |
|---|---|---|
| instant | `period_end == e` | **stock** at `p` |
| duration | `start == FY_start` | **cumulative** to `p` (`C1` = Q1, `C2` = six months, `C3` = nine months, `C4` = year) |
| duration | `start == end(previous period) + 1 day` | **discrete** `p` (`Q1`, `Q2`, `Q3`, or `Q4` when `p` is `FY`) |
| duration | both hold (Q1: year start is the previous year's end plus a day) | cumulative `C1` and discrete `Q1` |
| anything else | | `odd_period`, skipped |

`frame` does not select anything (it is on one fact per period, and only on discrete quarters, years and instants, never on 6- or 9-
month facts: measured on 5 companies). It confirms: `CYyyyyQn` means discrete, `CYyyyy` a year, `CYyyyyQnI` an instant. If a
frame contradicts the date-derived shape, the fact is skipped as `shape_conflict`. It also gives the calendar quarter for
cross-company comparison later (COST's fiscal quarter ending in November is `CY...Q4`; MSFT's ending in September is `Q3`).

An instant of the cover page (`dei:EntityCommonStockSharesOutstanding`) is dated at the cover date, weeks after the period. It is
owned by its **accession**: the period is the owning filing's `period_of_report`, and the fact's own date stays in `financial_facts`.

### 6.4 Repeats: the latest value, cited to the filing that first printed it

Per `(company, concept, unit, period)` take the facts in filing order (`filed_on`, `accession_no`) and group their raw values into
**runs of exactly equal values**. The value is the last run's, a later filing being a restated comparative or a plain repeat and so
the company's latest word. The **citation** (`source_accession`, `source_fact_ids`) is the earliest filing of that run: the first
filing that printed the number. A value moves to a later filing only when it changes, so MSFT's net income for fiscal 2024 is cited
to its own 10-K and not to the one of 2026 that repeated it (changed 2026-10-09: 17,121 of 25,607 citations moved). Runs are built
on raw values, so a split, which changes the raw value, ends a run and the citation is a filing that prints the number shown
wherever one does. History stays in `financial_facts`.

### 6.5 Restatements and rounding

Differences between filings for one period are mostly rounding: of 195 differing consecutive pairs of filings in five companies' net
income and revenue (measured), 159 differ by under 0.1%, because later filings round to millions (DE, the quarter ended 2010-04-30:
net income 547.5 M, then 548 M). So a value is **restated** only when a filing changes the value of the one before it by more than 0.1% of it, and no split
explains the change (2026-10-09; before, it compared only the first and the last, and counted a split). Across a split both figures
are first moved to today's basis (6.11) and then compared with the rounding of the split added: half a cent for a per-share
figure, half a million for a share count, each scaled by the split factor of its filing, since a figure printed to the cent and
divided by ten is not the one a later filing prints (0.174 and 0.17). Real ones exist: AAPL's quarter ended 2009-06-27, net income 1,229 M in the 10-Q of July 2009 and 1,828 M in the 10-Q of
July 2010 (a retrospective accounting change). The flag also
catches bad source data: NVDA's 10-K filed 2018-02-28 gives net income 583 M for 2017-01-30 to 2017-07-30, a six-month context
with what looks like a quarterly number, and the 10-Q of 2018-08-16 gives 1,091 M. "Latest filed" picks the right one there by
luck, and `restated = true` is what makes it findable.

### 6.6 Which concept

For each metric and period, the first concept of the (overridden) list that has a value in the metric's unit after 6.4. The
choice is per period (`choice: period`), so a company that moved from `SalesRevenueNet` to the contract-revenue concept has one
continuous series. A metric with `choice: company` takes **one** concept for every period of a company's series, so its definition
never changes in the middle of it; it is used where the concepts are different measures, not different names of one measure
(changed 2026-10-09, after the backfill showed 27 company series that switched definition 134 times, e.g. cash without and then
with restricted cash, or equity without and then with noncontrolling interests):

- `by: coverage` (the default): among the concepts that have a value for the company's **newest period**, the one with a value
  for the most periods of its calendar, ties going to the order of the map (2026-10-09: the first version took the fullest series and
  lost the newest values of GOOGL's long-term debt, INTC's cash and KO's long-term debt; losing 2019 is better than losing the latest
  quarter). The periods another concept has and the chosen one lacks are lost, and are counted (`ResolveResult.lost_periods`, the
  `periods_lost` warning). A choice that differs from the concept the company's stored rows were built from is counted as
  `concept_choice_changed` and logged with both concepts, so a new filing cannot flip a whole series unseen. Used by `cash`,
  `shareholders_equity`, `long_term_debt`, `shares_outstanding`, `dividends_paid` and (2026-10-09, second round) `dividends_per_share`: declared and paid per share are different measures, and a year with paid quarters and a declared total (LLY, COP 2019) did not add up. Broadcom prints total dividends (common plus
  preferred, `PaymentsOfDividends`) cumulatively and the common-only figure by quarter, so with a choice per period its second and
  third quarters were common-only and each year 149 M short.
- `by: order`: the first concept that has **any** value. No metric uses it now; `shares_outstanding` did (decision 5 of 2026-10-08:
  the cover count only for a company with no period-end count), and was changed by Savya on 2026-10-09 because DE had 3 of 31 periods
  of a period-end series (LIN 4, NVDA 8, NEM 8, JPM 8) where the cover count had all of them.
- **Shares outstanding refer to different dates.** A period-end count is as of the period end; a cover count (`dei`) is as of the
  cover date, weeks later. Whichever series a company gets, each row says which date it is: the row's first source fact is the count
  and its `financial_facts.period_end` is the date the count refers to (the row's own `period_end` stays the fiscal period end).
  `scripts/facts_coverage.py` lists the median and the largest lag per company.

A company with none of the concepts gets no rows and the reason `no_series`.
Facts in another unit are ignored and counted once per concept as `unit_mismatch` (Costco tagged some EPS facts `pure` in 2008-2010;
3 of its 11 such periods have no `USD/shares` twin).

### 6.7 Discrete quarters (flows)

Many statements are year-to-date only: cash flow items in particular (measured: in the 10-Qs of AAPL, DE, COST and NVDA, operating
cash flow is a first-quarter, six-month and nine-month figure, with at most one stray discrete quarter each; MSFT also gives
discrete second and third quarters, 28 of its 41). For flow metric `m`, fiscal year `y`:

| Row | Reported | Derived |
|---|---|---|
| `Q1` | discrete `Q1` (= `C1`) | |
| `Q2` | discrete `Q2` | `C2 - C1`, `ytd_difference` |
| `Q3` | discrete `Q3` | `C3 - C2`, `ytd_difference` |
| `Q4` | discrete `Q4` (a 10-K fact from `Q3_end + 1` to `FY_end`) | `C4 - C3`, `fy_minus_9m` |
| `FY` | `C4` | |

- **Reported wins over derived.** The filer's own number is a fact; the difference is arithmetic. When both exist and differ by
  more than rounding (0.1% plus one unit), the reported one is kept and `derivation_conflict` is counted.
- **Both operands must come from one concept** (the first concept that has both, in map order).
- **Non-additive metrics** (`eps_diluted`, `diluted_shares`; `additive: false`) are never derived: a year's EPS is not nine months'
  EPS plus a quarter's. Their Q4 exists only when a 10-K reports it.
- **Recent 10-Ks often omit Q4**, since quarterly data stopped being required: AAPL's 10-K of 2025 has no discrete Q4 (measured). Worked example:
  fiscal 2025 revenue 416,161 M (10-K, accession 0000320193-25-000079, 2024-09-29 to 2025-09-27) minus nine-month 313,695 M (the
  latest filing that repeats it, 0000320193-26-000020) gives Q4 102,466 M, `fy_minus_9m`, `source_fact_ids` of both.
- **Stocks** have no derivation: Q1 to Q3 from the 10-Qs, `FY` from the 10-K.
- A derived value always says so (`derivation`). The PRD's acceptance for F4 ("every displayed value matches the XBRL fact
  exactly") cannot hold for these, so the API shows the flag (decision 3).

**A difference is refused when it cannot be trusted (added 2026-10-09).** A quarter derived by subtraction is not stored, and a
warning is counted, when:

- `derived_impossible`: the result is below zero for a metric marked `non_negative` in the concept map (revenue, cost of revenue,
  R&D, capex, dividends per share, dividends paid). The backfill had ten such rows (GE revenue for the fourth quarter of 2022 at
  -12.1 bn, TJX dividends paid -0.25 M).
- `derived_basis`: one operand was revised by a filing that came *after* the other was last printed, by more than `RECAST_TOLERANCE`
  (5%) of the result. A recast (discontinued operations, a change of accounting) is applied to the figures a later filing prints, and
  the year is printed again in the 10-K two years on while the nine months are last printed in the third quarter of the next; so
  the two can be on different bases and the difference is the recast, not the quarter. Splits are not in this test: the figures are
  already moved to one basis (6.11) and a split is not a revision (6.5). 5% is a parameter, not a measurement: at 0.1% it refuses 185
  of 8,129 differences, at 5% 125, at 20% 82; of the 107 differences in company-years where the four quarters do not add up to the
  year, it catches 47, 34 and 27.

Where a reported discrete quarter exists, the refused difference costs nothing and is not counted, and it is no longer compared with
the reported one for `derivation_conflict`. A value is better missing than wrong.

**A cumulative figure below its own quarters is refused (added 2026-10-09, second round).** For a metric marked `cumulative_floor`
(`dividends_per_share`), a year or year-to-date figure smaller than the sum of the discrete quarters reported inside it, by more than
1% and half a cent a quarter, is not stored, and nothing is derived from it; the quarters themselves stay. It is recorded in
`ResolveResult.cumulative_refusals`, counted as `cumulative_refused` and logged as `cumulative_below_quarters` with the ticker, the
period, the value and the sum. Visa tags its quarterly rate (0.25) for the year and the nine months, so its years and derived fourth
quarters go; CVX's six-month figure (1.19 against 2.38) goes; NEE's years 2019 and 2020 (1.25 against 1.2875) go because a fourth
quarter taken from a later 10-Q is 0.35 where the 10-K says 0.31, which the rule cannot tell from a wrong year. It cannot see a year
with no reported quarter to compare (Visa 2021, 0.32). Section 6.12 settles all three.

### 6.8 Fiscal years that are not calendar years

Labels are the filer's own, from the tags (7), and there is no rule to recompute them: NVDA's year ended 2025-01-26 is fiscal 2025,
its first quarter of fiscal 2027 ends in April 2026; Target-style filers name the year by its starting calendar year, Walmart-style
by its ending one. A test pins five cases (AAPL, COST, DE, NVDA, MSFT) from the fixtures. Cross-company comparison by fiscal label
compares different calendar months; by `frame` it compares calendar quarters. W3b stores both and decides neither; `/v1/financials/compare`
chooses later.

### 6.9 Units

`USD` for money, `shares`, `USD/shares`. Values are in base units already (measured), so nothing is scaled, except some share counts (6.13). Signs are as reported (capex
positive). A metric accepts only its `unit`; foreign-currency units (`EUR`) are ignored the same way. `pure` is not accepted for any metric
in W3b.

### 6.10 Warnings

Counters in `job_runs.stats.warnings`: `odd_period`, `shape_conflict`, `unit_mismatch`, `concept_conflict`, `derivation_conflict`,
`duplicate_label`, `restated` (a count, not a fault), `no_calendar` (a company whose filings have no fiscal labels yet),
`derived_basis`, `derived_impossible`, `cumulative_refused` and `cumulative_below_quarters` (figures and derived quarters refused, 6.7), `periods_lost` and `concept_choice_changed` (6.6),
`mixed_basis` and `quarterly_rate_refused` (6.12), `share_count_rescaled` (6.13). None
raises; the task succeeds with warnings, and the coverage script lists them.

### 6.11 Stock splits (added 2026-10-09)

Per-share figures and share counts are printed on the basis that stood on the filing's date, and companyfacts keeps each filing's
figure, so one period appears on several bases: NVIDIA's fiscal 2023 quarters read 0.64, 0.26 and 0.27 in their 10-Qs and its year
0.17 in the 10-K of 2025, after the 10-for-1 split of June 2024. Mixed, they make an annual EPS smaller than a quarter's and a
fourth quarter of dividends of -0.104.

`config/splits.yaml` lists every split of the universe since 2018: ticker, ex-date, ratio (`new:old`, so "1:8" is a reverse split)
and the accession of the first filing that prints prior periods at the new basis. The 14 events were found in the stored facts
(consecutive filings of one period whose values differ by a split ratio) and checked against an independent list (Yahoo Finance);
the entries of the second list that no filing supports (GE, RTX and MRK price adjustments for spin-offs and a merger) are left out and
named in the file.

For a metric whose unit is `shares` or `USD/shares`, the resolver moves each chosen value to today's basis:

- **The key is the filing date.** Take the candidates of a slot in filing order; the *final run* is the last stretch of filings whose
  raw values are exactly equal. The factor is the product of the multipliers of all splits whose ex-date is after the filing date
  of the earliest filing in that run, never after the period end. A filing made on or after an ex-date already prints the new basis.
- **Direction.** A share count is multiplied by the factor, a per-share figure divided by it. A reverse split is a factor below 1.
- **Derived quarters** difference figures that are already on the same basis, so a fourth quarter is never a mixture.
- The raw figure stays in `financial_facts`; `metrics_resolved.split_factor` says what was applied, and `source_fact_ids` names the facts.
- Rounding: a per-share figure printed to the cent and divided by a split is not the figure a later filing prints (NVIDIA 0.17 against
  1.74 / 10 = 0.174). The resolver picks one value for a slot and does not average them, so the choice of filing decides the digits.

`RESOLVER_VERSION` is "3" since 6.12 and 6.13. `restated` ignores a split (6.5) and the citation is the first filing of the final run (6.4).

**A split the table lacks fails the run (2026-10-09).** After the resolve and before any row is replaced, `ingest_company_facts` runs
the detection on the company's own facts (`metrics.detect`, the same code as the script). If it finds a split with no entry in the
table (same ticker and ratio, ex-date between the last filing at the old basis and the first at the new one) it raises
`UnlistedSplitError`, and the transaction rolls back: nothing is stored, and the `job_runs` row is `failed` with an error such as
`UnlistedSplitError: NVDA: split not in config/splits.yaml: 10x with the old basis last printed on 2024-05-29 and the new basis first
on 2024-08-28 (0001045810-24-000264, 36 periods); add it with its ex-date (between those dates)`. The check is inside every facts job,
so the weekly full refresh runs it for all 50 companies and the daily one for those with a new filing. The job fails every run until the
split is added to `config/splits.yaml` and the image rebuilt (the table is copied into it); the old rows stay, consistent, on the old basis.

Two hand-run checks sit next to `scripts/facts_coverage.py`: `scripts/detect_splits.py` finds the splits in the stored facts (both
directions) and fails if they disagree with `config/splits.yaml`, or an ex-date is not between the last filing at the old basis and
the first at the new one; `scripts/check_invariants.py` also lists dollar series with three or more values that are exact multiples of 100 M (a figure printed rounded to 0.1 bn is wrong and no sum check sees it); each flagged series is read once and its verdict kept in the script, and an unread one fails the check. It checks that Q1 + Q2 + Q3 + Q4 = FY for additive flows (reported quarters
only, then derived ones included), lists every failure by company-year, and counts stored Q4 rows of balance-sheet metrics (none: the
API serves the FY balance as Q4, W5). It also lists share counts at the wrong scale (6.13).

### 6.12 A year and its quarters (added 2027-01-02)

A filing often prints some periods of a year again and not the others. The latest value of each period (6.4) can then be from two
bases, and the four quarters are not the year. In the data of `v0.2.1` this was so for 11 of 2,502 company-years with all five values.

After the values of a year are chosen, for an additive flow:

1. **A quarter printed rounded to 0.1 bn** gives way to the exact difference of the cumulative figures around it (6.7), if the two are
   at most 50 M apart and the difference is not round too. Cisco prints 1,500 M, and 1,520 M and 3,041 M around it: 1,521 M.
2. **If the four quarters are not the year** (by more than 0.05% and 3 M, or 2 cents a share), the first of these that applies is taken:
   - *The sum of the quarters*, if one filing prints all four with their latest values, and later than any figure for the year, under the
     same concept. General Electric's cost of revenue of 2020: 57,871 M, not 60,421 M. `sum_of_quarters`, cited to that filing.
   - *One filing*, the newest that prints the four quarters and the year so that they add up, if its year is still the latest one. All five
     values then come from its concept. Marathon Petroleum's revenue of 2019 in the 10-K of 2021.
   - *Newer differences*: a quarter last printed before both cumulative figures around it were revised is their difference, and the first
     quarter is the six months minus the second. Taken only if the year then adds up. McDonald's revenue of 2019, Morgan Stanley's of
     2020, Merck's R&D of 2020.
3. **If none applies**, the five values stay, each the latest filed, with `mixed_basis`, and the pages say so. Six company-years: General
   Electric's revenue and net income of 2021 and 2022 and its capital expenditure of 2021, and Morgan Stanley's revenue of 2019. The year was restated and its quarters
   were not printed again. Hiding either would lose a figure that is right on its own basis.

A year refused as below its quarters (6.7) also goes through this: *one filing* brings NextEra's years 2019 and 2020 back with the fourth
quarter of the same 10-K, and the *sum of the quarters* gives Visa's 2019 and 2020. **A habit is believed:** if two refused years of a
company equal their own first quarter, its other reported years without four quarters are left out too (`quarterly_rate_refused`), which
is Visa's 0.32 for 2021. A value is better missing than wrong.

The proof of each way is that the result adds up, so a wrong set of figures is not taken for a right one.

**A company that changes its tag** and restates older years under the new one has its newest figures under a concept that comes later in
the map. General Electric did so with capital expenditure in July 2023: its 10-K of 2025 prints 662, 862 and 1,032 M for 2022 to 2024
under `PaymentsToAcquireProductiveAssets`, and the map's first concept still had 1,371 M for 2022. An override puts the new tag first for
GE. No other company and metric had a newer figure under another concept (all 50 companies, 2027-01-02).

### 6.13 Share counts filed in thousands or millions (added 2027-01-02)

McDonald's tags 751.8 diluted shares for 2021, because its statement is in millions; 17 of its 33 counts are so, and 4 of
ConocoPhillips' 32 are in thousands. `diluted_shares` is multiplied by 1,000 or 1,000,000 only on proof, and `unit_scale` says by what:

- net income / diluted EPS of the same period is within 5% of the multiplied count; or
- there is no EPS for the period, and the year beside it has the same scale proved and a count within 25% (ConocoPhillips, 2018).

The same count in shares in one filing and in millions in the next is no restatement (6.5).

A count that nothing proves stays as filed. `scripts/check_invariants.py` lists each one that is a hundred times or more away from net
income / diluted EPS, or, without an EPS, from the middle value of the company's own counts.

## 7. Fiscal year and period on `filings`

### 7.1 The cover tags (measured, 1,541 documents)

The tags are in the inline XBRL cover page, usually in the hidden `ix:header`, which `visible_text` drops, so they are read from the
raw bytes with a regular expression, not from the visible text. In the first 4 MB of each document:

| Tag | Present | Values |
|---|---|---|
| `dei:DocumentFiscalYearFocus` | 1,453 of 1,541 (94.3%) | four digits, 2018 to 2027 |
| `dei:DocumentFiscalPeriodFocus` | 1,453 | `Q1` 356, `Q2` 392, `Q3` 354, `FY` 351; **no `Q4`** |
| `dei:CurrentFiscalYearEndDate` | 1,453 | four display forms: `--12-31` (486), `12/31` or `1/31` (567), `12-31` (55), a month name and day (345; sometimes with a no-break space or `&#160;`) |

The 88 without: 84 were filed in 2019 (39 10-Ks, 45 10-Qs, before inline XBRL), 4 in 2020-2021; whole-file search finds none. Real
cases among the fixtures: `rtx-10k-2020-02-06` has a document type and no fiscal tags (partial), and ten older fixtures have none.

### 7.2 Reading (`read_cover_tags`)

Search the first 4 MB of the bytes for `<ix:nonNumeric ... name="dei:Tag" ...>content</ix:nonNumeric>` (any attribute order, case
ignored), strip tags from the content, `html.unescape`, replace no-break spaces, trim. `fiscal_year`: four digits or None.
`fiscal_period`: trimmed, upper-cased. `year_end`: first `--MM-DD`, then `M/D` or `MM/DD`, then `MM-DD`, then a month name and a day; a
failure gives None, never an exception (1,453 of 1,453 parse). Pure: bytes in, tuple out.

### 7.3 Validation and mapping (`fiscal_label`)

A label is accepted only if all of these hold, else the tags are ignored for that filing (and the fallback of 7.4 runs):

1. both fiscal tags are present, or neither (the existing both-or-neither CHECK);
2. a 10-K gets `FY`, and a `Q4` on a 10-K is mapped to `FY` (COST's 10-K of 2019 is `Q4` in `companyfacts`; the 10-K tags
   never say it); a 10-Q must be `Q1`, `Q2` or `Q3`; anything else, including any other value on a 10-K, is rejected and counted `fiscal_tag_mismatch`;
3. `|fiscal_year - year(period_of_report)| <= 1`.

### 7.4 Fallback: the facts' own labels

For a filing whose tags are missing or rejected, take the most common `(filing_fy, filing_fp)` among the `financial_facts` rows of that
accession (the `(company_id, accession_no)` index), apply the same validation. This is sound because `fy` and `fp` in `companyfacts`
are the filing's own labels. Checked on five companies (AAPL, DE, MSFT, NVDA, COST; measured): for 143 filings that have both,
the two agree 143 times and disagree never; the 11 untagged ones (all filed in 2019) are all filled, COST's 10-K as `Q4` and
therefore mapped to `FY`. If the sample holds, every downloaded filing gets a label once its company's facts are in (94.3% from tags
alone); step S6 reports the real count.

**A 10-Q's label is checked against its dates, whoever wrote it (found in S5 and S9).** Labels are wrong at the source in places.
The SEC derives `fy` and `fp` itself for a filing without inline XBRL and gets some wrong, and filers mistag their own covers:
NVIDIA's 10-Qs ending 2020-04-26 and 2020-07-26 say fiscal 2020 (in the SEC's facts and in their own tags), colliding with the year
before; they are fiscal 2021, as the 10-K that follows says. GE's 10-Q for the quarter ended 2020-03-31 tags itself 2019 Q3. The
backfill found these three of 1,541 filings. So a 10-Q takes its year from the next 10-K (or from the previous one plus one) and
its quarter from the months to that year end (9, 6 or 3) or after the previous one's (3, 6 or 9), and where that differs from its
label the derived one replaces it (`fiscal.repair_quarter_labels`, run over every 10-Q on each fill, so a wrong label already in
the table is corrected too).

**A 10-K's label is checked against the company's own naming convention (added 2026-10-09).** A company names its fiscal year by
the year it ends in (Walmart, TJX: the year to January 2019 is fiscal 2019) or by the year it starts in (Home Depot, Target: the
same year is fiscal 2018), so no single rule on the date works. The convention is the offset between the label and the nominal
year of the period end (7.5) that more than half of the company's 10-Ks show, with at least three 10-Ks. A 10-K that shows a
different offset gets the label that offset gives, and the 10-Qs around it then read the repaired 10-K. The backfill has one such
case in 700 10-Ks: TJX's 10-K for the year to 2019-02-02 said 2018.

The fill runs tags first, facts second, per company, inside the facts task (4.4), and also from `daily-filings` after the download,
for filings whose facts have not arrived yet (tags only).

### 7.5 `CurrentFiscalYearEndDate`

Not stored on `filings`. **`companies.fiscal_year_end`** (`MMDD`, NULL for all 50 today: measured) comes from the SEC's
`fiscalYearEnd` in the company's submissions file (decision 13): the company sync (`sync_company_master`) fetches each company's
submissions through the client (50 cached requests a week) and writes the value if it is four digits and a real month and day; a
failed fetch leaves it NULL and is logged. The cover tag is the cross-check:

- 52/53-week filers' dates wander around the month end (COST 8/28 to 9/3, JNJ 12/28 to 1/3, AAPL 9/24 to 9/30; 13 of the 50 companies
  vary, 7 across a month boundary), so `nominal_year_end` takes a date from six days before a month end to four days after it as that
  month's end: `((9, 3))` is `"0831"`, `((1, 3))` is `"1231"`, `((9, 24))` is `"0930"`; any other date is kept as given. Measured: with
  this rule all 1,453 tags give exactly one value per company, for all 50.
- When the fiscal fill reads a tag whose nominal `MMDD` differs from `companies.fiscal_year_end`, it logs `fiscal_year_end_mismatch`
  (ticker, accession, both values) and counts it in `stats.warnings`. Nothing is overwritten by the tag.

### 7.6 Failure handling

A filing whose label cannot be set stays NULL and is counted in `stats`; it is not marked `failed`, because the label is not
what makes a filing usable. The coverage script lists NULLs. The document is read from `RAW_DATA_DIR / filings.raw_path`; a missing
file is `missing_document`, not an error.

## 8. Admin endpoint, `job_runs` and tasks

### 8.1 Endpoints (FastAPI, `api/routers/admin.py`)

```
POST /v1/admin/ingest        Authorization: Bearer <admin token>      Idempotency-Key: <optional, <= 128 characters>
  { "tickers": ["AAPL", "MSFT"] | null,  "start_year": 2019,  "stages": ["facts"] }
202 { "batch_id": "<uuid>", "jobs": [ { "job_id": 101, "ticker": "AAPL", "stage": "facts", "status": "queued", "reused": false } ] }

GET  /v1/admin/jobs?status=&job_type=&limit=50&cursor=      -> { "jobs": [JobRun], "next_cursor": 97 | null }   newest first
GET  /v1/admin/jobs/{id}                                      -> JobRun (every column)
```

- `tickers` null or omitted means the whole universe (`in_universe`); each must be in it (422 listing the unknown ones). `start_year`
  2009 to the current year, default 2019. `stages`: only `facts` in W3b, which includes the fiscal fill and the resolution (TRD 4 and
  PRD flow D list fetch, parse, chunk, embed, facts; the other stages register themselves when they exist, an unknown one is 422).
- One job per ticker and stage. If one for the same pair is already `queued` or `running`, it is returned with `reused: true` instead
  of a second one (the per-company lock in 8.4 is the backstop).
- **Idempotency-Key** (TRD 8): `SET marketlens:idem:<sha256(key)> <response JSON> NX EX 86400` in Redis. A repeat returns the first
  response with a header `Idempotent-Replay: true`. Redis, not a column, because the key belongs to a request that makes several
  jobs; if Redis is flushed the worst case is a duplicate request, and the tasks are safe to run twice.
- The retry endpoint of the TRD (`POST /v1/admin/jobs/{id}/retry`) is not in W3b: re-posting the ingest does the same, because tasks are
  idempotent (decision 8).
- Errors are RFC 9457 problem-details with `request_id`, per TRD 8: 401 (bad token), 503 (admin disabled), 422.

### 8.2 Protecting it until W7c

Auth (users, roles, JWT) arrives in W7c (ADR-014); `users` has no role column yet. The endpoint starts the SEC traffic and writes the
database, so it cannot be open. Options:

| | A. Static admin token (Settings) | B. Internal network only | C. Both (recommended) |
|---|---|---|---|
| Mechanism | `ADMIN_TOKEN` secret in `Settings`; dependency `require_admin` checks `Authorization: Bearer`, constant-time | the route is reachable only from the Docker network or `127.0.0.1` (compose already binds the API to `127.0.0.1:8000`); Caddy does not route `/v1/admin/*` | A, plus B |
| Works from `/docs` | yes (Authorize button), which the PRD's operator flow uses | only through an SSH tunnel to the VM | yes, through the tunnel |
| Fails if | the token leaks (shell history, a log); no per-person audit | the network boundary is misconfigured, or something inside the network (a compromised container, a future SSRF) calls it | both at once |
| Cost | one secret to set and rotate | a rule in Caddy (W18) and a rule to remember | the sum, both small |
| In W7c | replace the dependency by a role check; delete the setting | stays as a Caddy rule | same as A |

Recommendation **C**. Specifics:

- `Settings.admin_token: SecretStr | None`, no default, at least 32 characters (validated). Unset means the admin routes answer 503
  `admin disabled`: **fail closed**, so a missing variable never opens them. Listed in `.env.example`.
- `require_admin` is the only place that knows how admin is decided. Handlers and tests depend on it, so W7c changes one function.
- Compare with `hmac.compare_digest`; log `admin_action` with a short hash of the token (never the token) and the request id.
- TRD 10 says "admin endpoints need the admin role": until W7c this is the stand-in, and the Caddy rule in W18 must not route
  `/v1/admin/*` publicly while it is the only check.
- Per request: at most one job per universe ticker (50), `start_year` bounded; the SEC rate stays under the shared token bucket
  whatever is posted.

### 8.3 Job lifecycle

The API creates the rows (`queued`, with `celery_task_id`) so it can return their ids, then publishes the tasks. The worker sets
`running` (`started_at`, `attempt`), then `succeeded` (`finished_at`, `stats`) or `failed` (`finished_at`,
`error`, set only after the last retry) or `skipped` (its lock was held; `stats.reason = "already running"`). Transient errors
retry as in W2 (`EdgarUnavailable`, lost connections; at most three), and the row stays `running` with `attempt` rising. Not
retried: `EdgarBlocked`, a missing User-Agent, a bad argument. A `running` row older than the task's hard limit is a worker that
died; a sweeper for them is out of scope.

W2's four tasks (`sync_company_master`, `discover_filings`, `download_filings`, `daily_filings`) are wrapped in the same
recorder (decision 9). They have no `job_id` from an API call, so each creates its own row (`job_type` the task name, `params` its
arguments), `queued` at call time is not known to them: they insert at start as `running`. `daily_filings` publishes a chain; it
records itself and each link records its own row.

### 8.4 Tasks and schedule

| Task | Queue | What |
|---|---|---|
| `marketlens.ingest_company_facts(job_id)` | `io` | lock `marketlens:lock:facts:<ticker>`, run `ingest_company_facts`, update the `job_runs` row |
| `marketlens.refresh_company_facts` | `io` | beat, 04:00 UTC: choose the companies of 4.4, create `job_runs`, enqueue one task each; no HTTP itself |

Soft limit 10 minutes, hard 11, lock held a minute past that (the W2 pattern). Under the opt-in `scheduler` profile like the other beat entries.

## 9. Tests

`make test` stays offline: the client takes `transport=` (W2) and every payload is a committed fixture.

### 9.1 The existing JPMorgan fixture (`tests/fixtures/sec/companyfacts_CIK0000019617.json`)

205 facts, 8 us-gaap concepts, 11 period ends from 2023-12-31 to 2026-06-30, three- to twelve-month durations and instants, frames on
72 of 171, forms 10-K, 10-Q, DEF 14A and 424B2, 54 periods repeated across filings, three with differing values, `fy` null on 15
rows (measured). It covers, with no new file:

| Test | Property |
|---|---|
| flatten | keeps us-gaap/dei and the four forms; counts `form` and `taxonomy` skips (424B2, DEF 14A, ffd, ecd, invest, srt); `fy` null survives; Decimal values; the start-year cut |
| shapes | instants have no start; durations classify against a calendar built from the fixture's own periods; frames agree |
| dedupe | the latest-filed fact wins; a 0.1% rounding difference does not set `restated`, a larger one does |
| calendar-year derivation | NetIncomeLoss: Q4 = FY minus nine months, Q2 and Q3 from the 6- and 9-month figures where no discrete exists; EPS never derived |
| store | upsert twice leaves the same rows (integration, real Postgres); a changed `value` or new `frame` updates; `NULLS NOT DISTINCT` rejects a second identical instant |
| `fy`/`fp` are the filing's | already guarded by `test_sec_fixtures.py`; add: the same period under two `fp` stays one resolved value |

It cannot cover: non-calendar years, 52/53 weeks and 12/16-week quarters, a concept switch, cash-flow items reported year-to-date only,
a `pure` unit, a rounding-only revision against a real restatement, the multi-class gap.

### 9.2 Extra `companyfacts` fixtures (to add; built by a new function in `tests/fixtures/sec/build_fixtures.py`)

Trimmed from the real payloads by rule (the 16 mapped concepts plus dei, periods ending from 2018, 10-K and 10-Q forms), the way the
JPMorgan one was; I estimate 150 to 300 KB each, so plain JSON like the existing ones if under the hook's 500 KB, else `.json.xz`.

| Company | Why it is needed |
|---|---|
| AAPL (September, 52/53 weeks) | revenue concept switch (`SalesRevenueNet` to contract revenue around 2018), Q4 derived because the 10-K reports none, cash flow year-to-date only, a frame arriving late on an old quarter |
| COST (August, 12/12/12/16 weeks) | 16-week Q4 reported in the 10-K with `fp = FY`, the `pure` EPS facts, `Q4` as the fp of a 2019 10-K, 52/53-week years |
| NVDA (January) | fiscal 2027 labelled before its calendar year, `PaymentsToAcquireProductiveAssets`, the mis-dated context of 6.5 (it ends 2017-07-30, so NVDA is trimmed from 2017, not 2018) |
| DE (October) | `Revenues` against `SalesRevenueNet` conflict, rounding-only revisions, 10-K/A rows, no long-term debt concept (a gap) |
| GOOGL (December, three share classes) | no cover share count, `CommonStockSharesOutstanding` present; a gap case (META, BRK-B would repeat it, so not added) |

The minimum set is AAPL, COST and NVDA; DE and GOOGL are cheap additions once the builder exists. The raw payloads they come from are
in `tests/fixtures/sec/raw/` (git-ignored); the build instructions in the docstring gain these URLs.

### 9.3 Cover tags: the existing filing fixtures

The 33 compressed filings in `tests/fixtures/filings/` already cover the cases (measured):

| Case | Fixtures |
|---|---|
| tagged, `FY` | bac, brk-b 2024, cop, cvx, de (`--11-02`), etn, ge 2023 and 2025, intc (`12-27`), jpm 2020, lin, lly, ma, mcd, nvda (`January 26`), so, tsla, well |
| tagged 10-Q: `Q1`, `Q3`, `Q2` | cost-10q (`8/31`, fiscal 2025), ge-10q 2024, jpm-10q 2019, so-10q 2026 |
| every display form of the year end | `--12-31`, `December 31`, `8/31`, `12-27` (intc), `--11-02`, `January 26` |
| untagged (before inline XBRL) | brk-b 2019, ge 2019, hd-10q 2019, ms (both), msft 2019, pltr 2021, pm, rtx 2019, vz |
| partial: document type, no fiscal tags | rtx 2020 |

A new `tests/fixtures/filings/expected_fiscal.yaml` holds the expected `(fiscal_year, fiscal_period, year_end)` of each, copied from the
scan above and checked by eye against each cover page. Hand-written snippets (a few lines of HTML) cover what the real ones lack:
`Q4` on a 10-K, a 10-Q tagged `FY`, `fiscal_year` of 1999 and 2101, nested tags inside the content, single-quoted attributes, and
the entity `&#160;` in a date.

### 9.4 Unit and integration tests

- Pure (no database): `flatten`, `read_cover_tags` (including each year-end form), `fiscal_label`, `nominal_year_end` (the cases in
  7.5 and the week-boundary pairs), `load_concept_map` (every validation failure), `build_calendars`, each shape of 6.3, 6.4-6.7 on
  small hand-made fact lists (so each rule can be read next to its input), the derivation table, the non-additive rule, unit
  mismatch, `restated`, per-company override modes, the worked AAPL example with its real numbers.
- Properties in plain tests, over the fixtures: derived quarters sum to the year; resolution is idempotent; a metric never has
  two rows for one period. (Property-based tests would need `hypothesis`, which is not in `pyproject.toml`; decision 11).
- Integration (real Postgres, like the W2 ones): migration up and down; the three CHECKs reject what they should; `store_facts` twice;
  `fill_fiscal_periods` from tags then from facts; `resolve` end to end on the JPMorgan fixture into `metrics_resolved`; the daily
  selection of companies with a recent filing; `job_runs` transitions including `skipped` and the `error`-only-when-failed CHECK.
- API: auth (missing, wrong, right token; unset token gives 503), validation (unknown ticker, bad `start_year`, unknown stage), the
  202 body, `reused`, idempotent replay, the jobs list and cursor. The Celery task is called directly with a mock transport.
- Coverage stays at the project's 75% floor; the new modules are pure and should sit near 100%.

### 9.5 Not tests: hand checks

Ten `(company, metric, period)` values read against the filing's printed statements, including two derived Q4s and one 52/53-week
quarter, listed in STATUS with the page of the filing; and the continuity listing of 5.3 read once for the 50 companies.

## 10. Out of scope

8-K facts and press-release numbers; foreign private issuers and non-USD filers; dimensional (segment, class) facts, which
`companyfacts` omits (the frames API and the filing's own XBRL would be needed); metrics beyond the 18 and derived ones
(margins, growth, free cash flow: computed from resolved rows at read time in W7 and W8); formulas such as gross profit from revenue and
cost (decision 6); a parser for the cover-page share count (decision 5); the `/v1/companies/{ticker}/financials` and `/v1/financials/compare` endpoints and the `get_financials` tool, which
read what this spec stores; discovering amendments; a `job_runs` sweeper; auth (W7c); the retry endpoint; Prometheus metrics for this
task; the `reprocess` command (it can key on `resolver_version`, which is recorded).

## 11. Acceptance (the numbers were mine; the result is below)

1. Migration `0004` applies and reverts; the CHECKs hold on real data.
2. After the backfill, every downloaded 10-K and 10-Q of the 50 companies has `fiscal_year` and `fiscal_period` (94.3% from tags, the rest
   from facts), or is listed with a reason; none violates a CHECK.
3. `metrics_resolved` has, for each of the 50, the FY row of each metric the company reports under a mapped concept for every fiscal year with a 10-K
   in `filings`; the gap table from `scripts/facts_coverage.py` is committed to the STATUS and each gap is explained (bank, insurer, no mapped concept).
4. The ten hand checks of 9.5 match exactly; derived values are flagged.
5. A second backfill changes no row (idempotent); `job_runs` shows 50 `succeeded`.
6. `make test` and `make lint` green, mypy strict on `src/`, no new dependency without a yes.

Result of the backfill of 2026-10-09 (through the admin endpoint and the worker):

1. Met. `0004` applied to the real database; it reverts (tested); every CHECK holds on the 1,542 rows.
2. Met but for one row. 1,541 of 1,542 10-K and 10-Q rows are labelled (1,453 from tags, 88 from facts); the one left is XOM's
   10-Q of 2026-08-03, not downloaded, XOM having left the universe.
3. Met, with the gaps listed in STATUS: every company has FY rows for revenue, net income, operating cash flow, assets, equity and cash;
   the other metrics are missing where the company prints no such line (banks, insurers, utilities) or only under dimensions.
4. Met. All ten values were found in the printed statements of the filing that reported them, including two derived (AAPL Q4 fiscal
   2025 and Q2 fiscal 2023 operating cash flow, whose operands were found too).
5. Met. The second run stored no new fact and changed no value (it repaired three wrong labels, which the first run had carried over
   from the sources); 100 `succeeded` jobs, none failed.
6. Met. `make test` 2,029 passed, 1 strict xfail; `make lint` clean. No new dependency.

## 12. Order of work

Each step is one commit, ends with green `make test` and `make lint`, and updates `docs/STATUS.md`.

| Step | Content |
|---|---|
| S1 | Migration `0004`, models, CHECK tests |
| S2 | `fiscal.py`: `read_cover_tags`, `fiscal_label`, `nominal_year_end`; `expected_fiscal.yaml`; tests on the 33 fixtures |
| S3 | `xbrl.py`: `flatten`, `store_facts`, tests with the JPMorgan fixture |
| S4 | `concept_map.yaml`, loader and validator; `scripts/facts_coverage.py`; the 50-company concept check and the map fixed from it |
| S5 | Extra fixtures (9.2); `metrics.py`: calendars, shapes, dedupe, concept choice, derivation; tests |
| S6 | `fill_fiscal_periods` (tags, then facts) and `ingest_company_facts` end to end |
| S7 | `job_runs` recorder, the facts tasks, W2's four tasks wrapped, beat entries (daily and weekly) |
| S8 | `Settings.admin_token`, `require_admin`, the three endpoints, API tests; `fiscalYearEnd` in the company sync |
| S9 | Backfill of the 50 companies, coverage table per metric, hand checks, STATUS |

## 13. Decisions (Savya, 2026-10-08)

The open questions of the first draft, with the answers. Each is "Decided, Savya 2026-10-08", and the body above and the TRD and PRD
were changed to match.

1. **TRD fiscal-period rule.** Decided, Savya 2026-10-08: replace it with the text of 3.7 item 1. Applied to TRD section 3 ("Rules that matter").
2. **`metrics_resolved` is a table.** Decided, Savya 2026-10-08. The TRD said view; section 3 and the TRD table now say table.
3. **Derived values are labelled.** Decided, Savya 2026-10-08: a `derivation` column in the table (`reported`, `ytd_difference`,
   `fy_minus_9m`) and the same field in the API. PRD F4 acceptance is now "matches the reported XBRL value, or is derived by the
   documented rule and labelled as derived".
4. **Dividends are two metrics.** Decided, Savya 2026-10-08: `dividends_per_share` (declared) and `dividends_paid` (total, cash flow).
5. **Shares outstanding.** Decided, Savya 2026-10-08: the META and BRK-B gap is accepted (no row, reason `no_series`, no cover-text
   parser). A series never mixes concepts (`choice: company`, 6.6). Changed, Savya 2026-10-09: the concept is chosen by coverage, not
   by order, and every row carries the date the count refers to through its source fact.
6. **Gross profit.** Decided, Savya 2026-10-08: reported only in v1, gaps accepted. `cost_of_revenue` is its own reported metric.
   No formula derivation in v1.
7. **Tolerance and threshold stay parameters.** Decided, Savya 2026-10-08: the 0.1% rounding tolerance (6.5), the 60% continuity
   threshold (5.3) and the 0-day start tolerance (6.2) are named constants in code, re-set against all 50 in the coverage run if the data asks.
8. **No retry endpoint.** Decided, Savya 2026-10-08. Removed from the TRD; re-posting the ingest retries.
9. **W2's four tasks are wrapped in `job_runs`.** Decided, Savya 2026-10-08 (8.3).
10. **Weekly full refresh: yes.** Decided, Savya 2026-10-08 (4.4; in the TRD schedule).
11. **No `hypothesis` dependency now.** Decided, Savya 2026-10-08.
12. **Approved.** Decided, Savya 2026-10-08: `ingestion/fiscal.py`, `ingestion/metrics.py`, `scripts/facts_coverage.py`,
    `tests/fixtures/filings/expected_fiscal.yaml`. The TRD layout lists them.
13. **`companies.fiscal_year_end`.** Decided, Savya 2026-10-08: from the `fiscalYearEnd` of the submissions file, written by the
    company sync; the cover tag is a cross-check and a mismatch is logged (7.5).
14. **The calendar comes from `filings`.** As proposed, Savya 2026-10-08. The first year of discovery (filings from 2019-01-01) has
    10-Ks without their three 10-Qs, so for a calendar-year company fiscal 2018 resolves its `FY` row and no quarters, and for a
    September, June or January company fiscal 2018 does not resolve at all, because its 10-K was filed before 2019. The PRD starts at fiscal 2020, so nothing in scope is lost.
15. **The 4 MB read of the cover tags.** As proposed, Savya 2026-10-08. It found every tag that exists in 1,541 documents; a future
    filing that puts them later is classed as untagged and filled from the facts, which is the safe direction.
16. **Admin protection.** Decided, Savya 2026-10-08: option C of 8.2, a static admin token from Settings that fails closed, and no
    public Caddy route for `/v1/admin/*`.
