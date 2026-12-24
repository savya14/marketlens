import Link from "next/link";
import type { ReactNode } from "react";

import { OutIcon } from "@/components/icons";
import { Mark } from "@/components/mark";
import { getCompanies } from "@/lib/api/server";
import { GAPS } from "@/lib/gaps";
import { REPOSITORY } from "@/lib/links";
import { ALL_METRICS } from "@/lib/metrics";

import { isTrial, setting } from "../lib/demo";
import { SiteName } from "./site-name";

type Entry = {
  text: string;
  href: string;
  /** How many of them there are, or what it is. */
  note?: string | number;
};

/** Where everything is, what must be said on every page, who made it, and the name. */
export async function ShowcaseFooter({ data }: { data: string }) {
  const companies = await getCompanies();
  const release = setting("SHOWCASE_RELEASE");
  const columns: { title: string; entries: Entry[] }[] = [
    {
      title: "Look at",
      entries: [
        { text: "Dashboard", href: "/dashboard" },
        { text: "Companies", href: "/companies", note: companies.length },
        { text: "Metrics", href: "/metrics", note: ALL_METRICS.length },
      ],
    },
    {
      title: "Behind it",
      entries: [
        { text: "Known mistakes", href: "/#gaps", note: GAPS.length },
        { text: "How it is built", href: "/how-it-is-built" },
        { text: "About", href: "/about" },
      ],
    },
    {
      title: "Project",
      entries: [
        { text: "GitHub", href: REPOSITORY },
        { text: "Licence", href: `${REPOSITORY}/blob/main/LICENSE`, note: "MIT" },
        { text: "Install", href: "/#install", note: isTrial(release) ? "trial" : undefined },
      ],
    },
  ];
  return (
    <footer className="site-end print:hidden">
      <div className="mx-auto max-w-show px-(--gutter)">
        <div className="grid gap-x-10 gap-y-9 border-t border-line pt-10 lg:grid-cols-[5fr_8fr] lg:pt-16">
          <div className="max-w-80">
            <Mark className="size-8" />
            <p className="mt-4 text-lead text-ink-2">Every number links to the filing it came from.</p>
            <p className="mt-2 text-sm text-ink-2">Made by Savya Raj</p>
          </div>
          <nav aria-label="Site" className="grid grid-cols-2 gap-x-6 gap-y-7 sm:grid-cols-3">
            {columns.map(({ title, entries }) => (
              <div key={title} className="min-w-0">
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
        <div className="mt-10 flex flex-wrap lg:mt-14 justify-between gap-x-10 gap-y-1 text-caption text-ink-2">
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
      <OutIcon className="size-3 shrink-0 text-ink-3" />
    </a>
  );
}
