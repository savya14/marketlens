import type { Schemas } from "@/lib/api/client";
import type { Period } from "@/lib/api/server";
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
      .map((value) => [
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
      ]),
  );
  return [COLUMNS, ...lines].map((line) => `${line.map(field).join(",")}\r\n`).join("");
}

export const csvName = (ticker: string, period: Period) => `marketlens-${ticker}-${period}.csv`;
