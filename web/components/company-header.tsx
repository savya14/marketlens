import Link from "next/link";
import type { ReactNode } from "react";

import { FullLogo } from "@/components/company-logo";
import { PageHead } from "@/components/page-head";
import { ValueLink } from "@/components/receipt";
import { SecLink } from "@/components/text-link";
import { Panel, PanelHead } from "@/components/ui/panel";
import { Ticker } from "@/components/ui/tag";
import type { Schemas } from "@/lib/api/client";
import { fiscalYearEnd, type Piece, quarterSentence, type Tab, yearSentence } from "@/lib/company";
import { companyName } from "@/lib/company-names";
import { cn } from "@/lib/utils";

type Company = Omit<Schemas["CompanyProfile"], "latest_filings" | "fiscal_years">;
type Metrics = Schemas["MetricSeries"][];

/** Who the company is, and its views in a row that stays at the top while the page scrolls. */
export function CompanyHeader({
  company: { ticker, name, sector, exchange },
  tabs,
  note,
  sectorHref,
}: {
  company: Company;
  tabs: Tab[];
  /** Something that a reader must know about its data. */
  note?: ReactNode;
  /** The page of its sector, if there is one. */
  sectorHref?: string;
}) {
  return (
    <>
      <PageHead
        title={
          <span data-keep="" className="flex w-fit flex-wrap items-center gap-x-3 gap-y-1">
            <span className="page-name" data-of={ticker}>{companyName(ticker, name)}</span>
            <Ticker className="page-ticker h-7 bg-bg font-sans text-caption">{ticker}</Ticker>
          </span>
        }
        // Beside the name and the line below it; on a phone above them.
        actions={<FullLogo ticker={ticker} />}
        className="mb-1.5 @xl/main:flex-nowrap @xl/main:*:last:-mb-8.5 @max-xl/main:*:last:order-first @max-xl/main:*:last:basis-full"
      />
      <p className="page-line w-fit text-sm text-ink-2 @2xl/main:text-base print:mb-5">
        {sector && sectorHref ? (
          <Link href={sectorHref} prefetch={false} className="underline decoration-line underline-offset-4 transition-colors hover:text-film hover:decoration-film">
            {sector}
          </Link>
        ) : (
          sector
        )}
        {sector && exchange && " · "}
        {exchange}
      </p>
      {note}
      <CompanyTabs tabs={tabs} className="sticky top-(--below-bar) z-25 mt-2.5 low:static print:hidden" />
    </>
  );
}

export function CompanyTabs({ tabs, className }: { tabs: Tab[]; className?: string }) {
  return (
    <nav aria-label="Company" className={cn("border-b border-line bg-bg", className)}>
      <ul className="page-tabs -mx-3 flex h-(--tabs) w-fit">
        {tabs.map(({ href, label, current }) => (
          <li key={label}>
            <Link
              href={href}
              prefetch={false}
              aria-current={current ? "page" : undefined}
              className="relative flex h-full items-center px-3 text-sm font-medium text-ink-2 transition-colors hover:text-ink active:text-film aria-[current=page]:text-ink"
            >
              {label}
              {current && <span aria-hidden className="tab-line absolute inset-x-3 -bottom-px h-0.5 bg-film" />}
            </Link>
          </li>
        ))}
      </ul>
    </nav>
  );
}

/** A sentence of which each figure and each date shows where it comes from. */
export function Sentence({
  pieces,
  label,
  reports,
}: {
  pieces: Piece[] | null;
  /** The name of the metric that the sentence is about. */
  label: string;
  reports?: ReadonlySet<string>;
}) {
  return pieces?.map(({ text, value }) =>
    value === undefined ? (
      text
    ) : (
      <ValueLink
        key={text}
        label={label}
        value={value}
        here={reports?.has(value.source_accession) ? `/filings/${value.source_accession}` : undefined}
        className="font-medium underline-offset-[0.22em]"
      >
        {text}
      </ValueLink>
    ),
  );
}

/** What a page about a company says first: its newest year and its newest quarter, and what to do with a number. */
export function CompanyOpening({
  company,
  annual,
  quarterly,
  reports,
  reported,
}: {
  company: Company;
  annual: Metrics;
  quarterly: Metrics;
  reports?: ReadonlySet<string>;
  /** The last day of the newest report. */
  reported?: string | null;
}) {
  const year = yearSentence(companyName(company.ticker, company.name), annual);
  const quarter = quarterSentence(annual, quarterly, reported);
  const label = annual.find(({ metric }) => metric === "revenue")?.label ?? "";
  if (year === null && quarter === null) return null;
  return (
    <div className="max-w-4xl pt-6 pb-7">
      <p data-keep="" className="text-heading leading-snug text-pretty text-ink-2 sm:text-[1.5rem] sm:leading-tight">
        <Sentence pieces={year} label={label} reports={reports} />{" "}
        <Sentence pieces={quarter} label={label} reports={reports} />
      </p>
      {/* Without JavaScript a number is only a link. */}
      <p className="mt-2.5 text-sm text-ink-3 noscript:hidden print:hidden">
        <span className="pointer-coarse:hidden">Point at</span>
        <span className="not-pointer-coarse:hidden">Tap</span> any number on this page to see the filing it came
        from.
      </p>
    </div>
  );
}

/** As what the SEC lists the company. Who looks for this knows the words; everybody else has read the top. */
export function CompanyDetails({
  company: { name, industry, sic, cik, fiscal_year_end },
  metrics,
}: {
  company: Company;
  /** The annual values: they say on which days its years really ended. */
  metrics: Metrics;
}) {
  const facts: [name: string, fact: string | null | undefined][] = [
    ["Name at the SEC", name],
    ["Industry", industry],
    ["SIC code", sic],
    ["Fiscal year ends", fiscalYearEnd(fiscal_year_end, metrics)],
  ];
  return (
    <Panel aria-labelledby="company-details" className="overflow-clip">
      <PanelHead id="company-details" title="Company details">
        <SecLink
          href={`https://www.sec.gov/cgi-bin/browse-edgar?action=getcompany&CIK=${cik}&type=10-&dateb=&owner=include&count=40`}
          className="text-sm"
        >
          All its filings on sec.gov
        </SecLink>
      </PanelHead>
      <dl className="grid gap-px border-t border-line bg-line text-sm @xl/main:grid-cols-2 @4xl/main:grid-cols-4">
        {facts.map(([label, fact]) => (
          <div key={label} className="bg-card px-4 py-3">
            <dt className="text-caption text-ink-3">{label}</dt>
            <dd className="mt-0.5 wrap-anywhere">{fact ?? "—"}</dd>
          </div>
        ))}
      </dl>
    </Panel>
  );
}
