import Link from "next/link";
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
import { formatDate, unitLabel, unitNote } from "@/lib/format";
import { groupMetrics } from "@/lib/metrics";
import { type Column, columnsOf, periodEnd, valueAt } from "@/lib/periods";
import { type Mark, marksOf, type ReceiptSubject } from "@/lib/receipt";
import { cn } from "@/lib/utils";

type Value = Schemas["MetricValue"];
type Metric = Schemas["MetricSeries"];
type Reports = ReadonlySet<string>;

const NOTES: Record<Mark, string> = {
  d: "derived: the company reported a longer period, and this quarter is the difference",
  r: "restated: a later filing changed the value first reported",
  c: "shares counted on another day than the period's last",
};

type CellProps = Omit<ReceiptSubject, "value" | "here"> & {
  value: Value | undefined;
  /** The accession numbers of the reports we have a page for, as far as this page knows them. */
  reports?: Reports;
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
export function FinancialsTable({ metrics, reports }: { metrics: Metric[]; reports?: Reports }) {
  const series = metrics.map(({ values }) => values);
  const columns = columnsOf(series);
  if (columns.length === 0) return <NoData />;
  return (
    <>
      <Table className="cross-hair">
        <Periods columns={columns} series={series} />
        <TableBody>
          {metrics.map((metric) => (
            <MetricRow key={metric.metric} metric={metric} columns={columns} reports={reports} />
          ))}
        </TableBody>
      </Table>
      <MarkLegend values={series.flat()} />
    </>
  );
}

/**
 * All metrics in their groups. The names of the rows choose what the chart above shows. The header stays:
 * below the bar where the whole table fits (`wide`: it needs a larger screen for that), else at the top
 * of the table's own frame.
 */
export function GroupedTable({
  id,
  metrics,
  reports,
  chosen,
  hrefOf,
  wide,
}: {
  id: string;
  metrics: Metric[];
  reports?: Reports;
  chosen: string | undefined;
  hrefOf: (metric: string) => string;
  wide: boolean;
}) {
  const series = metrics.map(({ values }) => values);
  const columns = columnsOf(series);
  if (columns.length === 0) return <NoData />;
  return (
    <>
      <Table
        id={id}
        className="cross-hair [&_a]:scroll-mt-16" // the height of the periods, which stay above the rows
        frameClassName={cn(
          "max-h-[calc(100dvh-var(--below-tabs)-6rem)] border-b low:max-h-none",
          wide
            ? "xl:max-h-none xl:overflow-visible xl:border-b-0"
            : "md:max-h-none md:overflow-visible md:border-b-0",
        )}
      >
        <Periods
          columns={columns}
          series={series}
          className={cn(
            "sticky top-0 z-20",
            wide ? "xl:top-(--below-tabs)" : "md:top-(--below-tabs)",
          )}
        />
        {groupMetrics(metrics).map(({ name, metrics: members }) => (
          <TableBody key={name} aria-label={name}>
            <TableRow>
              {/* A cell and not a heading of rows: the metrics are the rows. */}
              <TableCell colSpan={columns.length + 1} className="bg-band py-1.5">
                <span className="sticky left-3 text-caption font-semibold">{name}</span>
              </TableCell>
            </TableRow>
            {members.map((metric) => (
              <MetricRow
                key={metric.metric}
                metric={metric}
                columns={columns}
                reports={reports}
                chosen={metric.metric === chosen}
                href={hrefOf(metric.metric)}
              />
            ))}
          </TableBody>
        ))}
      </Table>
      <MarkLegend values={series.flat()} />
    </>
  );
}

function NoData() {
  return <p className="text-sm text-ink-2">No financial data yet. It comes with the next update.</p>;
}

function Periods({
  columns,
  series,
  className,
}: {
  columns: Column[];
  series: Value[][];
  className?: string;
}) {
  return (
    <TableHeader className={className}>
      <TableRow>
        <TableHead className={cn(FIXED, "text-caption font-normal text-ink-3")}>
          {unitLabel("USD")}
        </TableHead>
        {columns.map((column) => {
          const end = periodEnd(series, column);
          return (
            <TableHead key={column.key} numeric data-period={column.label} className="bg-bg">
              {column.label}
              {end && (
                <span className="block text-caption font-normal text-ink-3">{formatDate(end)}</span>
              )}
            </TableHead>
          );
        })}
      </TableRow>
    </TableHeader>
  );
}

function MetricRow({
  metric: { label, unit, values },
  columns,
  reports,
  chosen = false,
  href,
}: {
  metric: Metric;
  columns: Column[];
  reports?: Reports;
  chosen?: boolean;
  /** Where the name of the row leads. */
  href?: string;
}) {
  const name = (
    <>
      {label} <span className="text-ink-3">{unitNote(unit)}</span>
    </>
  );
  return (
    <TableRow data-metric={label} data-chosen={chosen || undefined}>
      <TableHead scope="row" className={cn(FIXED, "font-normal", href && "p-0")}>
        {href ? (
          <Link
            href={href}
            prefetch={false}
            scroll={false}
            aria-current={chosen || undefined}
            className="block px-3 py-2 transition-colors hover:text-film aria-current:font-medium aria-current:text-film aria-current:shadow-[inset_3px_0_0_var(--film)]"
          >
            {name}
          </Link>
        ) : (
          name
        )}
      </TableHead>
      {columns.map((column) => (
        <TableCell key={column.key} numeric>
          <ValueCell value={valueAt(values, column)} label={label} reports={reports} />
        </TableCell>
      ))}
    </TableRow>
  );
}
