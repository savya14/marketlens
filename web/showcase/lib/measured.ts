import { REPOSITORY } from "./demo";

/**
 * What was measured on the full app. The page says the number, what it means, how it was measured and where
 * that is written down, and draws it from the counts here: a new measurement changes both.
 */

/** The day of all of these measurements. */
export const MEASURED_ON = "2026-12-23";

/** Counted in the database of the full app, with all 50 companies. */
export const TOTALS = {
  companies: 50,
  /** 398 annual and 1,195 quarterly ones. */
  reports: 1_593,
  sections: 3_915,
  metrics: 18,
  /** From XBRL, as the companies reported them. */
  figures: 721_276,
  /** What the pages show, made from those figures. */
  values: 26_345,
  restated: 412,
  /** Values that the rules of docs/specs/xbrl-facts.md leave out: 6.7 (a difference that cannot be right), 6.6. */
  refusedQuarters: 64,
  lostToTags: 148,
  leftOut: 240,
  /** Names of revenue in config/concept_map.yaml. */
  revenueTags: 5,
};

type Fact = {
  /** As it is said. */
  number: string;
  what: string;
  how: string;
  evidence: { text: string; href: string };
};

const STATUS = `${REPOSITORY}/blob/main/docs/STATUS.md`;
const DATABASE = { text: "The state of the data", href: `${STATUS}#where-the-plan-stands` };
const COUNTED = {
  text: "How it was counted",
  href: `${REPOSITORY}/blob/main/docs/status-archive.md#w5a-report-moved-from-statusmd-on-2026-12-20`,
};

/** One cell for each report. */
export const REPORTS = {
  number: "1,593",
  what: "annual and quarterly reports read, of 50 companies",
  how: "Each cell is one report.",
  evidence: DATABASE,
  parts: [
    { count: 398, name: "annual reports" },
    { count: 1_195, name: "quarterly reports" },
  ],
} satisfies Fact & { parts: { count: number; name: string }[] };

/** Fields of 100; what was missed stays open. */
export const COVERAGE = [
  {
    number: "99.0%",
    what: "of the annual reports have both their risk factors and management's discussion",
    how: "394 of 398. The misses put that part in another document.",
    evidence: COUNTED,
    percent: 99,
  },
  {
    number: "98.0%",
    what: "of the quarterly reports have management's discussion",
    how: "1,171 of 1,195. All misses are of one company, which gives that part no title.",
    evidence: COUNTED,
    percent: 98,
  },
] satisfies (Fact & { percent: number })[];

export const FIGURES = {
  number: "721,276",
  what: "figures from the companies' own XBRL data, each with its filing",
  how: "Each cell is 1,000 figures.",
  evidence: DATABASE,
  count: 721_276,
  each: 1_000,
} satisfies Fact & { count: number; each: number };

export const SPEED = {
  number: "22 ms",
  what: "or less for 95 of 100 pages, at 50 requests a second",
  how: "On a MacBook Air M4, with the visitors simulated on the same computer and no network in between.",
  evidence: { text: "The load test", href: `${REPOSITORY}/blob/main/docs/specs/launch.md#101-result` },
  milliseconds: 22,
  target: 200,
} satisfies Fact & { milliseconds: number; target: number };
