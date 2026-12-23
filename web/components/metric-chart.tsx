import { ValueCell } from "@/components/financials-table";
import { PeriodChart } from "@/components/period-chart";
import type { Schemas } from "@/lib/api/client";
import { formatDate, formatRounded } from "@/lib/format";
import { type Column, newestOf, periodLabel } from "@/lib/periods";

/** One metric, large: its newest value, and all of them against an axis. */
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
    <section
      aria-labelledby="chosen-metric"
      className="grid gap-x-12 gap-y-6 pt-7 lg:grid-cols-[17rem_minmax(0,1fr)]"
    >
      <div>
        <h2 id="chosen-metric" className="text-heading font-semibold">
          {label}
        </h2>
        {newest ? (
          <>
            <p className="mt-3 text-title font-semibold">
              <ValueCell
                label={label}
                value={newest}
                reports={reports}
                className="underline-offset-[0.22em]"
              >
                {formatRounded(newest.value, newest.unit)}
              </ValueCell>
            </p>
            <p className="mt-1 text-caption text-ink-2">{whenOf(newest)}</p>
          </>
        ) : (
          <p className="mt-3 text-sm text-ink-2">
            The company does not report this as a figure of its own. Choose another metric in the
            table.
          </p>
        )}
        {newest && (
          <p className="mt-4 text-caption text-ink-3">
            Choose a row of the table to see another metric.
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
          // A low window keeps room for the table: that is what the page is for.
          className="h-56 sm:h-64 lg:h-[clamp(10rem,26dvh,16rem)]"
        />
      )}
    </section>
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
