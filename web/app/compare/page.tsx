import type { Metadata } from "next";
import { connection } from "next/server";

import { ComparisonView } from "@/components/comparison-view";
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
      <h1 className="text-2xl font-semibold">Compare companies</h1>
      <p className="mt-2 mb-6 text-muted-foreground">
        One metric, up to five companies. Fiscal years end on different days, so each value shows
        when its period ended.
      </p>
      <ComparisonView
        companies={companies.map(({ ticker, name }) => ({ ticker, name }))}
        metrics={metrics.map(({ metric, label }) => ({ metric, label }))}
        years={YEARS}
      />
    </>
  );
}
