import type { Schemas } from "@/lib/api/client";
import { apiGet, getCompanies, getFinancials, YEARS } from "@/lib/api/server";
import { paragraphsOf } from "@/lib/paragraphs";
import { newestOf } from "@/lib/periods";

import { comparisonChoices, reportsOf, sectionHref, wholeSection } from "./demo";
import { firstRisk, type Passage, riskGroup, rowWith } from "./passage";
import type { Examples } from "./pipeline";

type Value = Schemas["MetricValue"];
type Report = Schemas["FilingDetail"];

/** Where the lens can go. The names are those of the film's places (film/film.css). */
export type Place = {
  name: "revenue" | "cash" | "risks";
  /** What the button says. */
  label: string;
  passage: Passage;
  /** The stored value that the line shows. */
  value?: Value;
  /** The section it stands in, on our page. */
  href: string;
};

export type Excerpt = { lines: string[]; href: string; characters: number };

export type Story = {
  company: Schemas["CompanyProfile"];
  metrics: Schemas["MetricSeries"][];
  /** The newest annual report, and all reports that have a page here. */
  annual: Report | undefined;
  reports: Report[];
  revenue: Value | undefined;
  places: Place[];
  /** The beginning of a group of risks. */
  excerpt: Excerpt | undefined;
};

/** The page tells everything with one company, and with numbers of its newest annual report. */
const COMPANY = "NVDA";
/** Enough lines to fill the frame around the excerpt; it cuts them off. */
const EXCERPT_LINES = 6;

/**
 * What the start page shows, all from the data of the build. Each part can be missing: the data of the CI
 * has fewer companies and older reports.
 */
export async function story(): Promise<Story> {
  const companies = await getCompanies();
  const ticker = companies.some((each) => each.ticker === COMPANY)
    ? COMPANY
    : (companies[0]?.ticker ?? COMPANY);
  const [company, { metrics }, reports] = await Promise.all([
    apiGet("/v1/companies/{ticker}", { path: { ticker } }),
    getFinancials(ticker, "annual"),
    reportsOf(ticker),
  ]);
  const annual = reports.find(({ form_type }) => form_type === "10-K");
  /** The value of the year that this report is about, if it is the source. */
  const valueOf = (metric: string) => {
    const newest = newestOf(metrics.find((each) => each.metric === metric)?.values ?? []);
    return newest?.source_accession === annual?.accession_no ? newest : undefined;
  };
  const revenue = valueOf("revenue");
  const [discussion, risks] = await Promise.all([
    annual && sectionOf(annual, "mdna"),
    annual && sectionOf(annual, "risk_factors"),
  ]);

  // A place is left out when its line is not found: the report of another year can be worded otherwise.
  const places: Place[] = [];
  const addRow = (name: Place["name"], label: string, words: string, value: Value | undefined) => {
    const passage = value && discussion && rowWith(discussion.lines, words, value.value);
    if (passage) places.push({ name, label, passage, value, href: discussion.href });
  };
  addRow("revenue", "Revenue", "Revenue", revenue);
  addRow("cash", "Cash", "Cash and cash equivalents", valueOf("cash"));
  const risk = risks && firstRisk(risks.lines);
  if (risk) places.push({ name: "risks", label: "Risk factors", passage: risk, href: risks.href });

  return {
    company,
    metrics,
    annual,
    reports,
    revenue,
    places,
    excerpt: risks && { ...risks, lines: riskGroup(risks.lines, EXCERPT_LINES) },
  };
}

async function sectionOf(report: Report, kind: string): Promise<Excerpt | undefined> {
  const section = report.sections.find(({ section_kind }) => section_kind === kind);
  if (!section) return undefined;
  const lines = paragraphsOf(await wholeSection(report.accession_no, section.item_code))
    .map((line) => line.trim())
    .filter(Boolean);
  return { lines, href: sectionHref(report, section), characters: section.char_count };
}

/** The company with a restated value among its older years, and how far back that is. */
const RESTATED = { ticker: "GOOGL", metric: "operating_income", years: 10 };

/** Stored values that show the rules of the pipeline at work, each with its receipt. */
export async function examplesOf({ company, metrics, revenue }: Story): Promise<Examples> {
  const companies = await getCompanies();
  const [quarters, older] = await Promise.all([
    getFinancials(company.ticker, "quarterly"),
    companies.some(({ ticker }) => ticker === RESTATED.ticker)
      ? apiGet("/v1/companies/{ticker}/financials", {
          path: { ticker: RESTATED.ticker },
          query: { period: "annual", years: RESTATED.years },
        })
      : undefined,
  ]);
  const valuesOf = (all: Schemas["MetricSeries"][] | undefined, metric: string) =>
    all?.find((each) => each.metric === metric)?.values ?? [];
  const sameYear = ({ fiscal_year }: Value) => fiscal_year === revenue?.fiscal_year;
  return {
    revenue,
    quarter: valuesOf(quarters.metrics, "revenue").find(
      (value) => sameYear(value) && value.fiscal_period === "Q4",
    ),
    counted: valuesOf(metrics, "shares_outstanding").find(sameYear),
    split: valuesOf(metrics, "eps_diluted").find(({ split_factor }) => split_factor !== "1"),
    restated: valuesOf(older?.metrics, RESTATED.metric).find(({ restated }) => restated),
  };
}

/** One key metric of all companies that are compared, and the address of its page. */
export async function comparisonOf(metric: string) {
  const { tickers, metrics } = await comparisonChoices();
  const at = metrics.findIndex((each) => each.metric === metric);
  if (at < 0) return undefined;
  const comparison = await apiGet("/v1/financials/compare", {
    query: { tickers: tickers.join(","), metric, period: "annual", years: YEARS.annual },
  });
  return { tickers, comparison, href: at === 0 ? "/compare" : `/compare/${metric}` };
}
