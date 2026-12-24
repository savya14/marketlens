import type { Metadata } from "next";
import { connection } from "next/server";

import { ComparisonView } from "@/components/comparison-view";
import { Page } from "@/components/page";
import { PageHead } from "@/components/page-head";
import { TextLink } from "@/components/text-link";
import { getCompanies } from "@/lib/api/server";
import { KEY_METRICS } from "@/lib/company";
import { DEFAULT_METRIC, MAX_COMPARED } from "@/lib/compare";

export const metadata: Metadata = { title: "Compare companies" };

export default async function ComparePage() {
  await connection();
  const companies = await getCompanies();
  return (
    <Page>
      <PageHead title="Compare companies">
        One metric of up to {MAX_COMPARED} companies over the years. Every value links to its filing.
      </PageHead>
      <div className="noscript:hidden">
        <ComparisonView
          companies={companies.map(({ ticker, name, sector }) => ({ ticker, name, sector }))}
          start={{ tickers: [], metric: DEFAULT_METRIC, period: "annual" }}
          inPage={{}}
          metrics={KEY_METRICS.map((metric) => ({
            metric,
            href: metric === DEFAULT_METRIC ? "/compare" : `/compare?metric=${metric}`,
          }))}
          whole
          address="query"
        />
      </div>
      <noscript>
        <p className="max-w-text text-lead text-ink-2">
          A comparison is made in your browser, with JavaScript, which is switched off here. The figures
          of each company can be read without it: <TextLink href="/">see all companies</TextLink>.
        </p>
      </noscript>
    </Page>
  );
}
