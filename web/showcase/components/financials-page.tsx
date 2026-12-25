import type { Metadata } from "next";

import { CompanyHeader } from "@/components/company-header";
import { Stale } from "@/components/company-table";
import { FinancialsView } from "@/components/financials-view";
import { Page } from "@/components/page";
import { getElsewhere } from "@/lib/api/server";
import { companyName, nameAndTicker } from "@/lib/company-names";
import { sectorPage } from "@/lib/search";

import { dataOf, financialsPath, staleSince, tabsOf } from "../lib/demo";
import { described } from "../lib/site";
import { ReportMistake } from "./report-mistake";

type Period = "annual" | "quarterly";

/** All metrics of a company, by year at /financials and by quarter below it. */
export async function FinancialsPage({ ticker, period }: { ticker: string; period: Period }) {
  const [data, elsewhere, tabs, stale] = await Promise.all([
    dataOf(ticker),
    getElsewhere(ticker, period),
    tabsOf(ticker, "financials"),
    staleSince(ticker),
  ]);
  return (
    <Page>
      <CompanyHeader company={data.company} tabs={tabs} note={stale && <Stale since={stale} />} sectorHref={data.company.sector ? sectorPage(data.company.sector) : undefined} />
      <FinancialsView
        ticker={ticker}
        period={period}
        metrics={data[period]}
        elsewhere={elsewhere}
        reports={data.reports.map(({ accession_no }) => accession_no)}
        links={{
          annual: financialsPath(ticker, "annual"),
          quarterly: financialsPath(ticker, "quarterly"),
        }}
      />
      <ReportMistake
        path={financialsPath(ticker, period)}
        company={companyName(ticker, data.company.name)}
      />
    </Page>
  );
}

export async function describeFinancials(ticker: string, period: Period): Promise<Metadata> {
  const { company } = await dataOf(ticker);
  const name = companyName(ticker, company.name);
  const by = period === "annual" ? "year" : "quarter";
  return described({
    path: financialsPath(ticker, period),
    title: `${nameAndTicker(ticker, company.name)} financials by ${by}`,
    description: `Revenue, income, cash flow, balance sheet and per-share figures of ${name} by fiscal ${by}, each with the SEC filing it came from.`,
    image: { path: `/share/${ticker}.jpg`, alt: `The newest yearly revenue of ${name}` },
  });
}
