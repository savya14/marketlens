import type { Schemas } from "@/lib/api/client";
import type { Period } from "@/lib/api/server";
import { companyName } from "@/lib/company-names";
import { ALL_METRICS, shortLabel } from "@/lib/metrics";
import { newestOf } from "@/lib/periods";
import { inSectors, notCovered } from "@/lib/search";

/** The API's limit (FR-4.3). */
export const MAX_COMPARED = 5;
/** Every company has it, and most people look at it first. */
export const DEFAULT_METRIC = "revenue";

/** What the chart of the dashboard begins with, as far as the data has them. */
export const FIRST_COMPARED = ["AAPL", "AMZN", "GOOGL", "MSFT", "NVDA"];

export function firstCompared(companies: { ticker: string }[]): string[] {
  const known = companies.map(({ ticker }) => ticker);
  const first = FIRST_COMPARED.filter((ticker) => known.includes(ticker));
  return first.length > 1 ? first : known.slice(0, MAX_COMPARED);
}

/** What is compared. `focus` is a company whose line stands out: the one that the visitor came from. */
export type Comparison = { tickers: string[]; metric: string; period: Period; focus?: string };

/**
 * The comparison that an address asks for; what it does not say is as in `start`. Whatever is not a known ticker or
 * metric is dropped, so an edited or old link still shows something.
 */
export function readComparison(
  params: URLSearchParams,
  known: { tickers: string[]; metrics: string[] },
  start: Comparison = { tickers: [], metric: DEFAULT_METRIC, period: "annual" },
): Comparison {
  const asked = params.get("tickers")?.split(",").map((part) => part.trim().toUpperCase());
  const metric = params.get("metric") ?? "";
  const focus = params.get("focus")?.toUpperCase();
  const tickers = asked
    ? [...new Set(asked)].filter((ticker) => known.tickers.includes(ticker)).slice(0, MAX_COMPARED)
    : start.tickers;
  const period = params.get("period");
  return {
    tickers,
    metric: known.metrics.includes(metric) ? metric : start.metric,
    period: period === "quarterly" || period === "annual" ? period : start.period,
    focus: focus !== undefined && tickers.includes(focus) ? focus : undefined,
  };
}

const inWords = (names: string[]) =>
  names.length > 1 ? `${names.slice(0, -1).join(", ")} and ${names.at(-1)}` : (names[0] ?? "");

/** What an address asks for and the chart does not show, each as a sentence: a link that was sent must not lose it silently. */
export function leftOut(params: URLSearchParams, known: { tickers: string[]; metrics: string[] }): string[] {
  const asked = (params.get("tickers") ?? "").split(",").map((part) => part.trim().toUpperCase());
  const tickers = [...new Set(asked)].filter(Boolean);
  const strange = tickers.filter((ticker) => !known.tickers.includes(ticker));
  const tooMany = tickers.filter((ticker) => known.tickers.includes(ticker)).slice(MAX_COMPARED);
  const metric = params.get("metric");
  const lines: string[] = [];
  if (strange.length > 0) {
    lines.push(`We don't have ${inWords(strange.map((ticker) => notCovered(ticker, true)?.name ?? ticker))}.`);
  }
  if (tooMany.length > 0) {
    lines.push(`Five companies at most, so ${inWords(tooMany.map((ticker) => companyName(ticker)))} ${tooMany.length > 1 ? "are" : "is"} left out.`);
  }
  if (metric !== null && !known.metrics.includes(metric)) {
    lines.push(`This chart does not have ${shortLabel(metric, metric)}.`);
  }
  return lines;
}

/** "Compare companies: net income", and "R&D" and "EPS (diluted)" as they are. */
export function comparisonTitle(metric: string): string {
  const label = shortLabel(metric);
  return `Compare companies: ${/^[A-Z][a-z]/.test(label) ? label.charAt(0).toLowerCase() + label.slice(1) : label}`;
}

