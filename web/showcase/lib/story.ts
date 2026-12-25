import type { Schemas } from "@/lib/api/client";
import { apiGet, getCompanies, getFinancials } from "@/lib/api/server";
import { companyName } from "@/lib/company-names";
import { formatRounded } from "@/lib/format";
import { paragraphsOf } from "@/lib/paragraphs";
import { newestOf } from "@/lib/periods";

import { reportsOf, sectionHref, wholeSection } from "./demo";
import { riskGroup } from "./passage";
import type { Examples } from "./pipeline";

type Value = Schemas["MetricValue"];
type Report = Schemas["FilingDetail"];

export type Excerpt = { lines: string[]; href: string; characters: number };

export type Story = {
  company: Schemas["CompanyProfile"];
  metrics: Schemas["MetricSeries"][];
  /** The newest annual report. */
  annual: Report | undefined;
  revenue: Value | undefined;
  /** The beginning of a group of risks. */
  excerpt: Excerpt | undefined;
};

/** The page tells everything with one company, and with numbers of its newest annual report. */
const COMPANY = "NVDA";
/** Enough lines to fill a window, and to read on when it is opened larger. */
const EXCERPT_LINES = 24;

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
  // The value of the year that this report is about, if it is the source.
  const newest = newestOf(metrics.find(({ metric }) => metric === "revenue")?.values ?? []);
  const revenue = newest?.source_accession === annual?.accession_no ? newest : undefined;
  const risks = annual && (await sectionOf(annual, "risk_factors"));

  return {
    company,
    metrics,
    annual,
    revenue,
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

/** One figure in three short lines: whose it is, how much, and where it is from. The story has it from an annual report. */
export const inWords = ({ company, revenue }: Pick<Story, "company" | "revenue">): string[] =>
  revenue
    ? [
        `${companyName(company.ticker, company.name)} revenue`,
        formatRounded(revenue.value, revenue.unit),
        `from its FY${revenue.fiscal_year} report`,
      ]
    : [];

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
    company: companyName(company.ticker, company.name),
    revenue,
    quarter: valuesOf(quarters.metrics, "revenue").find(
      (value) => sameYear(value) && value.fiscal_period === "Q4",
    ),
    counted: valuesOf(metrics, "shares_outstanding").find(sameYear),
    split: valuesOf(metrics, "eps_diluted").find(({ split_factor }) => split_factor !== "1"),
    restated: valuesOf(older?.metrics, RESTATED.metric).find(({ restated }) => restated),
  };
}
