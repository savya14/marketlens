import Link from "next/link";
import type { ReactNode } from "react";

import { Mark } from "@/components/mark";
import { getCompanies } from "@/lib/api/server";
import { formatCount } from "@/lib/format";

import { comparisonChoices, isTrial, REPOSITORY, setting } from "../lib/demo";
import { ALL_GAPS, GAPS } from "../lib/gaps";
import { EVIDENCE, TOTALS } from "../lib/measured";
import { SiteName } from "./site-name";

type Entry = {
  text: string;
  href: string;
  /** How many of them there are, or what it is. */
  note?: string | number;
};

/** Where everything is, what must be said on every page, and the name. */
export async function ShowcaseFooter({ data }: { data: string }) {
  const [companies, { tickers, metrics }] = await Promise.all([getCompanies(), comparisonChoices()]);
  const release = setting("SHOWCASE_RELEASE");
  const columns: { title: string; entries: Entry[] }[] = [
    {
      title: "Look at",
      entries: [
        ...companies.map(({ ticker, name }) => ({
          text: name ?? ticker,
          href: `/companies/${ticker}`,
          note: ticker,
        })),
        { text: "Compare", href: "/compare", note: `${tickers.length} by ${metrics.length}` },
      ],
    },
    {
      title: "Data",
      entries: [
        { text: "SEC EDGAR", href: "https://www.sec.gov/edgar/search/", note: "source" },
        { text: "All reports", href: EVIDENCE.state, note: formatCount(TOTALS.reports) },
        { text: "Mistakes here", href: "/#gaps", note: GAPS.length },
        { text: "All known gaps", href: ALL_GAPS },
      ],
    },
    {
      title: "Project",
      entries: [
        { text: "Install the full app", href: "/#install", note: isTrial(release) ? "trial" : undefined },
        { text: "The code on GitHub", href: REPOSITORY },
        { text: "Licence", href: `${REPOSITORY}/blob/main/LICENSE`, note: "MIT" },
        { text: "This release", href: `${REPOSITORY}/releases`, note: release },
      ],
    },
  ];
  return (
    <footer className="site-end">
      <div className="mx-auto max-w-show px-(--gutter)">
        <div className="grid gap-x-10 gap-y-12 border-t border-line pt-14 lg:grid-cols-[5fr_8fr] lg:pt-16">
          <div className="max-w-80">
            <Mark className="size-8" />
            <p className="mt-4 text-lead text-ink-2">Every number links to the filing it came from.</p>
          </div>
          <nav aria-label="Site" className="grid grid-cols-2 gap-x-6 gap-y-10 sm:grid-cols-3">
            {columns.map(({ title, entries }) => (
              <div key={title} className="min-w-0 first:max-sm:col-span-2">
                <h2 className="text-caption text-ink-3">{title}</h2>
                <ul className="mt-3 text-sm">
                  {entries.map((entry) => (
                    <li key={entry.text}>
                      <FooterLink {...entry} />
                    </li>
                  ))}
                </ul>
              </div>
            ))}
          </nav>
        </div>
        <div className="mt-14 flex flex-wrap justify-between gap-x-10 gap-y-1 text-caption text-ink-2">
          {/* scripts/showcase.py looks for the first sentence on every page. */}
          <p>Research only, not investment advice. Data from SEC EDGAR filings.</p>
          <p>{data}</p>
        </div>
        <SiteName />
      </div>
    </footer>
  );
}

function FooterLink({ text, href, note }: Entry) {
  const look =
    "group flex min-h-8 items-center gap-2 py-1 transition-colors hover:text-film pointer-coarse:min-h-11";
  const content: ReactNode = (
    <>
      <span className="min-w-0 truncate">{text}</span>
      {note !== undefined && (
        <span className="shrink-0 rounded-control bg-well px-1.5 text-micro leading-5 text-ink-2 tabular-nums">
          {note}
        </span>
      )}
    </>
  );
  return href.startsWith("/") ? (
    <Link href={href} prefetch={false} className={look}>
      {content}
    </Link>
  ) : (
    <a href={href} target="_blank" rel="noreferrer" className={look}>
      {content}
    </a>
  );
}
