import type { Schemas } from "@/lib/api/client";
import type { Period } from "@/lib/api/server";
import { DEFAULT_METRIC } from "@/lib/compare";
import { formatDate, formatMonthDay, formatRounded } from "@/lib/format";
import { newestOf } from "@/lib/periods";

/** The metrics that every company has (docs/STATUS.md, coverage per metric). */
export const KEY_METRICS = [
  "revenue",
  "net_income",
  "operating_cash_flow",
  "total_assets",
  "shareholders_equity",
  "cash",
];

/** A view of a company. The showcase has fewer of them, so they come from the page. */
export type Tab = { href: string; label: string; current?: boolean };

export function companyTabs(ticker: string, current: "overview" | "financials"): Tab[] {
  const page = `/companies/${ticker}`;
  return [
    { href: page, label: "Overview", current: current === "overview" },
    { href: `${page}/financials`, label: "Financials", current: current === "financials" },
    { href: `/compare?tickers=${ticker}`, label: "Compare" },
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
export type Piece = { text: string; value?: Schemas["MetricValue"] };

/**
 * One plain sentence about a company's newest fiscal year, from stored values and without a judgement.
 * Null when there is no revenue to speak of: then the page says nothing instead of something vague.
 */
export function openingSentence(
  company: string,
  metrics: Schemas["MetricSeries"][],
): Piece[] | null {
  const annual = metrics
    .find(({ metric }) => metric === "revenue")
    ?.values.filter(({ fiscal_period }) => fiscal_period === "FY");
  const value = newestOf(annual ?? []);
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
 * The day of the SEC's record, which is one day for all years. A company whose year has whole weeks ends
 * it on another day each time, so its record is only near: "Around January 31" beside "Jan 25, 2026".
 */
export function fiscalYearEnd(record: string | null, metrics: Schemas["MetricSeries"][]): string | null {
  if (record === null) return null;
  const day = formatMonthDay(record);
  const ends = metrics
    .flatMap(({ values }) => values)
    .filter(({ fiscal_period }) => fiscal_period === "FY")
    .map(({ period_end }) => period_end.slice(5).replace("-", ""));
  return ends.every((end) => end === record) ? day : `Around ${day}`;
}
