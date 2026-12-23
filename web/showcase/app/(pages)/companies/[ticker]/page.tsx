import type { Metadata } from "next";

import { CompanyHeader, CompanyOpening } from "@/components/company-header";
import { ReportCard } from "@/components/company-reports";
import { KeyFinancials } from "@/components/key-financials";
import { apiGet, getCompanies, getFinancials } from "@/lib/api/server";
import { openingSentence } from "@/lib/company";

import { companyTabs, reportsOf, sectionHref } from "../../../../lib/demo";

type Props = { params: Promise<{ ticker: string }> };

export const dynamicParams = false;

export async function generateStaticParams() {
  return (await getCompanies()).map(({ ticker }) => ({ ticker }));
}

export async function generateMetadata({ params }: Props): Promise<Metadata> {
  const { ticker } = await params;
  const [{ name }, { metrics }] = await Promise.all([
    apiGet("/v1/companies/{ticker}", { path: { ticker } }),
    getFinancials(ticker, "annual"),
  ]);
  const sentence = openingSentence(name ?? ticker, metrics)?.map(({ text }) => text).join("");
  return {
    title: name ? `${name} (${ticker})` : ticker,
    description: `${sentence ?? ""} Key figures of five years, each with the filing it came from.`.trim(),
  };
}

export default async function CompanyPage({ params }: Props) {
  const { ticker } = await params;
  const [company, { metrics }, newest] = await Promise.all([
    apiGet("/v1/companies/{ticker}", { path: { ticker } }),
    getFinancials(ticker, "annual"),
    reportsOf(ticker),
  ]);
  const reports = new Set(newest.map(({ accession_no }) => accession_no));
  return (
    <>
      <CompanyHeader name={company.name} ticker={ticker} tabs={companyTabs(ticker)} />
      <CompanyOpening company={company} metrics={metrics} reports={reports} />
      <KeyFinancials metrics={metrics} reports={reports} />
      <section aria-labelledby="reports" className="mt-16">
        <h2 id="reports" className="mb-5 text-heading font-semibold">
          Newest reports
        </h2>
        <div className="grid gap-6 md:grid-cols-2">
          {newest.map((report) => (
            <ReportCard key={report.accession_no} report={report} hrefOf={sectionHref} />
          ))}
        </div>
      </section>
    </>
  );
}
