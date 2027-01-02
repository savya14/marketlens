import { REPOSITORY } from "@/lib/links";

/**
 * What was counted and measured on the full app. The start page says each number, what it means, under which
 * conditions it was measured and where that is written down, and its drawings are made of the counts here. A test
 * adds them up. After a new measurement, change this file and its date.
 */

/** The day of all of these measurements. */
export const MEASURED_ON = "2026-12-23";

/**
 * Counted in the database of the full app, with all 50 companies. `values`, `restated` and `leftOut` were counted again
 * on Jan 2, 2027, from the same filings, after the rules of docs/specs/xbrl-facts.md 6.12 and 6.13 were added.
 */
export const TOTALS = {
  companies: 50,
  reports: 1_593,
  annual: 398,
  quarterly: 1_195,
  sections: 3_915,
  metrics: 18,
  /** From XBRL, as the companies reported them. */
  figures: 721_276,
  /** What the pages show, made from those figures. */
  values: 26_348,
  restated: 406,
  /** Values that the rules of docs/specs/xbrl-facts.md leave out: 6.7 (a difference that cannot be right), 6.6. */
  refusedQuarters: 64,
  lostToTags: 148,
  leftOut: 239,
  /** Names of revenue in config/concept_map.yaml. */
  revenueTags: 5,
};

/** Companies by sector (config/universe.yaml), the largest sector first. */
export const SECTORS: [name: string, companies: number][] = [
  ["Information Technology", 10],
  ["Financials", 7],
  ["Health Care", 6],
  ["Communication Services", 4],
  ["Consumer Discretionary", 5],
  ["Consumer Staples", 5],
  ["Industrials", 5],
  ["Energy", 3],
  ["Materials", 2],
  ["Utilities", 2],
  ["Real Estate", 1],
];

/** Reports by the year in which they were filed. */
export const REPORTS: { year: number; annual: number; quarterly: number }[] = [
  { year: 2019, annual: 49, quarterly: 147 },
  { year: 2020, annual: 49, quarterly: 147 },
  { year: 2021, annual: 50, quarterly: 150 },
  { year: 2022, annual: 50, quarterly: 151 },
  { year: 2023, annual: 50, quarterly: 150 },
  { year: 2024, annual: 50, quarterly: 150 },
  { year: 2025, annual: 50, quarterly: 150 },
  { year: 2026, annual: 50, quarterly: 150 },
];

/** Sections by form and Item, the most frequent first. */
export const SECTIONS: { form: "10-K" | "10-Q"; item: string; count: number }[] = [
  { form: "10-Q", item: "Item 2", count: 1_171 },
  { form: "10-Q", item: "Item 1A", count: 1_041 },
  { form: "10-K", item: "Item 1A", count: 398 },
  { form: "10-K", item: "Item 7", count: 394 },
  { form: "10-K", item: "Item 1", count: 367 },
  { form: "10-K", item: "Item 8", count: 302 },
  { form: "10-K", item: "Item 7A", count: 242 },
];

/** How many of the companies have a metric. The first six are the key metrics of a company's page. */
export const COVERAGE: [metric: string, companies: number][] = [
  ["revenue", 50],
  ["net_income", 50],
  ["operating_cash_flow", 50],
  ["total_assets", 50],
  ["shareholders_equity", 50],
  ["cash", 50],
  ["diluted_shares", 48],
  ["eps_diluted", 48],
  ["long_term_debt", 48],
  ["shares_outstanding", 46],
  ["capex", 45],
  ["dividends_per_share", 44],
  ["dividends_paid", 41],
  ["operating_income", 37],
  ["total_liabilities", 37],
  ["cost_of_revenue", 36],
  ["rnd_expense", 29],
  ["gross_profit", 24],
];

/** Reports in which both main sections were found, or management's discussion. */
export const FOUND = { annual: 394, quarterly: 1_171 };

/** 95 of 100 pages answer in this time or less: docs/specs/launch.md 10.1. */
export const SPEED = {
  milliseconds: 22,
  target: 200,
  requests: 50,
  /** After so many milliseconds, so many of a hundred pages were there: p50, p95 and p99 of the same round. */
  stops: [
    [8, 50],
    [22, 95],
    [41, 99],
  ],
} as const;

/** Pages of a fresh install that were opened: every company, its financials and its newest report. */
export const OPENED = { pages: 152, answered: 152, release: "v0.2.0", on: "2026-12-25" };

/**
 * Tests that passed in the last full run: those of the data and the API, one more is a known failure
 * and not counted; the units of the pages; and the pages in a browser, of the app and of this site.
 */
export const TESTS = { python: 2_681, unit: 431, browser: 103 };

/** Where each number is written down. */
export const EVIDENCE = {
  companies: `${REPOSITORY}/blob/main/config/universe.yaml`,
  metrics: `${REPOSITORY}/blob/main/config/concept_map.yaml`,
  state: `${REPOSITORY}#numbers`,
  release: `${REPOSITORY}/actions/workflows/release-check.yml`,
  counted: `${REPOSITORY}/blob/main/docs/specs/item-parser.md#7-coverage-metric`,
  load: `${REPOSITORY}/blob/main/docs/specs/launch.md#101-result`,
  tests: `${REPOSITORY}/actions/workflows/ci.yml`,
  refresh: `${REPOSITORY}/actions/workflows/showcase.yml`,
};

/** "99.0%", as the README has it. */
export const percent = (part: number, whole: number) => `${((part / whole) * 100).toFixed(1)}%`;
