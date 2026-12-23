import type { Metadata } from "next";

import { CompanyHeading, KEY_METRICS } from "@/components/company-heading";
import { FilingsTable } from "@/components/filings-table";
import { FinancialsTable } from "@/components/financials-table";
import { TextLink } from "@/components/text-link";
import { apiGet, getCompanies, getFinancials } from "@/lib/api/server";

import { newestReport } from "../../../lib/demo";

type Props = { params: Promise<{ ticker: string }> };

export const dynamicParams = false;

export async function generateStaticParams() {
  return (await getCompanies()).map(({ ticker }) => ({ ticker }));
}

export async function generateMetadata({ params }: Props): Promise<Metadata> {
  return { title: (await params).ticker };
}

export default async function CompanyPage({ params }: Props) {
  const { ticker } = await params;
  const [company, financials, report] = await Promise.all([
    apiGet("/v1/companies/{ticker}", { path: { ticker } }),
    getFinancials(ticker, "annual"),
    newestReport(ticker),
  ]);
  return (
    <>
      <CompanyHeading company={company} />
      <section aria-labelledby="key-financials" className="mb-12">
        <h2 id="key-financials" className="mb-3 text-lg font-semibold">
          Key financials
        </h2>
        <FinancialsTable
          metrics={financials.metrics.filter(({ metric }) => KEY_METRICS.includes(metric))}
        />
        <p className="mt-3 text-sm">
          <TextLink href="/compare">Compare with others</TextLink>
        </p>
      </section>
      <section aria-labelledby="newest-report">
        <h2 id="newest-report" className="mb-3 text-lg font-semibold">
          Newest report
        </h2>
        <FilingsTable filings={report ? [report] : []} />
      </section>
    </>
  );
}
