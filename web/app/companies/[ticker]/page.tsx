import type { Metadata } from "next";
import { connection } from "next/server";

import { CompanyHeader, CompanyOpening } from "@/components/company-header";
import { ReportCard, ReportsTable } from "@/components/company-reports";
import { KeyFinancials } from "@/components/key-financials";
import { MoreLink } from "@/components/text-link";
import { Panel, PanelHead } from "@/components/ui/panel";
import {
  apiGet,
  getFiling,
  getFinancials,
  knownTicker,
  LARGEST_PAGE,
  orNotFound,
} from "@/lib/api/server";
import { companyTabs } from "@/lib/company";

type Props = { params: Promise<{ ticker: string }> };

export async function generateMetadata({ params }: Props): Promise<Metadata> {
  await connection();
  return { title: await knownTicker((await params).ticker) };
}

export default async function CompanyPage({ params }: Props) {
  await connection();
  const ticker = await knownTicker((await params).ticker);
  const [company, { filings }, { metrics }] = await Promise.all([
    orNotFound(apiGet("/v1/companies/{ticker}", { path: { ticker } })),
    apiGet("/v1/companies/{ticker}/filings", { path: { ticker }, query: { limit: LARGEST_PAGE } }),
    getFinancials(ticker, "annual"),
  ]);
  const newest = filings[0] && (await getFiling(filings[0].accession_no));
  const reports = new Set(filings.map(({ accession_no }) => accession_no));
  return (
    <>
      <CompanyHeader company={company} metrics={metrics} tabs={companyTabs(ticker, "overview")} />
      <CompanyOpening company={company} metrics={metrics} reports={reports} />
      <KeyFinancials metrics={metrics} reports={reports}>
        <MoreLink href={`/companies/${ticker}/financials`}>All metrics and quarters</MoreLink>
      </KeyFinancials>
      <div className="mt-6 grid grid-cols-1 items-start gap-6 @4xl/main:grid-cols-[22rem_minmax(0,1fr)]">
        {newest && <ReportCard report={newest} />}
        <Panel aria-labelledby="reports" className="overflow-clip">
          <PanelHead id="reports" title="Reports" count={filings.length} />
          <ReportsTable filings={filings} />
        </Panel>
      </div>
    </>
  );
}
