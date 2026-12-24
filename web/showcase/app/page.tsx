import type { Metadata } from "next";

import { Page } from "@/components/page";
import { apiGet, getCompanies } from "@/lib/api/server";

import { FourResults } from "../components/four-results";
import { FullApp } from "../components/full-app";
import { Hero } from "../components/hero";
import { Inside } from "../components/inside";
import { Pipeline } from "../components/pipeline";
import { Proof } from "../components/evidence";
import { Refused } from "../components/refused";
import { ScrollFollower } from "../components/scroll-follower";
import { Sentences } from "../components/sentences";
import { ShowcaseFooter } from "../components/showcase-footer";
import { ShowcaseHeader } from "../components/showcase-header";
import { allReports, dataLine } from "../lib/demo";
import { entryOf } from "../lib/entry";
import { fileOf } from "../lib/explorer";
import { phasesOf } from "../lib/pipeline";
import { described } from "../lib/site";
import { examplesOf, inWords, story } from "../lib/story";

export async function generateMetadata(): Promise<Metadata> {
  const { length } = await getCompanies();
  return {
    ...described({
      path: "/",
      title: "MarketLens: see the filing behind every number",
      description: `Revenue, income, cash flow and reports of ${length} large US companies, each number with the SEC filing it came from. Free and open source.`,
    }),
    title: { absolute: "MarketLens: see the filing behind every number" },
  };
}

/** One job for each part: what it is, how well it works, one filing, how it is made, what the checks stop, and how to get it. */
export default async function StartPage() {
  const [all, told, reports, { newest_filing }] = await Promise.all([
    getCompanies(),
    story(),
    allReports(),
    apiGet("/v1/status", {}),
  ]);
  const companies = all.map(({ ticker, name, sector }) => ({ ticker, name, sector }));
  const here = reports.map(({ accession_no }) => accession_no);
  const phases = phasesOf(await examplesOf(told), told.annual);
  return (
    <Page className="flex-1">
      <ShowcaseHeader />
      <main id="content" tabIndex={-1} className="@container outline-none">
      <Hero companies={companies} first={entryOf(await fileOf(told.company.ticker))} />
      <Sentences />
      <FourResults companies={companies} company={told.company} section={told.excerpt?.href} />
      <Proof example={inWords(told)} />
      <Inside story={told} reports={new Set(here)} />
      <Pipeline phases={phases} />
      <Refused />
      <FullApp />
      <ScrollFollower />
      </main>
      <ShowcaseFooter data={dataLine(newest_filing, process.env.SHOWCASE_REFRESHED)} />
    </Page>
  );
}
