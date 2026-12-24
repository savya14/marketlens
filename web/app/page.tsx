import type { Metadata } from "next";
import { connection } from "next/server";
import { Suspense } from "react";

import { CompanyBrowser } from "@/components/company-browser";
import { ComparisonView } from "@/components/comparison-view";
import { Day } from "@/components/day";
import { FourFigures } from "@/components/four-figures";
import { LatestFilings } from "@/components/latest-filings";
import { Mistakes } from "@/components/mistakes";
import { LIST_ID } from "@/components/nav-links";
import { Page } from "@/components/page";
import { PageHead } from "@/components/page-head";
import { MoreLink, SecLink, TextLink } from "@/components/text-link";
import { Panel, PanelHead } from "@/components/ui/panel";
import type { Schemas } from "@/lib/api/client";
import { apiGet, getCompanies, getFinancials, LARGEST_PAGE } from "@/lib/api/server";
import { KEY_METRICS } from "@/lib/company";
import { rowOf } from "@/lib/company-rows";
import { comparisonQuery, DEFAULT_METRIC, firstCompared } from "@/lib/compare";
import { queryWith } from "@/lib/query";
import { formatDate } from "@/lib/format";
import { ALL_GAPS } from "@/lib/gaps";
import { ALL_METRICS } from "@/lib/metrics";
import { inSectors } from "@/lib/search";

const SHOWN_FILINGS = 10;

type Asked = Record<string, string | string[] | undefined>;
type Props = { searchParams: Promise<Asked> };
type Company = Schemas["CompanyItem"];

export const metadata: Metadata = { title: "Dashboard" };

/** The first page of the app: what is there, a comparison, every company, and what is new or known to be wrong. */
export default async function DashboardPage({ searchParams }: Props) {
  // Render on request: an image build has no API to ask. The fetches themselves are still cached.
  await connection();
  const [companies, { filings }] = await Promise.all([
    getCompanies(),
    apiGet("/v1/filings", { query: { limit: LARGEST_PAGE } }),
  ]);
  const query = asText(await searchParams);
  const reports = filings.map(({ accession_no }) => accession_no);
  const newest = filings[0]?.filing_date;
  return (
    <Page>
      <PageHead title="Dashboard">
        {companies.length} US companies, every number with its filing.
        {newest && (
          <>
            {" "}
            The newest report is from <Day>{newest}</Day>.
          </>
        )}
      </PageHead>
      <div className="space-y-4">
        <FourFigures
          figures={[
            { name: "Companies", value: String(companies.length), note: "from the S&P 500" },
            {
              name: "Sectors",
              value: String(inSectors(companies).filter(({ sector }) => sector !== null).length),
              note: "all of the S&P 500",
            },
            { name: "Figures", value: String(ALL_METRICS.length), note: "for each company, by year and by quarter" },
            {
              name: "Newest report",
              value: newest ? formatDate(newest) : "—",
              note: "the day it was filed with the SEC",
            },
          ]}
        />
        {/* The names are here at once; the figures of 50 companies may have to be fetched first. */}
        <Suspense fallback={<Companies companies={companies} query={query} reports={reports} loading />}>
          <Figures companies={companies} query={query} reports={reports} />
        </Suspense>
        <div className="grid grid-cols-1 items-start gap-4 @4xl/main:grid-cols-2">
          <Panel aria-labelledby="latest-filings" className="overflow-clip">
            <PanelHead id="latest-filings" title="Latest filings">
              <MoreLink href="/filings">View all</MoreLink>
            </PanelHead>
            <LatestFilings filings={filings.slice(0, SHOWN_FILINGS)} />
          </Panel>
          <Mistakes>
            <SecLink href={ALL_GAPS} className="text-sm">
              The full list
            </SecLink>
          </Mistakes>
        </div>
      </div>
    </Page>
  );
}

type Shared = { companies: Company[]; query: string; reports: string[] };

/** The comparison and the table with the figures of every company. */
async function Figures({ companies, query, reports }: Shared) {
  const start = { tickers: firstCompared(companies), metric: DEFAULT_METRIC, period: "annual" } as const;
  let annual: Map<string, Schemas["MetricSeries"][]>;
  try {
    annual = new Map(
      await Promise.all(
        companies.map(async ({ ticker }) => [ticker, (await getFinancials(ticker, "annual")).metrics] as const),
      ),
    );
  } catch {
    // Without all of them there are none: a dash would say that a company does not have the figure.
    return <Companies companies={companies} query={query} reports={reports} failed />;
  }
  const inPage = Object.fromEntries(
    start.tickers.map((ticker) => [
      ticker,
      {
        annual: (annual.get(ticker) ?? []).filter(({ metric }) => KEY_METRICS.includes(metric)),
        quarterly: [],
      },
    ]),
  );
  return (
    <>
      <ComparisonView
        companies={companies.map(({ ticker, name, sector }) => ({ ticker, name, sector }))}
        start={start}
        inPage={inPage}
        metrics={KEY_METRICS.map((metric) => ({
          metric,
          href: `/compare${queryWith("", comparisonQuery({ ...start, metric }))}`,
        }))}
        address="query"
        query={query}
        page="/compare"
        reports={reports}
      />
      <Companies companies={companies} query={query} reports={reports} annual={annual} />
    </>
  );
}

function Companies({
  companies,
  query,
  reports,
  annual,
  loading = false,
  failed = false,
}: Shared & { annual?: Map<string, Schemas["MetricSeries"][]>; loading?: boolean; failed?: boolean }) {
  return (
    <>
      {loading && <div aria-hidden className="panel h-[37rem]" />}
      <Panel id={LIST_ID} aria-label="Companies" className="scroll-mt-(--below-bar) overflow-clip">
        <PanelHead title="Companies" count={companies.length}>
          <span className="text-caption text-ink-2">Newest fiscal year, in billions of dollars</span>
        </PanelHead>
        {failed && (
          <p role="alert" className="mx-4 mb-3 border-l-2 border-negative py-1 pl-4 text-sm">
            The figures could not be loaded. <TextLink href="/">Try again</TextLink>
          </p>
        )}
        <CompanyBrowser
          rows={companies.map((company) => rowOf(company, annual?.get(company.ticker) ?? [], KEY_METRICS))}
          metrics={failed ? [] : KEY_METRICS}
          list="/"
          reports={reports}
          loading={loading}
          query={query}
        />
      </Panel>
    </>
  );
}

/** The address as the browser has it, for the parts of the page that read it there. */
function asText(asked: Asked): string {
  const params = new URLSearchParams();
  for (const [name, value] of Object.entries(asked)) {
    if (typeof value === "string") params.set(name, value);
  }
  return params.size === 0 ? "" : `?${params}`;
}
