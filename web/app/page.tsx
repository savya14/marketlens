import { connection } from "next/server";

import { CompanyTable } from "@/components/company-table";
import { apiGet } from "@/lib/api/client";

/** The API's largest page; the universe has 50 companies. */
const ALL_COMPANIES = 200;

export default async function CompaniesPage() {
  // Render on request: an image build has no API to ask. The fetch itself is still cached.
  await connection();
  const { companies } = await apiGet("/v1/companies", { limit: ALL_COMPANIES });
  return (
    <main className="mx-auto max-w-4xl px-4 py-10">
      <h1 className="text-2xl font-semibold">MarketLens</h1>
      <p className="mt-2 mb-8 text-muted-foreground">
        SEC filings and financials of {companies.length} US companies. Research only, not investment
        advice.
      </p>
      <CompanyTable companies={companies} />
    </main>
  );
}
