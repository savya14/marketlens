"use client"; // A row of the table decides what the chart shows, and the address says it.

import { CopyTable } from "@/components/copy-button";
import { CsvButton } from "@/components/csv-button";
import { GroupedTable } from "@/components/financials-table";
import { KeepInView } from "@/components/keep-in-view";
import { PERIOD_NAMES } from "@/components/key-financials";
import { MetricChart } from "@/components/metric-chart";
import { PrintedSources } from "@/components/printed-sources";
import { Panel } from "@/components/ui/panel";
import { LinkSegments } from "@/components/ui/segments";
import { setQuery, useQuery } from "@/lib/address";
import type { Schemas } from "@/lib/api/client";
import type { Period } from "@/lib/api/server";
import { type Elsewhere, whyEmpty } from "@/lib/company";
import { DEFAULT_METRIC } from "@/lib/compare";
import { chosenMetric } from "@/lib/metrics";
import { columnsOf } from "@/lib/periods";

const TABLE = "all-metrics";

/** An address with the metric of the chart; revenue is left out. */
function withMetric(href: string, metric: string | undefined): string {
  if (metric === undefined || metric === DEFAULT_METRIC) return href;
  return `${href}${href.includes("?") ? "&" : "?"}metric=${metric}`;
}

/** All metrics of a company by year or by quarter, and one of them large above the table. */
export function FinancialsView({
  ticker,
  period,
  metrics,
  elsewhere,
  reports,
  links,
  query,
}: {
  ticker: string;
  period: Period;
  metrics: Schemas["MetricSeries"][];
  /** Where a metric without a value has some. */
  elsewhere: Elsewhere;
  /** The accession numbers of the reports that have a page here. */
  reports: string[];
  links: Record<Period, string>;
  /** What the server knows of the address. */
  query?: string;
}) {
  const metric = chosenMetric(metrics, useQuery(query).get("metric"));
  const known = new Set(reports);
  const why = (each: string) => whyEmpty(each, period, elsewhere);
  return (
    <>
      {/* On a large screen they are in the row of the tabs: the table gets the room, and they stay in reach. */}
      <div className="my-4 flex items-center justify-between gap-2 @3xl/main:sticky @3xl/main:top-(--below-bar) @3xl/main:z-26 @3xl/main:-mt-[calc(var(--tabs)+1px)] @3xl/main:mb-5.25 @3xl/main:ml-auto @3xl/main:h-(--tabs) @3xl/main:w-fit low:static print:hidden">
        <LinkSegments
          label="Period"
          options={(Object.keys(PERIOD_NAMES) as Period[]).map((view) => ({
            href: withMetric(links[view], metric?.metric),
            text: PERIOD_NAMES[view],
            current: view === period,
          }))}
        />
        <div className="flex gap-2">
          <span className="contents @max-3xl/main:hidden">
            <CopyTable table={TABLE} />
          </span>
          <CsvButton ticker={ticker} period={period} metrics={metrics} />
        </div>
      </div>
      {metric && (
        <KeepInView about={metric.metric}>
          <MetricChart
            metric={metric}
            columns={columnsOf(metrics.map(({ values }) => values))}
            reports={known}
            empty={why(metric.metric)}
          />
        </KeepInView>
      )}
      <Panel aria-label="All metrics" className="mt-6 overflow-clip">
        <GroupedTable
          id={TABLE}
          metrics={metrics}
          reports={known}
          chosen={metric?.metric}
          hrefOf={(each) => withMetric(links[period], each)}
          onChoose={(each) => setQuery({ metric: each === DEFAULT_METRIC ? undefined : each })}
          why={why}
          wide={period === "quarterly"}
        />
      </Panel>
      <PrintedSources metrics={metrics} />
    </>
  );
}
