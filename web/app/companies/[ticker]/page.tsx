import type { Metadata } from "next";
import { connection } from "next/server";

import { CompanyDetails, CompanyHeader, CompanyOpening } from "@/components/company-header";
import { NewestReports, ReportsTable } from "@/components/company-reports";
import { KeyFinancials } from "@/components/key-financials";
import { Page } from "@/components/page";
import { MoreLink } from "@/components/text-link";
import { Panel, PanelHead } from "@/components/ui/panel";
import {
  apiGet,
  getCompanies,
  getFiling,
  getFinancials,
  getRevenues,
  knownTicker,
  LARGEST_PAGE,
  orNotFound,
} from "@/lib/api/server";
import { companyTabs, financialsUrl, plainText, yearSentence } from "@/lib/company";
import { companyName, nameAndTicker } from "@/lib/company-names";
import { comparisonWith, peersOf } from "@/lib/compare";

type Props = { params: Promise<{ ticker: string }> };

export async function generateMetadata({ params }: Props): Promise<Metadata> {
  await connection();
  const ticker = await knownTicker((await params).ticker);
  const { metrics, name } = await getFinancials(ticker, "annual");
  const readable = companyName(ticker, name);
  return {
    title: nameAndTicker(ticker, name),
    description: plainText(yearSentence(readable, metrics)) || undefined,
  };
}

export default async function CompanyPage({ params }: Props) {
  await connection();
  const ticker = await knownTicker((await params).ticker);
  const [company, { filings }, annual, quarterly, companies, revenues] = await Promise.all([
    orNotFound(apiGet("/v1/companies/{ticker}", { path: { ticker } })),
    apiGet("/v1/companies/{ticker}/filings", { path: { ticker }, query: { limit: LARGEST_PAGE } }),
    getFinancials(ticker, "annual"),
    getFinancials(ticker, "quarterly"),
    getCompanies(),
    getRevenues(),
  ]);
  const newest = ["10-K", "10-Q"]
    .flatMap((form) => filings.find(({ form_type }) => form_type === form) ?? [])
    .sort((one, other) => other.filing_date.localeCompare(one.filing_date));
  const reports = filings.map(({ accession_no }) => accession_no);
  const peers = peersOf(ticker, companies, (peer) => revenues?.[peer]?.value);
  return (
    <Page>
      <CompanyHeader company={company} tabs={companyTabs(ticker, "overview", comparisonWith(ticker, peers))} />
      <CompanyOpening
        company={company}
        annual={annual.metrics}
        quarterly={quarterly.metrics}
        reports={new Set(reports)}
        reported={filings[0]?.period_of_report}
      />
      <KeyFinancials
        annual={annual.metrics}
        quarterly={quarterly.metrics}
        reports={reports}
        more={{
          annual: <MoreLink href={financialsUrl(ticker, "annual")}>All 18 metrics</MoreLink>,
          quarterly: <MoreLink href={financialsUrl(ticker, "quarterly")}>All 18 metrics</MoreLink>,
        }}
      />
      <div className="mt-10 space-y-4">
        <NewestReports reports={await Promise.all(newest.map(({ accession_no }) => getFiling(accession_no)))} />
        <Panel aria-labelledby="reports" className="overflow-clip">
          <PanelHead id="reports" title="All reports" count={filings.length} />
          <ReportsTable filings={filings} />
        </Panel>
        <CompanyDetails company={company} metrics={annual.metrics} />
      </div>
    </Page>
  );
}