/** What of a comparison goes into the address: only what differs from the start. */
export function comparisonQuery(
  { tickers, metric, period, focus }: Comparison,
  start: Comparison = { tickers: [], metric: DEFAULT_METRIC, period: "annual" },
): Record<string, string | undefined> {
  return {
    tickers: tickers.join() === start.tickers.join() ? undefined : tickers.join(","),
    metric: metric === start.metric ? undefined : metric,
    period: period === start.period ? undefined : period,
    focus: focus !== undefined && tickers.includes(focus) ? focus : undefined,
  };
}

/** The four largest others of a company's sector, by the revenue of the newest year. */
export function peersOf(
  ticker: string,
  companies: { ticker: string; sector: string | null }[],
  revenueOf: (ticker: string) => string | undefined,
): string[] {
  const sector = companies.find((company) => company.ticker === ticker)?.sector;
  return companies
    .filter((company) => company.ticker !== ticker && sector != null && company.sector === sector)
    .sort((a, b) => Number(revenueOf(b.ticker) ?? 0) - Number(revenueOf(a.ticker) ?? 0))
    .slice(0, MAX_COMPARED - 1)
    .map((company) => company.ticker);
}

/** The address of the comparison that begins with one company and stands it out. */
export const comparisonWith = (ticker: string, peers: string[]) =>
  `/compare?tickers=${[ticker, ...peers].join(",")}&focus=${ticker}`;

type Series = Schemas["MetricSeries"];

/** One metric of several companies, from the figures of each. One without the metric stays, without values. */
export function compared(
  { tickers, metric, period }: Comparison,
  figuresOf: (ticker: string) => { annual: Series[]; quarterly: Series[] } | undefined,
  companies: { ticker: string; name: string | null }[],
): Schemas["Comparison"] {
  const series = tickers.map((ticker) => ({
    ticker,
    name: companyName(ticker, companies.find((company) => company.ticker === ticker)?.name),
    of: figuresOf(ticker)?.[period].find((each) => each.metric === metric),
  }));
  return {
    metric,
    period,
    label: ALL_METRICS.find((about) => about.metric === metric)?.label ?? metric,
    unit: series.find(({ of }) => of)?.of?.unit ?? "USD",
    series: series.map(({ ticker, name, of }) => ({ ticker, name, values: of?.values ?? [] })),
  };
}

/** The value of the newest year of a metric, for a list of companies. */
export const newestValue = (metrics: Series[], metric: string) =>
  newestOf(metrics.find((each) => each.metric === metric)?.values ?? []);

/** The colours of a chart with several companies (globals.css, `--series-*`). */
export type Slots = Record<string, number>;

/**
 * Which colour each company has. One that stays keeps its own when another is removed, so a line never
 * changes its colour under the reader's eyes; a new one gets the first that is free.
 */
export function assignSlots(before: Slots, tickers: string[]): Slots {
  const slots: Slots = {};
  for (const ticker of tickers) {
    const slot = before[ticker];
    if (slot !== undefined && slot < MAX_COMPARED) slots[ticker] = slot;
  }
  for (const ticker of tickers) {
    if (slots[ticker] !== undefined) continue;
    const taken = new Set(Object.values(slots));
    slots[ticker] = [0, 1, 2, 3, 4].find((slot) => !taken.has(slot)) ?? 0;
  }
  return slots;
}

/** Below this share of the largest value, a line lies on the axis and its changes cannot be seen. */
const FLAT = 0.1;

/** Whether one of the companies is so much smaller than another that one scale hides it. */
export function differMuch(series: Schemas["CompanySeries"][]): boolean {
  const sizes = series
    .filter(({ values }) => values.length > 0)
    .map(({ values }) => Math.max(...values.map(({ value }) => Math.abs(Number(value)))));
  return sizes.length > 1 && Math.min(...sizes) < FLAT * Math.max(...sizes);
}

/** Companies to begin with: those of a sector, as many as fit, for each sector that has two or more. */
export function bySector(
  companies: Pick<Schemas["CompanyItem"], "ticker" | "sector">[],
): { sector: string; tickers: string[] }[] {
  return inSectors(companies).flatMap(({ sector, companies: members }) =>
    sector === null || members.length < 2
      ? []
      : [{ sector, tickers: members.slice(0, MAX_COMPARED).map(({ ticker }) => ticker) }],
  );
}
