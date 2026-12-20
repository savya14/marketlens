import type { Schemas } from "@/lib/api/client";

type Value = Schemas["MetricValue"];

/** One column of a financials table. */
export type Column = { key: string; label: string };

/** "FY2025" or "Q3 FY2025": the company's own fiscal year, not the calendar's. */
export function periodLabel(year: number, period: string): string {
  return period === "FY" ? `FY${year}` : `${period} FY${year}`;
}

function keyOf(value: Value): string {
  return `${value.fiscal_year}-${value.fiscal_period}`;
}

/**
 * Every period that any of the series has, newest first. A metric can lack a year that another one
 * has, so columns come from all series together and a value is found by its period (`valueAt`),
 * never by its position.
 */
export function columnsOf(series: Value[][]): Column[] {
  const periods = new Map(series.flat().map((value) => [keyOf(value), value]));
  return [...periods]
    .sort(
      ([, a], [, b]) =>
        b.fiscal_year - a.fiscal_year || b.fiscal_period.localeCompare(a.fiscal_period),
    )
    .map(([key, value]) => ({ key, label: periodLabel(value.fiscal_year, value.fiscal_period) }));
}

export function valueAt(series: Value[], column: Column): Value | undefined {
  return series.find((value) => keyOf(value) === column.key);
}

/** The day a column ends on, taken from the first series that has it. */
export function periodEnd(series: Value[][], column: Column): string | undefined {
  return series.flat().find((value) => keyOf(value) === column.key)?.period_end;
}
