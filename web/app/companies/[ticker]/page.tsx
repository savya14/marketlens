import type { Metadata } from "next";
import { connection } from "next/server";

import { CompanyHeading, KEY_METRICS } from "@/components/company-heading";
import { FilingsTable } from "@/components/filings-table";
import { FinancialsTable } from "@/components/financials-table";
import { TextLink } from "@/components/text-link";
import { apiGet, getFinancials, knownTicker, LARGEST_PAGE, orNotFound } from "@/lib/api/server";

type Props = { params: Promise<{ ticker: string }> };

export async function generateMetadata({ params }: Props): Promise<Metadata> {
  await connection();
  return { title: await knownTicker((await params).ticker) };
}

export default async function CompanyPage({ params }: Props) {
  await connection();
  const ticker = await knownTicker((await params).ticker);
  const [company, { filings }, financials] = await Promise.all([
    orNotFound(apiGet("/v1/companies/{ticker}", { path: { ticker } })),
    apiGet("/v1/companies/{ticker}/filings", { path: { ticker }, query: { limit: LARGEST_PAGE } }),
    getFinancials(ticker, "annual"),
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
          reports={new Set(filings.map(({ accession_no }) => accession_no))}
        />
        <p className="mt-3 flex gap-4 text-sm">
          <TextLink href={`/companies/${ticker}/financials`}>All metrics and quarters</TextLink>
          <TextLink href={`/compare?tickers=${ticker}`}>Compare with others</TextLink>
        </p>
      </section>
      <section aria-labelledby="filings">
        <h2 id="filings" className="mb-3 text-lg font-semibold">
          Annual and quarterly reports
        </h2>
        <FilingsTable filings={filings} />
      </section>
    </>
  );
}
