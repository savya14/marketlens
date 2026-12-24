import type { Schemas } from "@/lib/api/client";
import { newestValue } from "@/lib/compare";

type Value = Schemas["MetricValue"];

/** A company in a list, with only the values that the list shows. */
export type CompanyRow = {
  ticker: string;
  name: string | null;
  sector: string | null;
  /** The value of the newest year of each metric that it has. */
  values: Partial<Record<string, Value>>;
  /** Its revenue over the years, the oldest first, to be drawn as a small line. */
  years: { year: number; value: string }[];
  /** For a company that could not be brought up to date: the day of its newest report. */
  stale?: string;
};

/** The companies with the largest values of a metric, the largest first. */
export function largestBy(rows: CompanyRow[], metric: string, count: number): { row: CompanyRow; value: Value }[] {
  return rows
    .flatMap((row) => {
      const value = row.values[metric];
      return value ? [{ row, value }] : [];
    })
    .sort((a, b) => Number(b.value.value) - Number(a.value.value))
    .slice(0, count);
}

export function rowOf(
  { ticker, name, sector }: Pick<Schemas["CompanyItem"], "ticker" | "name" | "sector">,
  annual: Schemas["MetricSeries"][],
  metrics: string[],
  stale?: string,
): CompanyRow {
  const values = Object.fromEntries(
    metrics.flatMap((metric) => {
      const value = newestValue(annual, metric);
      return value ? [[metric, value] as const] : [];
    }),
  );
  const revenue = annual.find(({ metric }) => metric === "revenue")?.values ?? [];
  const years = revenue
    .map(({ fiscal_year, value }) => ({ year: fiscal_year, value }))
    .sort((a, b) => a.year - b.year);
  return { ticker, name, sector, values, years, ...(stale === undefined ? {} : { stale }) };
}
