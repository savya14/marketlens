import type { Metadata } from "next";

import { CompanyBrowser } from "@/components/company-browser";
import { Page } from "@/components/page";
import { PageHead } from "@/components/page-head";
import { Panel } from "@/components/ui/panel";
import { getCompanies } from "@/lib/api/server";
import { inSectors } from "@/lib/search";

import { allReports, rowsOf } from "../../../lib/demo";
import { described } from "../../../lib/site";

/** Never "the 50 largest": they were chosen by sector, as config/universe.yaml explains. */
async function sentence(): Promise<string> {
  const companies = await getCompanies();
  const sectors = inSectors(companies).filter(({ sector }) => sector !== null).length;
  return `${companies.length} large US companies from the S&P 500, chosen across ${sectors === 11 ? "all 11" : sectors} sectors. More will follow.`;
}

export async function generateMetadata(): Promise<Metadata> {
  return described({
    path: "/companies",
    title: "Companies",
    description: await sentence(),
  });
}

export default async function CompaniesPage() {
  const [rows, reports] = await Promise.all([rowsOf(["revenue"]), allReports()]);
  return (
    <Page>
      <PageHead title="Companies">{await sentence()}</PageHead>
      <Panel aria-label="Companies" className="overflow-clip pt-3">
        <CompanyBrowser
          rows={rows}
          list="/companies"
          sectorPages
          reports={reports.map(({ accession_no }) => accession_no)}
        />
      </Panel>
    </Page>
  );
}
