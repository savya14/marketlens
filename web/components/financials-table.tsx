import { SecLink } from "@/components/text-link";
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table";
import type { Schemas } from "@/lib/api/client";
import { formatDate, formatExact, formatValue, unitLabel } from "@/lib/format";
import { columnsOf, periodEnd, valueAt } from "@/lib/periods";

type Value = Schemas["MetricValue"];

const NOTES = {
  d: "derived: the company reported a longer period, and this quarter is the difference",
  r: "restated: a later filing changed the value first reported",
  c: "shares counted on another day than the period's last",
} as const;
type Mark = keyof typeof NOTES;

/** What a reader has to know about a value besides the number. */
export function marksOf(value: Value): Mark[] {
  const marks: Mark[] = [];
  if (value.derivation !== "reported") marks.push("d");
  if (value.restated) marks.push("r");
  if (value.count_date !== null && value.count_date !== value.period_end) marks.push("c");
  return marks;
}

/** A value that links to the filing it came from, with its marks; a dash when there is none. */
export function ValueCell({ value }: { value: Value | undefined }) {
  if (value === undefined) return <span className="text-muted-foreground">—</span>;
  const marks = marksOf(value);
  const counted = marks.includes("c") ? `, counted ${formatDate(value.count_date ?? "")}` : "";
  return (
    <>
      <SecLink href={value.source_url} title={formatExact(value.value, value.unit) + counted}>
        {formatValue(value.value, value.unit)}
      </SecLink>
      {marks.length > 0 && <sup className="ml-0.5 text-muted-foreground">{marks.join(" ")}</sup>}
    </>
  );
}

/** The meaning of the marks that a table uses, and nothing about those it does not. */
export function MarkLegend({ values }: { values: Value[] }) {
  const used = new Set(values.flatMap(marksOf));
  return (
    <div className="mt-3 text-sm text-muted-foreground">
      <p>Each value links to its source filing on sec.gov. Per-share values are split-adjusted.</p>
      {(Object.keys(NOTES) as Mark[])
        .filter((mark) => used.has(mark))
        .map((mark) => (
          <p key={mark}>
            <sup>{mark}</sup> {NOTES[mark]}
          </p>
        ))}
    </div>
  );
}

/** Metrics down, periods across, newest first. */
export function FinancialsTable({ metrics }: { metrics: Schemas["MetricSeries"][] }) {
  const series = metrics.map((metric) => metric.values);
  const columns = columnsOf(series);
  if (columns.length === 0) {
    return <p className="text-sm text-muted-foreground">No financial data yet.</p>;
  }
  return (
    <>
      <Table>
        <TableHeader>
          <TableRow>
            <TableHead>Metric</TableHead>
            {columns.map((column) => {
              const end = periodEnd(series, column);
              return (
                <TableHead key={column.key} className="py-2 text-right">
                  {column.label}
                  {end && (
                    <span className="block text-xs font-normal text-muted-foreground">
                      {formatDate(end)}
                    </span>
                  )}
                </TableHead>
              );
            })}
          </TableRow>
        </TableHeader>
        <TableBody>
          {metrics.map((metric) => (
            <TableRow key={metric.metric}>
              <TableHead scope="row" className="py-2 font-normal">
                {metric.label}
                <span className="block text-xs text-muted-foreground">
                  {unitLabel(metric.unit)}
                </span>
              </TableHead>
              {columns.map((column) => (
                <TableCell key={column.key} className="text-right tabular-nums">
                  <ValueCell value={valueAt(metric.values, column)} />
                </TableCell>
              ))}
            </TableRow>
          ))}
        </TableBody>
      </Table>
      <MarkLegend values={series.flat()} />
    </>
  );
}
