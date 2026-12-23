import Link from "next/link";
import type { ReactNode } from "react";

import { PageHead } from "@/components/page-head";
import { ValueLink } from "@/components/receipt";
import { Ticker } from "@/components/ui/tag";
import type { Schemas } from "@/lib/api/client";
import { fiscalYearEnd, openingSentence, type Tab } from "@/lib/company";
import { cn } from "@/lib/utils";

type About = {
  company: Schemas["CompanyProfile"];
  /** The annual values: they say on which days its years really ended. */
  metrics: Schemas["MetricSeries"][];
};

/** Who the company is, and its views in a row that stays at the top while the page scrolls. */
export function CompanyHeader({ company, metrics, tabs }: About & { tabs: Tab[] }) {
  const { name, ticker, sector, industry, sic, exchange } = company;
  const yearEnd = fiscalYearEnd(company.fiscal_year_end, metrics);
  const facts: [name: string, fact: string | null, said?: boolean][] = [
    ["Sector", sector],
    ["SEC industry", industry && `${industry} (SIC\u00a0${sic ?? "—"})`],
    ["Exchange", exchange],
    ["Fiscal year ends", yearEnd && yearEnd.replace(/^Around/, "around"), true],
  ];
  return (
    <>
      <PageHead
        title={
          <span className="flex flex-wrap items-center gap-x-3 gap-y-1">
            {name ?? ticker}
            <Ticker className="h-7 bg-bg font-sans text-caption">{ticker}</Ticker>
          </span>
        }
        className="mb-1.5 [&_h1]:tracking-normal" // most names are in capitals, which need the air
      />
      <dl className="flex flex-wrap gap-x-2 text-sm text-ink-2 @2xl/main:text-base">
        {facts
          .filter(([, fact]) => fact !== null)
          .map(([label, fact, said]) => (
            <div key={label} className="group flex gap-x-1">
              <dt className={cn("whitespace-nowrap", !said && "sr-only")}>{label}</dt>
              <dd>
                {fact}
                <span aria-hidden className="ml-2 text-ink-3 group-last:hidden">
                  ·
                </span>
              </dd>
            </div>
          ))}
      </dl>
      <CompanyTabs tabs={tabs} className="sticky top-(--below-bar) z-25 mt-2.5 low:static" />
    </>
  );
}

export function CompanyTabs({ tabs, className }: { tabs: Tab[]; className?: string }) {
  return (
    <nav aria-label="Company" className={cn("border-b border-line bg-bg", className)}>
      <ul className="-mx-3 flex h-(--tabs)">
        {tabs.map(({ href, label, current }) => (
          <li key={href}>
            <Link
              href={href}
              prefetch={false}
              aria-current={current ? "page" : undefined}
              className="relative flex h-full items-center px-3 text-sm font-medium text-ink-2 transition-colors after:absolute after:inset-x-3 after:-bottom-px after:h-0.5 after:bg-film after:opacity-0 hover:text-ink aria-[current=page]:text-ink aria-[current=page]:after:opacity-100"
            >
              {label}
            </Link>
          </li>
        ))}
      </ul>
    </nav>
  );
}

/** The newest year of a company in one sentence; its amount and its date have receipts. */
export function OpeningSentence({
  company,
  metrics,
  reports,
  className,
}: About & { reports?: ReadonlySet<string>; className?: string }) {
  const sentence = openingSentence(company.name ?? company.ticker, metrics);
  const revenue = metrics.find(({ metric }) => metric === "revenue")?.label ?? "";
  if (sentence === null) return null;
  return (
    <p className={cn("text-heading text-ink-2 sm:text-[1.5rem] sm:leading-tight", className)}>
      {sentence.map(({ text, value }) =>
        value === undefined ? (
          text
        ) : (
          <ValueLink
            key={text}
            label={revenue}
            value={value}
            here={reports?.has(value.source_accession) ? `/filings/${value.source_accession}` : undefined}
            className="font-medium underline-offset-[0.22em]"
          >
            {text}
          </ValueLink>
        ),
      )}
    </p>
  );
}

/** What a page about a company says first: one sentence about its newest year, and what to do with a number. */
export function CompanyOpening({ children, ...about }: About & { reports?: ReadonlySet<string>; children?: ReactNode }) {
  return (
    <div className="max-w-4xl pt-6 pb-6">
      <OpeningSentence {...about} />
      {/* Without JavaScript a number is only a link. */}
      <p className="mt-2 text-sm text-ink-3 noscript:hidden">
        <span className="pointer-coarse:hidden">Point at</span>
        <span className="not-pointer-coarse:hidden">Tap</span> any number on this page to see the filing it came
        from.
      </p>
      {children}
    </div>
  );
}
