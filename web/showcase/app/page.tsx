import { getCompanies } from "@/lib/api/server";
import { serif } from "@/lib/fonts/serif";
import { cn } from "@/lib/utils";

import { FullApp } from "../components/full-app";
import { Gaps } from "../components/gaps";
import { Hero } from "../components/hero";
import { Journey } from "../components/journey";
import { Measured } from "../components/measured";
import { NotYet } from "../components/not-yet";
import { ProductWindow } from "../components/product-window";
import { ReadAndCompare } from "../components/read-and-compare";
import { ShowcaseHeader } from "../components/showcase-header";
import { allReports } from "../lib/demo";
import { story } from "../lib/story";

/** One job for each part: what it is, the thing itself, why to trust it, where not to, and how to get it. */
export default async function StartPage() {
  const [companies, told, all] = await Promise.all([getCompanies(), story(), allReports()]);
  const reports = new Set(all.map(({ accession_no }) => accession_no));
  return (
    <>
      <ShowcaseHeader onFilm />
      <main id="content" tabIndex={-1} className={cn(serif.variable, "flex-1 outline-none")}>
        <div className="isolate">
          <Hero companies={companies} story={told} />
          <ProductWindow story={told} reports={reports} />
        </div>
        <Journey story={told} reports={reports} />
        <Measured />
        <Gaps />
        <ReadAndCompare story={told} reports={reports} />
        <FullApp />
        <NotYet />
      </main>
    </>
  );
}
