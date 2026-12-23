import type { ReactNode } from "react";

import { ValueLink } from "@/components/receipt";
import {
  FIXED,
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table";
import type { Schemas } from "@/lib/api/client";
import { formatDate, unitNote } from "@/lib/format";
import { columnsOf, periodEnd, valueAt } from "@/lib/periods";
import { type Mark, marksOf, type ReceiptSubject } from "@/lib/receipt";
import { cn } from "@/lib/utils";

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
  /** The value in another form than the one of a table. */
  children?: ReactNode;
  className?: string;
};

/** A value with its marks and its receipt; a dash when there is none. */
export function ValueCell({ value, reports, children, ...about }: CellProps) {
  if (value === undefined) return <span className="text-ink-3">—</span>;
  const marks = marksOf(value);
  const { source_accession } = value;
  const here = reports?.has(source_accession) ? `/filings/${source_accession}` : undefined;
  return (
    <span className="relative">
      <ValueLink value={value} here={here} {...about}>
        {children}
      </ValueLink>
      {marks.length > 0 && (
        // Beside the number and not after it, so that the digits of a column stay in line.
        <sup className="absolute -top-0.5 left-full ml-1.25 text-micro/4 font-normal tracking-normal text-note">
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
    <div className="mt-3 space-y-0.5 text-caption text-ink-2">
      <p>Every number links to its filing on sec.gov. Per-share values are split-adjusted.</p>
      {(Object.keys(NOTES) as Mark[])
        .filter((mark) => used.has(mark))
        .map((mark) => (
          <p key={mark}>
            <span className="mr-1 text-note">{mark}</span> {NOTES[mark]}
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
    return <p className="text-sm text-ink-2">No financial data yet.</p>;
  }
  return (
    <>
      <Table>
        <TableHeader>
          <TableRow>
            <TableHead className={cn(FIXED, "text-caption font-normal text-ink-3")}>
              In millions of dollars
            </TableHead>
            {columns.map((column) => {
              const end = periodEnd(series, column);
              return (
                <TableHead key={column.key} numeric>
                  {column.label}
                  {end && (
                    <span className="block text-caption font-normal text-ink-3">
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
              <TableHead scope="row" className={cn(FIXED, "font-normal")}>
                {metric.label} <span className="text-ink-3">{unitNote(metric.unit)}</span>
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
