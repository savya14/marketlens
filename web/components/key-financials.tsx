import type { ReactNode } from "react";

import { FinancialsTable, ValueCell } from "@/components/financials-table";
import { PeriodChart } from "@/components/period-chart";
import type { Schemas } from "@/lib/api/client";
import { KEY_METRICS } from "@/lib/company";
import { formatRounded } from "@/lib/format";
import { type Column, columnsOf, newestOf, periodLabel } from "@/lib/periods";

type Metric = Schemas["MetricSeries"];

/** The six metrics that every company has: each as a chart with its newest value, and all as a table. */
export function KeyFinancials({
  metrics,
  reports,
  children,
}: {
  metrics: Metric[];
  reports?: ReadonlySet<string>;
  /** Where to go for more. */
  children?: ReactNode;
}) {
  const key = metrics.filter(({ metric }) => KEY_METRICS.includes(metric));
  const columns = columnsOf(key.map(({ values }) => values));
  return (
    <section aria-labelledby="key-financials">
      <h2 id="key-financials" className="sr-only">
        Key financials
      </h2>
      {columns.length > 0 && (
        <div className="mb-10 grid gap-x-12 gap-y-6 sm:grid-cols-2 sm:gap-y-10 lg:grid-cols-3">
          {key.map((metric) => (
            <MetricFigure key={metric.metric} metric={metric} columns={columns} reports={reports} />
          ))}
        </div>
      )}
      <FinancialsTable metrics={key} reports={reports} />
      {children}
    </section>
  );
}

function MetricFigure({
  metric: { label, values },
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
    <figure className="grid grid-cols-[minmax(10.75rem,1fr)_minmax(0,9rem)] items-end gap-x-4 border-t border-line pt-4 sm:block">
      <figcaption>
        <span className="block text-sm text-ink-2">
          {label}
          {newest && `, ${periodLabel(newest.fiscal_year, newest.fiscal_period)}`}
        </span>
        <span className="mt-1 block text-figure font-semibold">
          <ValueCell label={label} value={newest} reports={reports} className="underline-offset-[0.22em]">
            {newest && formatRounded(newest.value, newest.unit)}
          </ValueCell>
        </span>
      </figcaption>
      {newest && (
        <div className="sm:mt-5">
          <PeriodChart
            label={label}
            values={values}
            columns={columns}
            reports={reports}
            className="h-14 sm:h-28"
          />
        </div>
      )}
    </figure>
  );
}
