import type { Schemas } from "@/lib/api/client";

type Value = Schemas["MetricValue"];
export type FiscalPeriod = Value["fiscal_period"];

/** One period of a table or a chart. */
export type Column = { key: string; label: string; year: number; period: FiscalPeriod };

/** "FY2025" or "Q3 FY2025": the company's own fiscal year, not the calendar's. */
export function periodLabel(year: number, period: string): string {
  return period === "FY" ? `FY${year}` : `${period} FY${year}`;
}

function columnAt(year: number, period: FiscalPeriod): Column {
  return { key: `${year}-${period}`, label: periodLabel(year, period), year, period };
}

const columnOf = (value: Value) => columnAt(value.fiscal_year, value.fiscal_period);

/**
 * Every period that any of the series has, newest first. A metric can lack a year that another one
 * has, so columns come from all series together and a value is found by its period (`valueAt`),
 * never by its position.
 */
export function columnsOf(series: Value[][]): Column[] {
  const columns = new Map(series.flat().map((value) => [columnOf(value).key, columnOf(value)]));
  return [...columns.values()].sort(
    (a, b) => b.year - a.year || b.period.localeCompare(a.period),
  );
}

const QUARTERS: FiscalPeriod[] = ["Q1", "Q2", "Q3", "Q4"];

/**
 * The same periods along a chart: oldest first, and with every one in between, so that a period which
 * nobody reported is an empty place and not a shorter way.
 */
export function timeline(columns: Column[]): Column[] {
  const last = columns[0];
  const first = columns.at(-1);
  if (first === undefined || last === undefined) return [];
  const places: Column[] = [];
  for (let year = first.year; year <= last.year; year++) {
    for (const period of first.period === "FY" ? (["FY"] as const) : QUARTERS) {
      const early = year === first.year && period < first.period;
      const late = year === last.year && period > last.period;
      if (!early && !late) places.push(columnAt(year, period));
    }
  }
  return places;
}

export function valueAt(series: Value[], column: Column): Value | undefined {
  return series.find((value) => columnOf(value).key === column.key);
}

/** The value of the newest period that this series has. */
export function newestOf(series: Value[]): Value | undefined {
  const [newest] = columnsOf([series]);
  return newest && valueAt(series, newest);
}

/** The day a column ends on, taken from the first series that has it. */
export function periodEnd(series: Value[][], column: Column): string | undefined {
  return valueAt(series.flat(), column)?.period_end;
}
