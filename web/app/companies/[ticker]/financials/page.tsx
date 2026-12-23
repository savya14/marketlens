import type { Metadata } from "next";
import { connection } from "next/server";

import { CompanyHeader } from "@/components/company-header";
import { CopyTable } from "@/components/copy-button";
import { GroupedTable } from "@/components/financials-table";
import { KeepInView } from "@/components/keep-in-view";
import { MetricChart } from "@/components/metric-chart";
import { LinkSegments } from "@/components/ui/segments";
import { Panel } from "@/components/ui/panel";
import {
  apiGet,
  getFinancials,
  knownTicker,
  LARGEST_PAGE,
  orNotFound,
  type Period,
  YEARS,
} from "@/lib/api/server";
import { companyTabs, financialsUrl } from "@/lib/company";
import { chosenMetric } from "@/lib/metrics";
import { columnsOf } from "@/lib/periods";

type Props = {
  params: Promise<{ ticker: string }>;
  searchParams: Promise<{ period?: string | string[]; metric?: string | string[] }>;
};

const TABLE = "all-metrics";
const VIEWS: Record<Period, string> = { annual: "Annual", quarterly: "Quarterly" };

export async function generateMetadata({ params }: Props): Promise<Metadata> {
  await connection();
  return { title: `${await knownTicker((await params).ticker)} financials` };
}

export default async function FinancialsPage({ params, searchParams }: Props) {
  await connection();
  const ticker = await knownTicker((await params).ticker);
  const asked = await searchParams;
  const period: Period = asked.period === "quarterly" ? "quarterly" : "annual";
  const [company, annual, { metrics }, { filings }] = await Promise.all([
    orNotFound(apiGet("/v1/companies/{ticker}", { path: { ticker } })),
    getFinancials(ticker, "annual"),
    getFinancials(ticker, period),
    apiGet("/v1/companies/{ticker}/filings", { path: { ticker }, query: { limit: LARGEST_PAGE } }),
  ]);
  const reports = new Set(filings.map(({ accession_no }) => accession_no));
  const metric = chosenMetric(metrics, asked.metric);
  return (
    <>
      <CompanyHeader company={company} metrics={annual.metrics} tabs={companyTabs(ticker, "financials")} />
      {/* On a large screen they are in the row of the tabs: the table gets the room, and they stay in reach. */}
      <div className="my-4 flex items-center justify-between gap-3 @3xl/main:sticky @3xl/main:top-(--below-bar) @3xl/main:z-26 @3xl/main:-mt-[calc(var(--tabs)+1px)] @3xl/main:mb-5.25 @3xl/main:ml-auto @3xl/main:h-(--tabs) @3xl/main:w-fit low:static">
        <LinkSegments
          label="Period"
          options={(Object.keys(VIEWS) as Period[]).map((view) => ({
            href: financialsUrl(ticker, view, metric?.metric),
            text: (
              <>
                {VIEWS[view]}
                <span className="@max-xl/main:sr-only">, {YEARS[view]} years</span>
              </>
            ),
            current: view === period,
          }))}
        />
        <CopyTable table={TABLE} />
      </div>
      {metric && (
        <KeepInView about={metric.metric}>
          <MetricChart
            metric={metric}
            columns={columnsOf(metrics.map(({ values }) => values))}
            reports={reports}
          />
        </KeepInView>
      )}
      <Panel aria-label="All metrics" className="mt-6 overflow-clip">
        <GroupedTable
          id={TABLE}
          metrics={metrics}
          reports={reports}
          chosen={metric?.metric}
          hrefOf={(each) => financialsUrl(ticker, period, each)}
          wide={period === "quarterly"}
        />
      </Panel>
    </>
  );
}
