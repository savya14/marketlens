import { apiGet, getCompanies } from "@/lib/api/server";
import { serif } from "@/lib/fonts/serif";
import { cn } from "@/lib/utils";

import { Evidence } from "../components/evidence";
import { FourResults } from "../components/four-results";
import { FullApp } from "../components/full-app";
import { Hero } from "../components/hero";
import { Inside } from "../components/inside";
import { NotYet } from "../components/not-yet";
import { Pipeline } from "../components/pipeline";
import { ScrollFollower } from "../components/scroll-follower";
import { Sentences } from "../components/sentences";
import { ShowcaseHeader } from "../components/showcase-header";
import { TwoWays } from "../components/two-ways";
import { Wrong } from "../components/wrong";
import { allReports, installCommand, setting } from "../lib/demo";
import { entries } from "../lib/explorer";
import { phasesOf } from "../lib/pipeline";
import { examplesOf, story } from "../lib/story";

/** One job for each part: what it is, the thing itself, why to trust it, where not to, and how to get it. */
export default async function StartPage() {
  const [companies, told, all, { newest_filing }] = await Promise.all([
    getCompanies(),
    story(),
    allReports(),
    apiGet("/v1/status", {}),
  ]);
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
        <Sentences />
        <FourResults companies={companies} company={told.company} section={told.excerpt?.href} />
        <Evidence
          example={told.revenue}
          newest={newest_filing}
          refreshed={process.env.SHOWCASE_REFRESHED}
        />
        <Wrong />
        <Inside story={told} reports={reports} />
        <Pipeline phases={phases} />
        <FullApp />
        <NotYet />
        <TwoWays story={told} reports={reports} />
        <ScrollFollower />
      </main>
    </>
  );
}
