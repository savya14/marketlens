import type { Metadata } from "next";

import { ComparisonView } from "@/components/comparison-view";
import { Page } from "@/components/page";
import { PageHead } from "@/components/page-head";
import { getCompanies } from "@/lib/api/server";
import { KEY_METRICS } from "@/lib/company";
import { companyName } from "@/lib/company-names";
import { DEFAULT_METRIC, MAX_COMPARED } from "@/lib/compare";
import { shortLabel } from "@/lib/metrics";

import { allReports } from "../../../../lib/demo";
import { comparedAtFirst, comparisonLinks } from "../../../../lib/comparison";
import { described, FILES } from "../../../../lib/site";

type Props = { params: Promise<{ metric?: string[] }> };

export const dynamicParams = false;

export function generateStaticParams() {
  return KEY_METRICS.map((metric) => ({ metric: metric === DEFAULT_METRIC ? [] : [metric] }));
}

export async function generateMetadata({ params }: Props): Promise<Metadata> {
  const metric = (await params).metric?.[0] ?? DEFAULT_METRIC;
  const { start } = await comparedAtFirst(KEY_METRICS);
  const names = start.tickers.map((ticker) => companyName(ticker));
  return described({
    path: metric === DEFAULT_METRIC ? "/compare" : `/compare/${metric}`,
    title: `Compare companies: ${shortLabel(metric).toLowerCase()}`,
    description: `${shortLabel(metric)} of ${names.join(", ")}, or of the companies you choose, each value with its SEC filing.`,
  });
}

export default async function ComparePage({ params }: Props) {
  const metric = (await params).metric?.[0] ?? DEFAULT_METRIC;
  const [companies, { start, figures }, reports] = await Promise.all([
    getCompanies(),
    comparedAtFirst(KEY_METRICS),
    allReports(),
  ]);
  return (
    <Page>
      <PageHead title="Compare companies">
        One metric of up to {MAX_COMPARED} companies over the years. Every value links to its filing.
      </PageHead>
      <ComparisonView
        companies={companies.map(({ ticker, name, sector }) => ({ ticker, name, sector }))}
        start={{ ...start, metric }}
        inPage={figures}
        metrics={comparisonLinks(KEY_METRICS)}
        files={FILES}
        whole
        address="path"
        reports={reports.map(({ accession_no }) => accession_no)}
      />
    </Page>
  );
}
