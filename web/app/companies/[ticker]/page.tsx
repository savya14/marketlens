import type { Metadata } from "next";
import { connection } from "next/server";

import { CompanyHeader, CompanyOpening } from "@/components/company-header";
import { ReportCard, ReportsTable } from "@/components/company-reports";
import { KeyFinancials } from "@/components/key-financials";
import { ALONE, TextLink } from "@/components/text-link";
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
      <CompanyHeader name={company.name} ticker={ticker} tabs={companyTabs(ticker, "overview")} />
      <CompanyOpening company={company} metrics={metrics} reports={reports} />
      <KeyFinancials metrics={metrics} reports={reports}>
        <p className="mt-4 flex flex-wrap gap-x-6 gap-y-2 text-sm pointer-coarse:gap-y-6">
          <TextLink href={`/companies/${ticker}/financials`} className={ALONE}>
            All metrics and quarters
          </TextLink>
          <TextLink href={`/compare?tickers=${ticker}`} className={ALONE}>
            Compare with others
          </TextLink>
        </p>
      </KeyFinancials>
      <section aria-labelledby="reports" className="mt-16">
        <h2 id="reports" className="mb-5 text-heading font-semibold">
          Reports
        </h2>
        <div className="grid gap-x-16 gap-y-8 lg:grid-cols-[22rem_minmax(0,1fr)]">
          {newest && <ReportCard report={newest} />}
          <ReportsTable filings={filings} />
        </div>
      </section>
    </>
  );
}
