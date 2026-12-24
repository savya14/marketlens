import type { Metadata } from "next";
import { connection } from "next/server";

import { CompanyHeader } from "@/components/company-header";
import { FinancialsView } from "@/components/financials-view";
import { Page } from "@/components/page";
import {
  apiGet,
  getCompanies,
  getElsewhere,
  getFinancials,
  getRevenues,
  knownTicker,
  LARGEST_PAGE,
  orNotFound,
  type Period,
} from "@/lib/api/server";
import { companyTabs, financialsUrl } from "@/lib/company";
import { companyName } from "@/lib/company-names";
import { comparisonWith, peersOf } from "@/lib/compare";

type Props = {
  params: Promise<{ ticker: string }>;
  searchParams: Promise<{ period?: string | string[]; metric?: string | string[] }>;
};

export async function generateMetadata({ params }: Props): Promise<Metadata> {
  await connection();
  const ticker = await knownTicker((await params).ticker);
  const { name } = await getFinancials(ticker, "annual");
  return { title: `${companyName(ticker, name)} (${ticker}) financials` };
}

export default async function FinancialsPage({ params, searchParams }: Props) {
  await connection();
  const ticker = await knownTicker((await params).ticker);
  const asked = await searchParams;
  const period: Period = asked.period === "quarterly" ? "quarterly" : "annual";
  const [company, { metrics }, elsewhere, { filings }, companies, revenues] = await Promise.all([
    orNotFound(apiGet("/v1/companies/{ticker}", { path: { ticker } })),
    getFinancials(ticker, period),
    getElsewhere(ticker, period),
    apiGet("/v1/companies/{ticker}/filings", { path: { ticker }, query: { limit: LARGEST_PAGE } }),
    getCompanies(),
    getRevenues(),
  ]);
  const peers = peersOf(ticker, companies, (peer) => revenues?.[peer]?.value);
  return (
    <Page>
      <CompanyHeader company={company} tabs={companyTabs(ticker, "financials", comparisonWith(ticker, peers))} />
      <FinancialsView
        ticker={ticker}
        period={period}
        metrics={metrics}
        elsewhere={elsewhere}
        reports={filings.map(({ accession_no }) => accession_no)}
        links={{ annual: financialsUrl(ticker, "annual"), quarterly: financialsUrl(ticker, "quarterly") }}
        query={typeof asked.metric === "string" ? `?metric=${encodeURIComponent(asked.metric)}` : undefined}
      />
    </Page>
  );
}
