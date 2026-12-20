import type { Metadata } from "next";
import { connection } from "next/server";

import { FilingsTable } from "@/components/filings-table";
import { FinancialsTable } from "@/components/financials-table";
import { TextLink } from "@/components/text-link";
import { apiGet, getFinancials, knownTicker, LARGEST_PAGE, orNotFound } from "@/lib/api/server";
import { formatMonthDay } from "@/lib/format";

/** The metrics that every company has (docs/STATUS.md, coverage per metric). */
const KEY_METRICS = [
  "revenue",
  "net_income",
  "operating_cash_flow",
  "total_assets",
  "shareholders_equity",
  "cash",
];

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
  const facts: [string, string | null][] = [
    ["Sector", company.sector],
    ["SEC industry", company.industry && `${company.industry} (SIC ${company.sic ?? "—"})`],
    ["Exchange", company.exchange],
    ["Fiscal year end", company.fiscal_year_end && formatMonthDay(company.fiscal_year_end)],
  ];
  return (
    <>
      <h1 className="text-2xl font-semibold">
        {company.name ?? ticker}{" "}
        <span className="font-normal text-muted-foreground">{ticker}</span>
      </h1>
      <dl className="mt-4 mb-10 grid gap-x-8 gap-y-3 text-sm sm:grid-cols-2">
        {facts.map(([name, fact]) => (
          <div key={name}>
            <dt className="text-muted-foreground">{name}</dt>
            <dd>{fact ?? "—"}</dd>
          </div>
        ))}
      </dl>
      <section aria-labelledby="key-financials" className="mb-12">
        <h2 id="key-financials" className="mb-3 text-lg font-semibold">
          Key financials
        </h2>
        <FinancialsTable
          metrics={financials.metrics.filter(({ metric }) => KEY_METRICS.includes(metric))}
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
