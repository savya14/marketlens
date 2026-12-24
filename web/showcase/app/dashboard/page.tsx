import type { Metadata } from "next";

import { CompanyBrowser } from "@/components/company-browser";
import { ComparisonView } from "@/components/comparison-view";
import { Day } from "@/components/day";
import { FourFigures } from "@/components/four-figures";
import { LatestFilings } from "@/components/latest-filings";
import { Mistakes } from "@/components/mistakes";
import { LIST_ID } from "@/components/nav-links";
import { Page } from "@/components/page";
import { PageHead } from "@/components/page-head";
import { MoreLink, SecLink } from "@/components/text-link";
import { Panel, PanelHead } from "@/components/ui/panel";
import { apiGet, getCompanies } from "@/lib/api/server";
import { KEY_METRICS } from "@/lib/company";
import { formatCount, formatDate } from "@/lib/format";
import { ALL_GAPS } from "@/lib/gaps";

import { allReports, countValues, notRefreshed, rowsOf } from "../../lib/demo";
import { comparedAtFirst, comparisonLinks } from "../../lib/comparison";
import { TOTALS } from "../../lib/measured";
import { described, FILES } from "../../lib/site";

const SHOWN_REPORTS = 10;

export async function generateMetadata(): Promise<Metadata> {
  const { length } = await getCompanies();
  return described({
    path: "/dashboard",
    title: "Dashboard",
    description: `${length} US companies side by side: revenue, income, cash flow and balance sheet, every number with its SEC filing.`,
  });
}

/** All companies on one page: how much there is, a comparison, the table, what is new and what is wrong. */
export default async function DashboardPage() {
  const [companies, rows, reports, values, { newest_filing }, first] = await Promise.all([
    getCompanies(),
    rowsOf(KEY_METRICS),
    allReports(),
    countValues(),
    apiGet("/v1/status", {}),
    comparedAtFirst(KEY_METRICS),
  ]);
  const here = reports.map(({ accession_no }) => accession_no);
  const newest = [...reports].sort((a, b) => b.filing_date.localeCompare(a.filing_date));
  const late = notRefreshed().length;
  const refreshed = process.env.SHOWCASE_REFRESHED;
  return (
    <Page>
      <PageHead title="Dashboard">
        {companies.length} US companies, every number with its filing.
        {newest_filing && (
          <>
            {" "}
            Reports up to <Day>{newest_filing}</Day>
            {refreshed && (
              <>
                , last checked with the SEC on <Day>{refreshed}</Day>
              </>
            )}
            .
          </>
        )}
        {late > 0 && ` ${late} ${late === 1 ? "company was" : "companies were"} not refreshed today.`}
      </PageHead>
      <div className="space-y-4">
        <FourFigures
          figures={[
            { name: "Companies", value: String(companies.length), note: "from the S&P 500, in every sector" },
            {
              name: "Reports",
              value: formatCount(reports.length),
              note: `the newest of each; ${formatCount(TOTALS.reports)} in the full app`,
            },
            {
              name: "Figures",
              value: formatCount(values),
              note: `five years, eight quarters; ${formatCount(TOTALS.values)} in the full app`,
            },
            {
              name: "Newest filing",
              value: newest_filing ? formatDate(newest_filing) : "—",
              note: "the day it was filed with the SEC",
            },
          ]}
        />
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
        <div className="grid grid-cols-1 items-start gap-4 @4xl/main:grid-cols-2">
          <Panel aria-labelledby="latest-filings" className="overflow-clip">
            <PanelHead id="latest-filings" title="Newest reports">
              <MoreLink href="/companies">All companies</MoreLink>
            </PanelHead>
            <LatestFilings filings={newest.slice(0, SHOWN_REPORTS)} />
          </Panel>
          <Mistakes>
            <SecLink href={ALL_GAPS} className="text-sm">
              The full list
            </SecLink>
          </Mistakes>
        </div>
      </div>
    </Page>
  );
}
