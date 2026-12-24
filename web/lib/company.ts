import type { Schemas } from "@/lib/api/client";
import type { Period } from "@/lib/api/server";
import { DEFAULT_METRIC } from "@/lib/compare";
import { formatDate, formatMonthDay, formatRounded } from "@/lib/format";
import { newestOf } from "@/lib/periods";

type Value = Schemas["MetricValue"];
type Series = Schemas["MetricSeries"];

/** The metrics that every company has (docs/STATUS.md, coverage per metric). */
export const KEY_METRICS = [
  "revenue",
  "net_income",
  "operating_cash_flow",
  "total_assets",
  "shareholders_equity",
  "cash",
];

/** A view of a company. The two sites have different addresses for them, so they come from the page. */
export type Tab = { href: string; label: string; current?: boolean };

export function companyTabs(ticker: string, current: "overview" | "financials", compare: string): Tab[] {
  const page = `/companies/${ticker}`;
  return [
    { href: page, label: "Overview", current: current === "overview" },
    { href: `${page}/financials`, label: "Financials", current: current === "financials" },
    { href: compare, label: "Compare" },
  ];
}

/** The page of all metrics; what is at its default is left out of the address. */
export function financialsUrl(ticker: string, period: Period, metric = DEFAULT_METRIC): string {
  const params: string[] = [];
  if (metric !== DEFAULT_METRIC) params.push(`metric=${encodeURIComponent(metric)}`);
  if (period !== "annual") params.push(`period=${period}`);
  return [`/companies/${ticker}/financials`, params.join("&")].filter(Boolean).join("?");
}

/** A piece of a sentence. One with a value shows where that value comes from. */
export type Piece = { text: string; value?: Value };

const revenueOf = (metrics: Series[], whole: boolean) =>
  newestOf(
    metrics
      .find(({ metric }) => metric === "revenue")
      ?.values.filter(({ fiscal_period }) => (fiscal_period === "FY") === whole) ?? [],
  );

/**
 * One plain sentence about a company's newest fiscal year, from stored values and without a judgement.
 * Null when there is no revenue to speak of: then the page says nothing instead of something vague.
 */
export function yearSentence(company: string, annual: Series[]): Piece[] | null {
  const value = revenueOf(annual, true);
  if (value === undefined) return null;
  return [
    { text: `${company} reported revenue of ` },
    { text: formatRounded(value.value, value.unit), value },
    { text: ` for fiscal ${value.fiscal_year}, which ended ` },
    { text: formatDate(value.period_end), value },
    { text: "." },
  ];
}

/**
 * The same about the newest quarter. Null when the year before it says it already: the last quarter ends on the same
 * day. `reported` is the last day of the newest report. If that is later, our newest figures are not those of the
 * latest quarter, and the sentence says so instead of calling them that.
 */
export function quarterSentence(
  annual: Series[],
  quarterly: Series[],
  reported?: string | null,
): Piece[] | null {
  const value = revenueOf(quarterly, false);
  const year = revenueOf(annual, true);
  if (value === undefined || (year && value.period_end <= year.period_end)) return null;
  const late = reported !== undefined && reported !== null && reported > value.period_end;
  return [
    { text: late ? "In the quarter that ended " : "In its latest quarter, which ended " },
    { text: formatDate(value.period_end), value },
    { text: ", revenue was " },
    { text: formatRounded(value.value, value.unit), value },
    ...(value.derivation === "reported" ? [] : [{ text: ", derived from longer periods" }]),
    { text: late ? ". The figures of its newer reports are not in our data yet." : "." },
  ];
}

export const plainText = (pieces: Piece[] | null) => pieces?.map(({ text }) => text).join("");

/**
 * The day of the SEC's record, which is one day for all years. A company whose year has whole weeks ends
 * it on another day each time, so its record is only near: "Around January 31" beside "Jan 25, 2026".
 */
export function fiscalYearEnd(record: string | null, metrics: Series[]): string | null {
  if (record === null) return null;
  const day = formatMonthDay(record);
  const ends = metrics
    .flatMap(({ values }) => values)
    .filter(({ fiscal_period }) => fiscal_period === "FY")
    .map(({ period_end }) => period_end.slice(5).replace("-", ""));
  return ends.every((end) => end === record) ? day : `Around ${day}`;
}

/** The metrics that have a value among these. */
export const metricsWithValues = (metrics: Series[]) =>
  metrics.filter(({ values }) => values.length > 0).map(({ metric }) => metric);

/** Why a row of the table has no value at all: `other` has the metrics of the other periods, `older` of older years. */
export function whyEmpty(metric: string, period: Period, { other, older }: Elsewhere): string {
  if (other.includes(metric)) {
    return period === "quarterly" ? "Only in its yearly figures" : "Only in its quarterly figures";
  }
  return older.includes(metric) ? "Not in our data for these years" : "Not in our data for this company";
}

/** Where else a company has a metric. */
export type Elsewhere = { other: string[]; older: string[] };

/** The newest day that any value of these is about: how old the data of a company is. */
export function newestDay(...all: Series[][]): string | undefined {
  return all
    .flat()
    .flatMap(({ values }) => values.map(({ period_end }) => period_end))
    .sort()
    .at(-1);
}
