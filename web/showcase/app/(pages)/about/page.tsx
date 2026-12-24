import type { Metadata } from "next";
import type { ReactNode } from "react";

import { Day } from "@/components/day";
import { Page } from "@/components/page";
import { PageHead } from "@/components/page-head";
import { SecLink, TextLink } from "@/components/text-link";
import { apiGet, getCompanies } from "@/lib/api/server";
import { ALL_METRICS } from "@/lib/metrics";

import { described, reportUrl } from "../../../lib/site";

export const metadata: Metadata = described({
  path: "/about",
  title: "About",
  description:
    "What MarketLens is, what it covers, how fresh it is, what it is not, who made it, and what it stores in your browser.",
});

function Part({ id, title, children }: { id: string; title: string; children: ReactNode }) {
  return (
    <section aria-labelledby={id} className="grid gap-x-10 gap-y-1.5 border-t border-line py-6 @3xl/main:grid-cols-[14rem_minmax(0,1fr)]">
      <h2 id={id} className="font-display text-heading">
        {title}
      </h2>
      <div className="max-w-text space-y-3 text-ink-2">{children}</div>
    </section>
  );
}

export default async function AboutPage() {
  const [companies, { newest_filing }] = await Promise.all([getCompanies(), apiGet("/v1/status", {})]);
  return (
    <Page>
      <PageHead title="MarketLens shows where every number comes from." className="mb-3" />
      <p className="mb-9 max-w-text text-lead text-ink-2">
        Companies listed in the US report their figures to the SEC. MarketLens collects these reports, takes the
        figures from them, and links each one to the filing it came from, so that you can check it yourself.
      </p>
      <Part id="covers" title="What it covers">
        <p>
          {companies.length} large US companies, {ALL_METRICS.length} figures for each, and the text of their newest
          reports. <TextLink href="/companies">See the companies</TextLink>
        </p>
      </Part>
      <Part id="fresh" title="How fresh it is">
        <p>
          The site asks the SEC for new reports once a day.
          {newest_filing && (
            <>
              {" "}
              The newest report here is from <Day>{newest_filing}</Day>.
            </>
          )}
        </p>
      </Part>
      <Part id="not" title="What it is not">
        <p>
          It gives no advice and no share prices, and it can be wrong. The mistakes we know are{" "}
          <TextLink href="/#gaps">listed openly</TextLink>.
        </p>
        <p>
          <SecLink href={reportUrl("/about")}>Report a mistake</SecLink> on GitHub. You need a GitHub account for it.
        </p>
      </Part>
      <Part id="who" title="Who made it">
        <p>Savya Raj, a computer engineering student in India.</p>
        <p className="flex gap-5">
          <SecLink href="https://github.com/savya14">GitHub</SecLink>
          <SecLink href="https://www.linkedin.com/in/savya14">LinkedIn</SecLink>
        </p>
        {/* ============================ SAVYA: YOUR OWN WORDS GO HERE, as <p>…</p>. Nothing is shown until then. */}
      </Part>
      <Part id="privacy" title="Privacy">
        <p>There are no accounts, and nothing here follows you. Your browser keeps these, and sends them to nobody:</p>
        <ul className="list-disc space-y-1.5 pl-5">
          <li>the light or dark theme, if you chose one</li>
          <li>whether the sidebar is narrow</li>
          <li>whether the key “/” opens the search, if you switched that off</li>
          <li>until you close the tab: that you have seen the opening of the start page</li>
          <li>until you close the tab: how far you had scrolled, so that the way back leads to the same place</li>
        </ul>
        <p>
          What you type into a search stays in your browser too. On the lists it stands behind the “#” of the address,
          which a browser never sends. The site is hosted by GitHub Pages, which keeps its own logs.
        </p>
      </Part>
    </Page>
  );
}
