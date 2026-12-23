import type { Metadata } from "next";
import { connection } from "next/server";

import { ComparisonView } from "@/components/comparison-view";
import { TextLink } from "@/components/text-link";
import { getCompanies, getFinancials, YEARS } from "@/lib/api/server";

export const metadata: Metadata = { title: "Compare companies" };

export default async function ComparePage() {
  await connection();
  const companies = await getCompanies();
  // The API names its metrics with every company's financials; any company gives the whole list.
  const any = companies[0];
  const metrics = any ? (await getFinancials(any.ticker, "annual")).metrics : [];
  return (
    <>
      <h1 className="mb-6 text-title font-semibold">Compare companies</h1>
      <div className="noscript:hidden">
        <ComparisonView
          companies={companies.map(({ ticker, name, sector }) => ({ ticker, name, sector }))}
          metrics={metrics.map(({ metric, label }) => ({ metric, label }))}
          years={YEARS}
        />
      </div>
      <noscript>
        <p className="max-w-text text-lead text-ink-2">
          A comparison is made in your browser, with JavaScript, which is switched off here. The figures
          of each company can be read without it: <TextLink href="/">see all companies</TextLink>.
        </p>
      </noscript>
    </>
  );
}
