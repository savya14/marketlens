import { connection } from "next/server";

import { CompanySearch } from "@/components/company-search";
import { FilingsTable } from "@/components/filings-table";
import { apiGet, getCompanies } from "@/lib/api/server";

const LATEST_FILINGS = 20;

export default async function LandingPage() {
  // Render on request: an image build has no API to ask. The fetches themselves are still cached.
  await connection();
  const [companies, { filings }] = await Promise.all([
    getCompanies(),
    apiGet("/v1/filings", { query: { limit: LATEST_FILINGS } }),
  ]);
  return (
    <>
      <h1 className="text-2xl font-semibold">SEC filings and financials, with their sources</h1>
      <p className="mt-2 mb-8 max-w-2xl text-muted-foreground">
        The annual and quarterly reports of {companies.length} US companies: the numbers from their
        XBRL data, each linked to the filing it came from, and the text of their main sections.
      </p>
      <section aria-labelledby="companies" className="mb-12">
        <h2 id="companies" className="mb-3 text-lg font-semibold">
          Companies
        </h2>
        <CompanySearch companies={companies} />
      </section>
      <section aria-labelledby="latest-filings">
        <h2 id="latest-filings" className="mb-3 text-lg font-semibold">
          Latest filings
        </h2>
        <FilingsTable filings={filings} withCompany />
      </section>
    </>
  );
}
