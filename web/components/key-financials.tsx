import type { ReactNode } from "react";

import { FinancialsTable, ValueCell } from "@/components/financials-table";
import { PeriodChart } from "@/components/period-chart";
import { Panel, PanelHead } from "@/components/ui/panel";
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
    <section aria-labelledby="key-financials" className="space-y-6">
      {columns.length > 0 && (
        // The lines between the figures are the ground that shows between them.
        <div className="panel grid grid-cols-1 gap-px overflow-clip bg-line @xl/main:grid-cols-2 @4xl/main:grid-cols-3">
          {key.map((metric) => (
            <MetricFigure key={metric.metric} metric={metric} columns={columns} reports={reports} />
          ))}
        </div>
      )}
      <Panel className="overflow-clip">
        <PanelHead id="key-financials" title="Key financials">
          {children}
        </PanelHead>
        <FinancialsTable metrics={key} reports={reports} />
      </Panel>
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
    <figure className="grid grid-cols-[minmax(10.5rem,1fr)_minmax(0,9rem)] items-end gap-x-4 bg-card px-4 pt-3.5 pb-3 @xl/main:block">
      <figcaption>
        <span className="flex justify-between gap-3 text-sm text-ink-2">
          {label}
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
