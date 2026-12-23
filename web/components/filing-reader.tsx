import Link from "next/link";
import type { ReactNode } from "react";

import { OutIcon } from "@/components/icons";
import { SectionText } from "@/components/section-text";
import { SectionSheet } from "@/components/section-sheet";
import { ALONE, SecLink, TextLink } from "@/components/text-link";
import { buttonStyle } from "@/components/ui/button";
import type { Schemas } from "@/lib/api/client";
import { FORMS, type Form, filingPeriod, hasPage } from "@/lib/filings";
import { serif } from "@/lib/fonts/serif";
import { formatDate } from "@/lib/format";
import { itemName, itemNumber } from "@/lib/items";
import { cn } from "@/lib/utils";

type Report = Schemas["FilingDetail"];
type Window = Schemas["SectionWindow"];

/** A section in the list: where it is, and whether we have its text. */
export type SectionLink = { code: string; href: string; hasText: boolean };

/**
 * A report to read: its sections at the left, the text of one in the middle, and what the report is at
 * the right. On a smaller screen the details come first, and on a phone the sections are a sheet.
 * `windows` is the text of the chosen section; `instead` is what is said when there is none.
 */
export function FilingReader({
  filing,
  sections,
  chosen,
  windows,
  instead,
}: {
  filing: Report;
  sections: SectionLink[];
  chosen: string | undefined;
  windows?: [Window, ...Window[]];
  instead?: ReactNode;
}) {
  const list = <SectionList sections={sections} chosen={chosen} />;
  const title = chosen && `${itemNumber(chosen)}: ${itemName(chosen)}`;
  const next = sections
    .slice(sections.findIndex(({ code }) => code === chosen) + 1)
    .find(({ hasText }) => hasText);
  return (
    <div
      data-reader
      className={cn(
        serif.variable,
        "grid grid-cols-1 gap-x-12 md:grid-cols-[11rem_minmax(0,1fr)] xl:grid-cols-[11rem_minmax(0,1fr)_15rem]",
      )}
    >
      <Details
        filing={filing}
        className="pb-6 md:col-span-2 md:pb-8 xl:sticky xl:top-(--below-bar) xl:col-span-1 xl:col-start-3 xl:row-start-1 xl:self-start xl:pt-5"
      />
      {sections.length > 0 && (
        <nav
          aria-label="Sections"
          className="max-md:hidden md:sticky md:top-(--below-bar) md:max-h-[calc(100dvh-var(--below-bar))] md:self-start md:overflow-y-auto md:pt-3 md:pb-8 xl:col-start-1 xl:row-start-1 noscript:block noscript:pb-8"
        >
          {list}
        </nav>
      )}
      <article className="min-w-0 xl:col-start-2 xl:row-start-1">
        {windows ? (
          // The key starts the text afresh when the reader opens another section.
          <SectionText
            key={`${filing.accession_no} ${chosen}`}
            initial={windows}
            sheet={
              chosen && <SectionSheet current={itemNumber(chosen)}>{list}</SectionSheet>
            }
            next={next && { href: next.href, name: `${itemNumber(next.code)}, ${itemName(next.code)}` }}
          >
            <h2 className="text-heading font-semibold">{title}</h2>
            <p className="mt-1 mb-8 max-w-reading text-caption text-ink-2">
              Plain text taken from the filing. Tables lose their columns; see the original for
              their layout.
            </p>
          </SectionText>
        ) : (
          <div className="py-4 md:pt-3">
            {chosen && (
              <div className="mb-6 md:hidden">
                <SectionSheet current={itemNumber(chosen)}>{list}</SectionSheet>
              </div>
            )}
            {title && <h2 className="mb-3 text-heading font-semibold">{title}</h2>}
            <p className="max-w-reading text-ink-2">{instead}</p>
          </div>
        )}
      </article>
    </div>
  );
}

/** Whose report it is and which one, above everything else. */
export function FilingHeading({ filing, companyHref }: { filing: Report; companyHref: string }) {
  const period = filing.fiscal_year === null ? "" : `, ${filingPeriod(filing)}`;
  return (
    <header className="mb-4 md:mb-6">
      <p className="text-sm">
        <TextLink href={companyHref} className={ALONE}>
          {filing.company_name ?? filing.ticker}
        </TextLink>
      </p>
      <h1 className="mt-1 text-title font-semibold">
        {filing.form_type}
        {period}
      </h1>
    </header>
  );
}

function Details({ filing, className }: { filing: Report; className?: string }) {
  const facts: [string, ReactNode][] = [
    ["Form", hasPage(filing) ? FORMS[filing.form_type as Form] : filing.form_type],
    ["Filed", formatDate(filing.filing_date)],
    ["Period ended", filing.period_of_report ? formatDate(filing.period_of_report) : "—"],
    ["Filing", <span key="no" className="font-mono text-micro">{filing.accession_no}</span>],
  ];
  return (
    <aside aria-label="Details of the filing" className={className}>
      <dl className="flex flex-wrap gap-x-8 gap-y-3 text-sm xl:block xl:space-y-3">
        {facts.map(([name, fact]) => (
          <div key={name}>
            <dt className="text-caption text-ink-3">{name}</dt>
            <dd className="tabular-nums">{fact}</dd>
          </div>
        ))}
      </dl>
      <a
        href={filing.sec_url}
        target="_blank"
        rel="noreferrer"
        className={buttonStyle({ variant: "primary" }, "mt-5 max-sm:w-full")}
      >
        Open the original on sec.gov
        <OutIcon />
      </a>
    </aside>
  );
}

/** The mark beside the current section shows how much of it is loaded, and how much has been read. */
function SectionList({ sections, chosen }: { sections: SectionLink[]; chosen: string | undefined }) {
  return (
    <ul className="border-l-2 border-line text-sm">
      {sections.map(({ code, href, hasText }) => {
        const current = code === chosen;
        return (
          <li
            key={code}
            className={cn("relative py-2 pl-4", !current && "hover:bg-band")}
          >
            {current && (
              <>
                <span
                  aria-hidden
                  className="absolute inset-y-0 -left-0.5 w-0.5 origin-top scale-y-(--loaded) bg-mute noscript:hidden"
                />
                <span
                  aria-hidden
                  className="absolute inset-y-0 -left-0.5 w-0.5 origin-top scale-y-(--read) bg-film noscript:scale-y-100"
                />
              </>
            )}
            {current ? (
              <span aria-current="page" className="font-medium text-film">
                {itemNumber(code)}
              </span>
            ) : (
              <Link
                href={href}
                prefetch={false}
                className="font-medium after:absolute after:inset-0"
              >
                {itemNumber(code)}
              </Link>
            )}
            <span className="block text-caption text-ink-2">
              {itemName(code)}
              {!hasText && <span className="block text-ink-3"> (no text here)</span>}
            </span>
            {current && hasText && (
              <span data-read className="block text-caption text-ink-3 tabular-nums noscript:hidden">
                0% read
              </span>
            )}
          </li>
        );
      })}
    </ul>
  );
}

/** What is said in place of a text that we do not have, and where it is. */
export function NoText({ filing, children }: { filing: Report; children: ReactNode }) {
  return (
    <>
      {children} <SecLink href={filing.sec_url}>Read the original</SecLink>.
    </>
  );
}
