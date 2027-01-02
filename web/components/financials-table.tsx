import Link from "next/link";
import type { MouseEvent, ReactNode } from "react";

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
import { digitsOf, formatDate, formatValue, unitLabel, unitNote } from "@/lib/format";
import { groupMetrics } from "@/lib/metrics";
import { type Column, columnsOf, periodEnd, valueAt } from "@/lib/periods";
import { type Mark, marksOf, type ReceiptSubject } from "@/lib/receipt";
import { cn } from "@/lib/utils";

type Value = Schemas["MetricValue"];
type Metric = Schemas["MetricSeries"];
type Reports = ReadonlySet<string>;

const NOTES: Record<Mark, string> = {
  d: "derived: computed from other periods that the company reported",
  r: "restated: a later filing changed the value first reported",
  c: "shares counted on another day than the period's last",
  m: "restated in part: the four quarters do not add up to the year",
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
  if (value === undefined) return <span className="text-ink-2">—</span>;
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
    <div className="space-y-0.5 border-t border-line px-4 py-3 text-caption text-ink-2">
      <p>
        Every number links to its filing on sec.gov.
        {values.some(({ unit }) => unit !== "USD") && " Per-share values are split-adjusted."}
      </p>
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
  company,
}: {
  metrics: Metric[];
  reports?: Reports;
  /** Named in the receipts, where a page has several companies. */
  company?: string;
}) {
  const series = metrics.map(({ values }) => values);
  const columns = columnsOf(series);
  if (columns.length === 0) return <NoData />;
  return (
    <>
      <Table className="cross-hair border-t">
        <Periods columns={columns} series={series} />
        <TableBody className="[&>tr:last-child>*]:border-b-0">
          {metrics.map((metric) => (
            <MetricRow
              key={metric.metric}
              metric={metric}
              columns={columns}
              reports={reports}
              company={company}
            />
          ))}
        </TableBody>
      </Table>
      <MarkLegend values={series.flat()} />
    </>
  );
}

/**
 * All metrics in their groups. The names of the rows choose what the chart above shows. Where the whole table fits, its
 * header stays below the bar (`wide`: it needs a larger screen for that). Where it goes sideways nothing can stay on top,
 * so every group says the periods again: a frame of its own height would hide half of the rows without a word.
 */
