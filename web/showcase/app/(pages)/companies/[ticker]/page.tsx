import type { Metadata } from "next";

import { CompanyDetails, CompanyHeader, CompanyOpening } from "@/components/company-header";
import { NewestReports } from "@/components/company-reports";
import { Stale } from "@/components/company-table";
import { KeyFinancials } from "@/components/key-financials";
import { Page } from "@/components/page";
import { MoreLink } from "@/components/text-link";
import { getCompanies } from "@/lib/api/server";
import { plainText, yearSentence } from "@/lib/company";
import { companyName, nameAndTicker } from "@/lib/company-names";
import { sectorPage } from "@/lib/search";

import { ReportMistake } from "../../../../components/report-mistake";
import { dataOf, financialsPath, sectionHref, staleSince, tabsOf } from "../../../../lib/demo";
import { described } from "../../../../lib/site";

type Props = { params: Promise<{ ticker: string }> };

export const dynamicParams = false;

export async function generateStaticParams() {
  return (await getCompanies()).map(({ ticker }) => ({ ticker }));
}

export async function generateMetadata({ params }: Props): Promise<Metadata> {
  const { ticker } = await params;
  const { company, annual } = await dataOf(ticker);
  const name = companyName(ticker, company.name);
  return described({
    path: `/companies/${ticker}`,
    title: `${nameAndTicker(ticker, company.name)} revenue and financials, with SEC sources`,
    description: plainText(yearSentence(name, annual)) ?? `The figures of ${name}, each with its SEC filing.`,
    image: { path: `/share/${ticker}.jpg`, alt: `The newest yearly revenue of ${name}` },
  });
}

export default async function CompanyPage({ params }: Props) {
  const { ticker } = await params;
  const [{ company, annual, quarterly, reports }, tabs, stale] = await Promise.all([
    dataOf(ticker),
    tabsOf(ticker, "overview"),
    staleSince(ticker),
  ]);
  const here = reports.map(({ accession_no }) => accession_no);
  const more = (period: "annual" | "quarterly") => (
    <MoreLink href={financialsPath(ticker, period)}>All 18 metrics</MoreLink>
  );
  return (
    <Page>
      <CompanyHeader company={company} tabs={tabs} note={stale && <Stale since={stale} />} sectorHref={company.sector ? sectorPage(company.sector) : undefined} />
      <CompanyOpening
        company={company}
        annual={annual}
        quarterly={quarterly}
        reports={new Set(here)}
        reported={reports[0]?.period_of_report}
      />
      <KeyFinancials
        annual={annual}
        quarterly={quarterly}
        reports={here}
        more={{ annual: more("annual"), quarterly: more("quarterly") }}
      />
      <div className="mt-10 space-y-4">
        <NewestReports reports={reports} hrefOf={sectionHref} />
        <CompanyDetails company={company} metrics={annual} />
      </div>
      <ReportMistake path={`/companies/${ticker}`} company={companyName(ticker, company.name)} />
    </Page>
  );
}
