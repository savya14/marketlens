import type { Metadata } from "next";
import { connection } from "next/server";

import { CompanyHeader } from "@/components/company-header";
import { CopyTable } from "@/components/copy-button";
import { GroupedTable } from "@/components/financials-table";
import { KeepInView } from "@/components/keep-in-view";
import { MetricChart } from "@/components/metric-chart";
import { LinkSegments } from "@/components/ui/segments";
import { apiGet, getFinancials, knownTicker, LARGEST_PAGE, type Period, YEARS } from "@/lib/api/server";
import { companyTabs, financialsUrl } from "@/lib/company";
import { chosenMetric } from "@/lib/metrics";
import { columnsOf } from "@/lib/periods";

type Props = {
  params: Promise<{ ticker: string }>;
  searchParams: Promise<{ period?: string | string[]; metric?: string | string[] }>;
};

const TABLE = "all-metrics";
const VIEWS: Record<Period, string> = {
  annual: `Annual, ${YEARS.annual} years`,
  quarterly: `Quarterly, ${YEARS.quarterly} years`,
};

export async function generateMetadata({ params }: Props): Promise<Metadata> {
  await connection();
  return { title: `${await knownTicker((await params).ticker)} financials` };
}

export default async function FinancialsPage({ params, searchParams }: Props) {
  await connection();
  const ticker = await knownTicker((await params).ticker);
  const asked = await searchParams;
  const period: Period = asked.period === "quarterly" ? "quarterly" : "annual";
  const [{ name, metrics }, { filings }] = await Promise.all([
    getFinancials(ticker, period),
    apiGet("/v1/companies/{ticker}/filings", { path: { ticker }, query: { limit: LARGEST_PAGE } }),
  ]);
  const reports = new Set(filings.map(({ accession_no }) => accession_no));
  const metric = chosenMetric(metrics, asked.metric);
  return (
    <>
      <CompanyHeader name={name} ticker={ticker} tabs={companyTabs(ticker, "financials")} />
      {metric && (
        <KeepInView about={metric.metric}>
          <MetricChart
            metric={metric}
            columns={columnsOf(metrics.map(({ values }) => values))}
            reports={reports}
          />
        </KeepInView>
      )}
      <div className="mt-10 mb-3 flex flex-wrap items-center justify-between gap-3">
        <LinkSegments
          label="Period"
          options={(Object.keys(VIEWS) as Period[]).map((view) => ({
            href: financialsUrl(ticker, view, metric?.metric),
            text: VIEWS[view],
            current: view === period,
          }))}
        />
        <CopyTable table={TABLE} />
      </div>
      <GroupedTable
        id={TABLE}
        metrics={metrics}
        reports={reports}
        chosen={metric?.metric}
        hrefOf={(each) => financialsUrl(ticker, period, each)}
        wide={period === "quarterly"}
      />
    </>
  );
}
