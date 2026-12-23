import { connection } from "next/server";

import { CompanySearch } from "@/components/company-search";
import { LatestFilings } from "@/components/latest-filings";
import { PageHead } from "@/components/page-head";
import { MoreLink } from "@/components/text-link";
import { Panel, PanelHead } from "@/components/ui/panel";
import { apiGet, getCompanies, getRevenues } from "@/lib/api/server";
import { formatDate } from "@/lib/format";
import { askedSector } from "@/lib/search";

const LATEST_FILINGS = 20;

type Props = { searchParams: Promise<{ sector?: string | string[] }> };

export default async function CompaniesPage({ searchParams }: Props) {
  // Render on request: an image build has no API to ask. The fetches themselves are still cached.
  await connection();
  const [companies, revenues, { filings }] = await Promise.all([
    getCompanies(),
    getRevenues(),
    apiGet("/v1/filings", { query: { limit: LATEST_FILINGS } }),
  ]);
  const sector = askedSector(companies, (await searchParams).sector);
  const newest = filings[0]?.filing_date;
  return (
    <>
      <PageHead id="companies" title="Companies">
        {companies.length} US companies, every number linked to its filing.
        {newest && ` The newest filing is from ${formatDate(newest)}.`}
      </PageHead>
      <div className="grid grid-cols-1 items-start gap-6 @4xl/main:grid-cols-[minmax(0,1fr)_20rem]">
        <Panel aria-labelledby="companies" className="overflow-clip">
          <CompanySearch
            key={sector} // another sector begins with an empty field
            companies={companies.filter((company) => sector === undefined || company.sector === sector)}
            sector={sector}
            revenues={revenues}
            reports={new Set(filings.map(({ accession_no }) => accession_no))}
          />
        </Panel>
        <Panel aria-labelledby="latest-filings" className="overflow-clip">
          <PanelHead id="latest-filings" title="Latest filings">
            <MoreLink href="/filings">View all</MoreLink>
          </PanelHead>
          <LatestFilings filings={filings} />
        </Panel>
      </div>
    </>
  );
}
