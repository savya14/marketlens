"use client"; // Years or quarters is the visitor's choice, and both are in the page.

import { type ReactNode, useState } from "react";

import { FinancialsTable, ValueCell } from "@/components/financials-table";
import { PeriodChart } from "@/components/period-chart";
import { PrintedSources } from "@/components/printed-sources";
import { Swap } from "@/components/swap";
import { Panel, PanelHead } from "@/components/ui/panel";
import { ButtonSegments } from "@/components/ui/segments";
import type { Schemas } from "@/lib/api/client";
import type { Period } from "@/lib/api/server";
import { KEY_METRICS, newestDay } from "@/lib/company";
import { formatRounded } from "@/lib/format";
import { shortLabel } from "@/lib/metrics";
import { type Column, columnsOf, newestOf, periodLabel } from "@/lib/periods";

type Metric = Schemas["MetricSeries"];

export const PERIOD_NAMES: Record<Period, string> = { annual: "Years", quarterly: "Quarters" };

/** The six metrics that every company has: each as a chart with its newest value, and all as a table. */
export function KeyFinancials({
  annual,
  quarterly,
  reports,
  more,
}: {
  annual: Metric[];
  quarterly: Metric[];
  /** The accession numbers of the reports that have a page here. */
  reports?: string[];
  /** Where all metrics are, by year and by quarter. */
  more: Record<Period, ReactNode>;
}) {
  const [period, setPeriod] = useState<Period>("annual");
  const known = new Set(reports);
  const key = (period === "annual" ? annual : quarterly).filter(({ metric }) => KEY_METRICS.includes(metric));
  const columns = columnsOf(key.map(({ values }) => values));
  const newest = newestOf(quarterly.find(({ metric }) => metric === "revenue")?.values ?? []);
  const newer = newest !== undefined && newest.period_end > (newestDay(annual) ?? "");
  return (
    <section aria-labelledby="key-financials">
      <div className="mb-3 flex min-h-11 flex-wrap items-center justify-between gap-3">
        <h2 id="key-financials" className="font-display text-heading">
          Key financials
        </h2>
        <div className="flex items-center gap-3 noscript:hidden print:hidden">
          {/* The first figures that somebody sees are those of a year, and can be some months old. */}
          {newer && period === "annual" && (
            <p className="text-caption text-ink-2">Newer: {periodLabel(newest.fiscal_year, newest.fiscal_period)}</p>
          )}
          <ButtonSegments label="Period" options={PERIOD_NAMES} chosen={period} onChoose={setPeriod} />
        </div>
      </div>
      <Swap name={period} how="flat">
        <div className="space-y-4">
          {columns.length > 0 && (
            // The lines between the figures are the ground that shows between them.
            <div className="panel grid grid-cols-1 gap-px overflow-clip bg-line @xl/main:grid-cols-2 @4xl/main:grid-cols-3">
              {key.map((metric) => (
                <MetricFigure key={metric.metric} metric={metric} columns={columns} reports={known} />
              ))}
            </div>
          )}
          <Panel aria-label="Key financials as a table" className="overflow-clip">
            <PanelHead level="h3" title={period === "annual" ? "The last five years" : "The quarters of two years"}>
              <span className="contents print:hidden">{more[period]}</span>
            </PanelHead>
            <FinancialsTable metrics={key} reports={known} />
          </Panel>
        </div>
      </Swap>
      <PrintedSources metrics={key} />
    </section>
  );
}

function MetricFigure({
  metric: { metric, label, values },
  columns,
  reports,
}: {
  metric: Metric;
  columns: Column[];
  reports?: ReadonlySet<string>;
}) {
  const newest = newestOf(values);
  return (
    // On the smallest phone the chart gives way, not the number.
    <figure className="grid grid-cols-[minmax(max-content,1fr)_minmax(0,7.5rem)] items-end gap-x-4 bg-card px-4 pt-3.5 pb-3 @xl/main:block">
      <figcaption data-keep="label">
        <span className="flex justify-between gap-3 text-sm text-ink-2">
          {shortLabel(metric, label)}
          <span className="text-ink-3 tabular-nums @max-xl/main:sr-only">
            {newest && periodLabel(newest.fiscal_year, newest.fiscal_period)}
          </span>
        </span>
        <span className="mt-1 block font-medium">
          {/* The link itself has the size, so that its mark and its receipt go around the large digits. */}
          <ValueCell label={label} value={newest} reports={reports} className="text-figure">
            {newest && <Amount text={formatRounded(newest.value, newest.unit)} />}
          </ValueCell>
        </span>
      </figcaption>
      {newest && (
        <div className="@xl/main:mt-4">
          <PeriodChart
            label={label}
            values={values}
            columns={columns}
            reports={reports}
            className="h-14 @xl/main:h-26"
          />
        </div>
      )}
    </figure>
  );
}

/** "$215.9 billion" with a small second word, for a value in the size of a figure: the eye looks for the first. */
export function Amount({ text }: { text: string }) {
  const [amount, ...unit] = text.split(" ");
  return (
    <>
      {amount}
      {unit.length > 0 && <span className="text-base"> {unit.join(" ")}</span>}
    </>
  );
}
