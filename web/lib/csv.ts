import type { Schemas } from "@/lib/api/client";
import type { Period } from "@/lib/api/server";
import { companyName } from "@/lib/company-names";
import type { CompanyRow } from "@/lib/company-rows";
import { labelOf } from "@/lib/metrics";
import { periodLabel } from "@/lib/periods";
import { receiptOf } from "@/lib/receipt";

const COLUMNS = [
  "Metric",
  "Period",
  "Start",
  "End",
  "Exact value",
  "Unit",
  "How it was obtained",
  "Accession number",
  "Source",
];

/** RFC 4180: a field with a comma, a quote or a new line is quoted, and a quote in it is doubled. */
const field = (text: string) => (/[",\n]/.test(text) ? `"${text.replaceAll('"', '""')}"` : text);

/** All values of a company, one in each line, newest first, with every digit and where it is from. */
export function toCsv(metrics: Schemas["MetricSeries"][]): string {
  const lines = metrics.flatMap(({ label, values }) =>
    values
      .toSorted((a, b) => b.fiscal_year - a.fiscal_year || b.fiscal_period.localeCompare(a.fiscal_period))
      .map((value) => lineOf(label, value)),
  );
  return textOf([COLUMNS, ...lines]);
}

/** The newest value of each metric of every company, in the order of the metrics, with whose it is at the front. */
export function rowsToCsv(rows: CompanyRow[], metrics: string[]): string {
  const lines = rows.flatMap(({ ticker, name, values }) =>
    metrics.flatMap((metric) => {
      const value = values[metric];
      return value ? [[companyName(ticker, name), ticker, ...lineOf(labelOf(metric), value)]] : [];
    }),
  );
  return textOf([["Company", "Ticker", ...COLUMNS], ...lines]);
}

/** The same values for a program: every number is a text, so that no digit is lost. */
export function rowsToJson(rows: CompanyRow[], metrics: string[]): string {
  const companies = rows.map(({ ticker, name, sector, values }) => ({
    ticker,
    name,
    sector,
    figures: Object.fromEntries(metrics.flatMap((metric) => (values[metric] ? [[metric, values[metric]]] : []))),
  }));
  return `${JSON.stringify({ companies }, null, 2)}\n`;
}

const lineOf = (label: string, value: Schemas["MetricValue"]): string[] => [
  label,
  periodLabel(value.fiscal_year, value.fiscal_period),
  value.period_start ?? "", // a balance is of one day
  value.period_end,
  value.value,
  value.unit,
  receiptOf({ label, value })
    .notes.map(({ word, rest }) => word + rest)
    .join(" "),
  value.source_accession,
  value.source_url,
];

const textOf = (lines: string[][]) => lines.map((line) => `${line.map(field).join(",")}\r\n`).join("");

export const csvName = (ticker: string, period: Period) => `marketlens-${ticker}-${period}.csv`;
