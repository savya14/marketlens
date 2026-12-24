import type { Metadata } from "next";

import { Page } from "@/components/page";
import { getCompanies } from "@/lib/api/server";
import { serif } from "@/lib/fonts/serif";
import { cn } from "@/lib/utils";

import { CompareThem } from "../components/compare-them";
import { FourResults } from "../components/four-results";
import { FullApp } from "../components/full-app";
import { Hero } from "../components/hero";
import { Inside } from "../components/inside";
import { NotYet } from "../components/not-yet";
import { Pipeline } from "../components/pipeline";
import { ScrollFollower } from "../components/scroll-follower";
import { Sentences } from "../components/sentences";
import { Wrong } from "../components/wrong";
import { allReports, rowsOf } from "../lib/demo";
import { entryOf } from "../lib/entry";
import { fileOf } from "../lib/explorer";
import { phasesOf } from "../lib/pipeline";
import { described } from "../lib/site";
import { examplesOf, story } from "../lib/story";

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

/** One job for each part: what it is, the thing itself, how it is made, where it is wrong, and how to get it. */
export default async function StartPage() {
  const [all, told, reports, rows] = await Promise.all([
    getCompanies(),
    story(),
    allReports(),
    rowsOf(["revenue", "net_income", "cash"]),
  ]);
  const companies = all.map(({ ticker, name, sector }) => ({ ticker, name, sector }));
  const here = reports.map(({ accession_no }) => accession_no);
  const phases = phasesOf(await examplesOf(told), told.annual);
  return (
    <Page as="main" id="content" tabIndex={-1} className={cn(serif.variable, "@container flex-1 outline-none")}>
      <Hero companies={companies} first={entryOf(await fileOf(told.company.ticker))} />
      <Sentences />
      <FourResults companies={companies} company={told.company} section={told.excerpt?.href} />
      <CompareThem companies={companies} rows={rows} reports={here} />
      <Inside story={told} reports={new Set(here)} />
      <Pipeline phases={phases} />
      <Wrong />
      <NotYet />
      <FullApp />
      <ScrollFollower />
    </Page>
  );
}
