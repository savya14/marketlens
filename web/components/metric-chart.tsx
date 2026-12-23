import { ValueCell } from "@/components/financials-table";
import { Amount } from "@/components/key-financials";
import { PeriodChart } from "@/components/period-chart";
import { Panel } from "@/components/ui/panel";
import type { Schemas } from "@/lib/api/client";
import { formatDate, formatRounded } from "@/lib/format";
import { type Column, newestOf, periodLabel } from "@/lib/periods";

/** One metric, large: its newest value, and all of them against an axis. It is low, so that the table has the room. */
export function MetricChart({
  metric: { label, values },
  columns,
  reports,
}: {
  metric: Schemas["MetricSeries"];
  columns: Column[];
  reports?: ReadonlySet<string>;
}) {
  const newest = newestOf(values);
  return (
    <Panel
      aria-labelledby="chosen-metric"
      className="grid gap-x-10 gap-y-4 px-4 pt-3.5 pb-3 @3xl/main:grid-cols-[15rem_minmax(0,1fr)]"
    >
      <div>
        <h2 id="chosen-metric" className="text-lead font-medium">
          {label}
        </h2>
        {newest ? (
          <>
            <p className="mt-1.5 font-medium">
              <ValueCell label={label} value={newest} reports={reports} className="underline-offset-[0.22em]">
                <Amount text={formatRounded(newest.value, newest.unit)} />
              </ValueCell>
            </p>
            <p className="mt-1 text-caption text-ink-2">{whenOf(newest)}</p>
            <p className="mt-3 text-caption text-ink-3 @max-3xl/main:hidden">
              Choose a row of the table to see another metric.
            </p>
          </>
        ) : (
          <p className="mt-2 text-sm text-ink-2">
            The company does not report this as a figure of its own. Choose another metric in the table.
          </p>
        )}
      </div>
      {newest && (
        <PeriodChart
          axis
          label={label}
          values={values}
          columns={columns}
          reports={reports}
          className="mt-1.5 h-28 @3xl/main:h-[clamp(7rem,17dvh,11rem)]"
        />
      )}
    </Panel>
  );
}

/** "FY2026, Jan 27, 2025 to Jan 25, 2026", or "FY2026, as of Jan 25, 2026" for a balance. */
function whenOf({
  fiscal_year,
  fiscal_period,
  period_start,
  period_end,
  count_date,
}: Schemas["MetricValue"]) {
  const days =
    count_date !== null
      ? `counted on ${formatDate(count_date)}`
      : `${period_start === null ? "as of" : `${formatDate(period_start)} to`} ${formatDate(period_end)}`;
  return `${periodLabel(fiscal_year, fiscal_period)}, ${days}`;
}
