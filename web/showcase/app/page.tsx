import { getCompanies } from "@/lib/api/server";
import { serif } from "@/lib/fonts/serif";
import { cn } from "@/lib/utils";

import { FullApp } from "../components/full-app";
import { Gaps } from "../components/gaps";
import { Hero } from "../components/hero";
import { Measured } from "../components/measured";
import { NotYet } from "../components/not-yet";
import { Pipeline } from "../components/pipeline";
import { ReadAndCompare } from "../components/read-and-compare";
import { ScrollFollower } from "../components/scroll-follower";
import { ShowcaseHeader } from "../components/showcase-header";
import { allReports, installCommand, setting } from "../lib/demo";
import { entries } from "../lib/explorer";
import { phasesOf } from "../lib/pipeline";
import { examplesOf, story } from "../lib/story";

/** One job for each part: what it is, the thing itself, why to trust it, where not to, and how to get it. */
export default async function StartPage() {
  const [companies, told, all] = await Promise.all([getCompanies(), story(), allReports()]);
  const reports = new Set(all.map(({ accession_no }) => accession_no));
  const phases = phasesOf(await examplesOf(told), told.annual);
  return (
    <>
      <ShowcaseHeader onFilm />
      <main id="content" tabIndex={-1} className={cn(serif.variable, "@container flex-1 outline-none")}>
        <Hero
          companies={companies}
          entries={await entries(told.company.ticker)}
          command={installCommand(setting("SHOWCASE_RELEASE"))}
        />
        <Measured />
        <Gaps />
        <Pipeline phases={phases} />
        <ReadAndCompare story={told} reports={reports} />
        <FullApp />
        <NotYet />
        <ScrollFollower />
      </main>
    </>
  );
}
