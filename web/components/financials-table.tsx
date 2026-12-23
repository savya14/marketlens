import { ValueLink } from "@/components/receipt";
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table";
import type { Schemas } from "@/lib/api/client";
import { formatDate, unitLabel } from "@/lib/format";
import { columnsOf, periodEnd, valueAt } from "@/lib/periods";
import { type Mark, marksOf, type ReceiptSubject } from "@/lib/receipt";

type Value = Schemas["MetricValue"];

const NOTES: Record<Mark, string> = {
  d: "derived: the company reported a longer period, and this quarter is the difference",
  r: "restated: a later filing changed the value first reported",
  c: "shares counted on another day than the period's last",
};

type CellProps = Omit<ReceiptSubject, "value" | "here"> & {
  value: Value | undefined;
  /** The accession numbers of the reports we have a page for, as far as this page knows them. */
  reports?: ReadonlySet<string>;
};

/** A value with its marks and its receipt; a dash when there is none. */
export function ValueCell({ value, reports, ...about }: CellProps) {
  if (value === undefined) return <span className="text-ink-3">—</span>;
  const marks = marksOf(value);
  const { source_accession } = value;
  const here = reports?.has(source_accession) ? `/filings/${source_accession}` : undefined;
  return (
    <span className="relative">
      <ValueLink value={value} here={here} {...about} />
      {marks.length > 0 && (
        // Beside the number and not after it, so that the digits of a column stay in line.
        <sup className="absolute -top-0.5 left-full ml-1.25 text-micro/4 text-note">
          {marks.join(" ")}
        </sup>
      )}
    </span>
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
export function FinancialsTable({
  metrics,
  reports,
}: {
  metrics: Schemas["MetricSeries"][];
  reports?: ReadonlySet<string>;
}) {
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
                <TableHead key={column.key} numeric>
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
              <TableHead scope="row" className="font-normal">
                {metric.label}
                <span className="block text-xs text-muted-foreground">
                  {unitLabel(metric.unit)}
                </span>
              </TableHead>
              {columns.map((column) => (
                <TableCell key={column.key} numeric>
                  <ValueCell
                    value={valueAt(metric.values, column)}
                    label={metric.label}
                    reports={reports}
                  />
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
