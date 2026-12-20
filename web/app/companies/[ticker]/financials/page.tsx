import type { Metadata } from "next";
import { connection } from "next/server";

import { FinancialsTable } from "@/components/financials-table";
import { TextLink } from "@/components/text-link";
import { getFinancials, knownTicker, type Period, YEARS } from "@/lib/api/server";

type Props = {
  params: Promise<{ ticker: string }>;
  searchParams: Promise<{ period?: string | string[] }>;
};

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
  const period: Period = (await searchParams).period === "quarterly" ? "quarterly" : "annual";
  const financials = await getFinancials(ticker, period);
  const page = `/companies/${ticker}/financials`;
  return (
    <>
      <p className="text-sm">
        <TextLink href={`/companies/${ticker}`}>{financials.name ?? ticker}</TextLink>
      </p>
      <h1 className="mt-1 text-2xl font-semibold">Financials</h1>
      <nav aria-label="Period" className="mt-4 mb-6 flex gap-4 text-sm">
        {(Object.keys(VIEWS) as Period[]).map((view) =>
          view === period ? (
            <span key={view} aria-current="page" className="font-semibold">
              {VIEWS[view]}
            </span>
          ) : (
            <TextLink key={view} href={view === "annual" ? page : `${page}?period=${view}`}>
              {VIEWS[view]}
            </TextLink>
          ),
        )}
      </nav>
      <FinancialsTable metrics={financials.metrics} />
    </>
  );
}
