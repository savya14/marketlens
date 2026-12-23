import Link from "next/link";

import { ValueLink } from "@/components/receipt";
import type { Schemas } from "@/lib/api/client";
import { fiscalYearEnd, openingSentence, type Tab } from "@/lib/company";
import { cn } from "@/lib/utils";

/** The company's name, and its views in a row that stays below the bar while the page scrolls. */
export function CompanyHeader({
  name,
  ticker,
  tabs,
}: {
  name: string | null;
  ticker: string;
  tabs: Tab[];
}) {
  return (
    <>
      <h1 className="text-title font-semibold">
        {name ?? ticker} <span className="font-normal text-ink-3">{ticker}</span>
      </h1>
      <CompanyTabs tabs={tabs} className="sticky top-(--below-bar) z-25 mt-3 low:static" />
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

type About = {
  company: Schemas["CompanyProfile"];
  metrics: Schemas["MetricSeries"][];
  reports?: ReadonlySet<string>;
};

/** The newest year of a company in one sentence; its amount and its date have receipts. */
export function OpeningSentence({ company, metrics, reports }: About) {
  const sentence = openingSentence(company.name ?? company.ticker, metrics);
  const revenue = metrics.find(({ metric }) => metric === "revenue")?.label ?? "";
  if (sentence === null) return null;
  return (
    <p className="text-heading text-ink-2 sm:text-figure sm:leading-tight">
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

/** What a page about a company says first: one sentence about its newest year, and who it is. */
export function CompanyOpening({ company, metrics, reports }: About) {
  const facts: [string, string | null][] = [
    ["Sector", company.sector],
    ["SEC industry", company.industry && `${company.industry} (SIC ${company.sic ?? "—"})`],
    ["Exchange", company.exchange],
    ["Fiscal year ends", fiscalYearEnd(company.fiscal_year_end, metrics)],
  ];
  return (
    <div className="grid gap-x-16 gap-y-8 pt-8 pb-12 lg:grid-cols-[minmax(0,1fr)_20rem] lg:pt-10">
      <div className="max-w-3xl">
        <OpeningSentence company={company} metrics={metrics} reports={reports} />
        <p className="mt-4 text-caption text-ink-3">
          <span className="pointer-coarse:hidden">Point at</span>
          <span className="not-pointer-coarse:hidden">Tap</span> any number on this page to see the
          filing it came from.
        </p>
      </div>
      <dl className="grid grid-cols-[auto_1fr] content-start gap-x-6 gap-y-1.5 text-sm md:max-lg:grid-cols-[auto_1fr_auto_1fr]">
        {facts.map(([name, fact]) => (
          <div key={name} className="col-span-2 grid grid-cols-subgrid">
            <dt className="text-ink-3">{name}</dt>
            <dd>{fact ?? "—"}</dd>
          </div>
        ))}
      </dl>
    </div>
  );
}
