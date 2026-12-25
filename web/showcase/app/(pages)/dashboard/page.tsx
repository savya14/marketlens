import type { Metadata } from "next";

import { CompanyBrowser } from "@/components/company-browser";
import { ComparisonView } from "@/components/comparison-view";
import { Day } from "@/components/day";
import { LIST_ID } from "@/components/nav-links";
import { Page } from "@/components/page";
import { PageHead } from "@/components/page-head";
import { Panel, PanelHead } from "@/components/ui/panel";
import { getCompanies } from "@/lib/api/server";
import { KEY_METRICS } from "@/lib/company";

import { Overview } from "../../../components/overview";
import { RowsFiles } from "../../../components/rows-files";
import { allReports, countValues, notRefreshed, rowsOf } from "../../../lib/demo";
import { comparedAtFirst, comparisonLinks } from "../../../lib/comparison";
import { reportPath } from "../../../lib/report";
import { described, FILES } from "../../../lib/site";

export async function generateMetadata(): Promise<Metadata> {
  const { length } = await getCompanies();
  return described({
    path: "/dashboard",
    title: "Dashboard",
    description: `${length} US companies side by side: revenue, income, cash flow and balance sheet, every number with its SEC filing.`,
  });
}

/** All companies on one page: what there is at a glance, a comparison, and the table. */
export default async function DashboardPage() {
  const [companies, rows, reports, values, first] = await Promise.all([
    getCompanies(),
    rowsOf(KEY_METRICS),
    allReports(),
    countValues(),
    comparedAtFirst(KEY_METRICS),
  ]);
  const here = reports.map(({ accession_no }) => accession_no);
  const newest = [...reports].sort((a, b) => b.filing_date.localeCompare(a.filing_date));
  const late = notRefreshed().length;
  const refreshed = process.env.SHOWCASE_REFRESHED;
  return (
    <Page>
      <PageHead title="Dashboard" actions={<RowsFiles rows={rows} metrics={KEY_METRICS} report={reportPath()} />}>
        {companies.length} US companies, every number with its filing.
        {refreshed && (
          <>
            {" "}
            Checked with the SEC on <Day>{refreshed}</Day>.
          </>
        )}
        {late > 0 && ` ${late} ${late === 1 ? "company was" : "companies were"} not refreshed today.`}
      </PageHead>
      <div className="space-y-6">
        <Overview rows={rows} filings={newest} values={values} />
        <ComparisonView
          companies={companies.map(({ ticker, name, sector }) => ({ ticker, name, sector }))}
          start={first.start}
          inPage={first.figures}
          metrics={comparisonLinks(KEY_METRICS)}
          files={FILES}
          address="query"
          page="/compare"
          reports={here}
        />
        <Panel id={LIST_ID} aria-label="Companies" className="scroll-mt-(--below-bar) overflow-clip">
          <PanelHead title="Companies" count={companies.length}>
            <span className="text-caption text-ink-2">Newest fiscal year, in billions of dollars</span>
          </PanelHead>
          <CompanyBrowser rows={rows} metrics={KEY_METRICS} list="/dashboard" reports={here} />
        </Panel>
      </div>
    </Page>
  );
}
