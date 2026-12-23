import { connection } from "next/server";

import { CompanySearch } from "@/components/company-search";
import { FilingsTable } from "@/components/filings-table";
import { ALONE, TextLink } from "@/components/text-link";
import { apiGet, getCompanies } from "@/lib/api/server";
import { formatDate } from "@/lib/format";
import { cn } from "@/lib/utils";

const LATEST_FILINGS = 20;

export default async function CompaniesPage() {
  // Render on request: an image build has no API to ask. The fetches themselves are still cached.
  await connection();
  const [companies, { filings }] = await Promise.all([
    getCompanies(),
    apiGet("/v1/filings", { query: { limit: LATEST_FILINGS } }),
  ]);
  const newest = filings[0]?.filing_date;
  return (
    <div className="grid grid-cols-1 gap-x-12 gap-y-14 lg:grid-cols-[minmax(0,1fr)_20rem]">
      <section aria-labelledby="companies">
        <CompanySearch companies={companies}>
          <h1 id="companies" className="text-title font-semibold">
            Companies
          </h1>
          <p className="mt-2 text-ink-2">
            {companies.length} US companies, every number linked to its filing.
            {newest && ` The newest filing is from ${formatDate(newest)}.`}
          </p>
        </CompanySearch>
      </section>
      <section aria-labelledby="latest-filings">
        <div className="mb-3 flex items-baseline justify-between gap-4 lg:mt-2">
          <h2 id="latest-filings" className="text-heading font-semibold">
            Latest filings
          </h2>
          <TextLink href="/filings" className={cn("text-sm", ALONE)}>
            All filings
          </TextLink>
        </div>
        <FilingsTable filings={filings} narrow />
      </section>
    </div>
  );
}