export function GroupedTable({
  id,
  metrics,
  reports,
  chosen,
  hrefOf,
  onChoose,
  why,
  wide,
}: {
  id: string;
  metrics: Metric[];
  reports?: Reports;
  chosen: string | undefined;
  hrefOf: (metric: string) => string;
  /** Chooses in place; the address of `hrefOf` is for those without JavaScript, and to be shared. */
  onChoose?: (metric: string) => void;
  /** What to say of a metric that has no value in any of the columns. */
  why?: (metric: string) => string;
  wide: boolean;
}) {
  const series = metrics.map(({ values }) => values);
  const columns = columnsOf(series);
  if (columns.length === 0) return <NoData />;
  return (
    <>
      <Table
        id={id}
        className={cn(
          "cross-hair [&_a]:scroll-mt-16", // the height of the periods, which stay above the rows
          // The names have as much room as the values leave them, and the values of eight quarters stand closer.
          wide
            ? "@2xl/main:[&_tr>:first-child]:w-52 @2xl/main:[&_tr>:first-child]:min-w-52 [&_tr>:not(:first-child)]:pr-5 [&_tr>:not(:first-child)]:pl-2"
            : "@min-[54rem]/main:[&_tr>:first-child]:w-68 @min-[54rem]/main:[&_tr>:first-child]:min-w-68",
        )}
        frameClassName={cn(
          wide ? "@min-[68rem]/main:overflow-visible" : "@min-[54rem]/main:overflow-visible",
        )}
      >
        <Periods
          columns={columns}
          series={series}
          className={cn(
            "z-20 low:static",
            wide
              ? "@min-[68rem]/main:sticky @min-[68rem]/main:top-(--below-tabs)"
              : "@min-[54rem]/main:sticky @min-[54rem]/main:top-(--below-tabs)",
          )}
        />
        {groupMetrics(metrics).map(({ name, metrics: members }, group) => (
          <TableBody key={name} aria-label={name} className="last:[&>tr:last-child>*]:border-b-0">
            <TableRow data-group="" className="bg-band">
              {/* A cell and not a heading of rows: the metrics are the rows. */}
              <TableCell className={cn(FIXED, "bg-band py-1.5 text-caption font-medium text-ink-2")}>{name}</TableCell>
              {columns.map((column) => (
                <TableCell key={column.key} aria-hidden numeric className="py-1.5 pl-3 text-caption text-ink-2">
                  {/* The first group stands right below the header. */}
                  {group > 0 && (
                    <span className={wide ? "@min-[68rem]/main:hidden" : "@min-[54rem]/main:hidden"}>{column.label}</span>
                  )}
                </TableCell>
              ))}
            </TableRow>
            {members.map((metric) => (
              <MetricRow
                key={metric.metric}
                metric={metric}
                columns={columns}
                reports={reports}
                chosen={metric.metric === chosen}
                href={hrefOf(metric.metric)}
                onChoose={onChoose}
                why={why}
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
  return (
    <p className="border-t border-line px-4 py-3 text-sm text-ink-2">
      No financial data yet. It comes with the next update.
    </p>
  );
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
      <TableRow className="bg-bg">
        <TableHead className={cn(FIXED, "font-normal text-ink-3")}>
          {unitLabel("USD")}
        </TableHead>
        {columns.map((column) => {
          const end = periodEnd(series, column);
          return (
            <TableHead key={column.key} numeric data-period={column.label} className="pl-3 text-ink">
              {column.label}
              {end && (
                <span className="block font-normal text-ink-2">{formatDate(end)}</span>
              )}
            </TableHead>
          );
        })}
      </TableRow>
    </TableHeader>
  );
}

function MetricRow({
  metric: { metric, label, unit, values },
  columns,
  reports,
  company,
  chosen = false,
  href,
  onChoose,
  why = () => "Not in our data for this company",
}: {
  metric: Metric;
  columns: Column[];
  reports?: Reports;
  company?: string;
  chosen?: boolean;
  /** Where the name of the row leads. */
  href?: string;
  onChoose?: (metric: string) => void;
  why?: (metric: string) => string;
}) {
  const digits = digitsOf(values);
  const shown = columns.map((column) => ({ column, value: valueAt(values, column) }));
  function choose(event: MouseEvent) {
    if (onChoose === undefined || event.metaKey || event.ctrlKey || event.shiftKey || event.button !== 0) return;
    event.preventDefault();
    onChoose(metric);
  }
  const name = (
    <>
      {label} <span className="text-ink-3">{unitNote(unit)}</span>
    </>
  );
  return (
    <TableRow data-metric={label} data-chosen={chosen || undefined}>
      <TableHead scope="row" className={cn(FIXED, "py-2 text-sm font-normal text-ink", href && "p-0")}>
        {href ? (
          <Link
            href={href}
            prefetch={false}
            data-stays=""
            onClick={choose}
            aria-current={chosen || undefined}
            className="block px-4 py-2 transition-colors focus-visible:-outline-offset-2 hover:text-film active:bg-film-soft aria-current:text-film aria-current:shadow-[inset_3px_0_0_var(--film)]"
          >
            {name}
          </Link>
        ) : (
          name
        )}
      </TableHead>
      {shown.some(({ value }) => value !== undefined) ? (
        shown.map(({ column, value }) => (
          <TableCell key={column.key} numeric className="py-2 pl-3">
            <ValueCell value={value} label={label} company={company} reports={reports}>
              {value && formatValue(value.value, value.unit, digits)}
            </ValueCell>
          </TableCell>
        ))
      ) : (
        // One quiet line, and not a row of dashes.
        <TableCell colSpan={columns.length} className="py-2 pr-6 pl-3 text-caption text-ink-3">
          {/* It stays in view beside the name when the years go sideways. */}
          <span className="sticky left-40 inline-block max-w-40 whitespace-normal @2xl/main:max-w-none">
            {why(metric)}
          </span>
        </TableCell>
      )}
    </TableRow>
  );
}
