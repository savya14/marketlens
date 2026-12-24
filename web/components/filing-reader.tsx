import Link from "next/link";
import type { CSSProperties, ReactNode } from "react";

import { OutIcon } from "@/components/icons";
import { PageHead } from "@/components/page-head";
import { SectionText } from "@/components/section-text";
import { SectionSheet } from "@/components/section-sheet";
import { SecLink } from "@/components/text-link";
import { buttonStyle } from "@/components/ui/button";
import { Ticker } from "@/components/ui/tag";
import type { Schemas } from "@/lib/api/client";
import { companyName } from "@/lib/company-names";
import { FORMS, type Form, filingPeriod, formName, hasPage } from "@/lib/filings";
import { serif } from "@/lib/fonts/serif";
import { formatDate } from "@/lib/format";
import { cutShort, itemName, itemNumber } from "@/lib/items";
import { cn } from "@/lib/utils";

type Report = Schemas["FilingDetail"];

/** A part that does not change from section to section of a report stays where it is (`.stays` in globals.css). */
const staying = (part: string, { accession_no }: Report) => ({ "--stays": `${part}-${accession_no}` }) as CSSProperties;
type Window = Schemas["SectionWindow"];

/** A section in the list: where it is, and whether we have its text. */
export type SectionLink = { code: string; href: string; hasText: boolean };

/**
 * A report to read: its sections at the left, the text of one in the middle, and what the report is at the right.
 * On a smaller page the details come first, and on a phone the sections are a sheet. `windows` is the text of the
 * chosen section; `instead` is what is said when there is none.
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
  const short = chosen && cutShort(filing, chosen);
  const next = sections
    .slice(sections.findIndex(({ code }) => code === chosen) + 1)
    .find(({ hasText }) => hasText);
  return (
    <div
      data-reader
      className={cn(
        serif.variable,
        "grid grid-cols-1 gap-4 @2xl/main:gap-6 @min-[66rem]/main:grid-cols-[minmax(0,1fr)_17.5rem]",
      )}
    >
      <Details
        filing={filing}
        className="@min-[66rem]/main:sticky @min-[66rem]/main:top-[calc(var(--below-bar)+1rem)] @min-[66rem]/main:col-start-2 @min-[66rem]/main:row-start-1 @min-[66rem]/main:self-start low:static"
      />
      {/* A sheet of paper with its table of contents. On a phone the paper is the page itself. */}
      <div className="min-w-0 @2xl/main:panel @2xl/main:grid @2xl/main:grid-cols-[13rem_minmax(0,1fr)] @2xl/main:overflow-clip">
        {sections.length > 0 && (
          <nav
            aria-label="Sections"
            className="border-line bg-band @max-2xl/main:hidden @2xl/main:border-r noscript:block"
          >
            <div
              style={staying("sections", filing)}
              className="stays sticky top-(--below-bar) max-h-[calc(100dvh-var(--below-bar))] overflow-y-auto py-2 low:static low:max-h-none"
            >
              {list}
            </div>
          </nav>
        )}
        <article className="min-w-0">
          {windows ? (
            // The key starts the text afresh when the reader opens another section.
            <SectionText
              key={`${filing.accession_no} ${chosen}`}
              initial={windows}
              sheet={chosen && <SectionSheet current={itemNumber(chosen)}>{list}</SectionSheet>}
              next={next && { href: next.href, name: `${itemNumber(next.code)}, ${itemName(next.code)}` }}
            >
              <h2 className="font-display text-title">{title}</h2>
              <p className="mt-1 text-caption text-ink-2">
                Plain text taken from the filing. Tables lose their columns; see the original for their layout.
              </p>
              {short && (
                <p className="mt-2 text-caption text-note">
                  {short} <SecLink href={filing.sec_url}>Open it on sec.gov</SecLink>
                </p>
              )}
              <div className="mb-8" />
            </SectionText>
          ) : (
            <div className="py-4 @2xl/main:px-8 @2xl/main:py-7">
              {chosen && (
                <div className="mb-6 @2xl/main:hidden">
                  <SectionSheet current={itemNumber(chosen)}>{list}</SectionSheet>
                </div>
              )}
              {title && <h2 className="mb-2 font-display text-title">{title}</h2>}
              <p className="max-w-reading text-ink-2">{instead}</p>
            </div>
          )}
        </article>
      </div>
    </div>
  );
}

/** Whose report it is and which one, above everything else. */
export function FilingHeading({ filing, companyHref }: { filing: Report; companyHref: string }) {
  const { ticker, company_name, form_type, fiscal_year } = filing;
  return (
    <div className="stays" style={staying("title", filing)}>
      <PageHead
        above={
          <Link
            href={companyHref}
            prefetch={false}
            className="group mb-2 inline-flex min-h-8 items-center gap-2.5 text-sm font-medium text-ink-2 transition-colors hover:text-ink pointer-coarse:min-h-11"
          >
            <Ticker className="h-7 bg-card">{ticker}</Ticker>
            <span className="underline decoration-line underline-offset-3 transition-colors group-hover:decoration-current">
              {companyName(ticker, company_name)}
            </span>
          </Link>
        }
        title={
          <>
            {formName(form_type)}
            {fiscal_year !== null && `, ${filingPeriod(filing)}`}
          </>
        }
        className="mb-4"
      />
    </div>
  );
}

function Details({ filing, className }: { filing: Report; className?: string }) {
  const facts: [string, ReactNode][] = [
    ["Form", hasPage(filing) ? FORMS[filing.form_type as Form] : filing.form_type],
    ["Filed", formatDate(filing.filing_date)],
    ["Period ended", filing.period_of_report ? formatDate(filing.period_of_report) : "—"],
    ["Filing", filing.accession_no],
  ];
  return (
    <aside
      aria-label="Details of the filing"
      style={staying("details", filing)}
      className={cn(
        "stays panel flex flex-wrap items-center justify-between gap-x-8 gap-y-4 p-4 @min-[66rem]/main:block @min-[66rem]/main:p-0",
        className,
      )}
    >
      <dl className="flex flex-wrap gap-x-2 gap-y-3 text-sm @xl/main:gap-x-8 @min-[66rem]/main:block @min-[66rem]/main:divide-y @min-[66rem]/main:divide-line">
        {facts.map(([name, fact]) => (
          <div
            key={name}
            className="@max-xl/main:min-w-[calc(50%-0.25rem)] @min-[66rem]/main:flex @min-[66rem]/main:items-baseline @min-[66rem]/main:justify-between @min-[66rem]/main:gap-3 @min-[66rem]/main:px-4 @min-[66rem]/main:py-2.5"
          >
            <dt className="text-caption text-ink-3">{name}</dt>
            <dd className="whitespace-nowrap tabular-nums">{fact}</dd>
          </div>
        ))}
      </dl>
      <div className="@max-xl/main:w-full @min-[66rem]/main:border-t @min-[66rem]/main:border-line @min-[66rem]/main:p-4">
        <a
          href={filing.sec_url}
          target="_blank"
          rel="noreferrer"
          className={buttonStyle({ variant: "primary" }, "w-full")}
        >
          Open the original on sec.gov
          <OutIcon />
        </a>
      </div>
    </aside>
  );
}

/** The mark beside the current section shows how much of it is loaded, and how much has been read. */
function SectionList({ sections, chosen }: { sections: SectionLink[]; chosen: string | undefined }) {
  return (
    <ul className="text-sm">
      {sections.map(({ code, href, hasText }) => {
        const current = code === chosen;
        return (
          <li
            key={code}
            className={cn("relative px-4 py-2 transition-colors", current ? "bg-film-soft" : "hover:bg-well")}
          >
            {current && (
              <>
                <span
                  aria-hidden
                  className="absolute inset-y-0 left-0 w-0.75 origin-top scale-y-(--loaded) bg-mute noscript:hidden"
                />
                <span
                  aria-hidden
                  className="absolute inset-y-0 left-0 w-0.75 origin-top scale-y-(--read) bg-film noscript:scale-y-100"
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
                className="font-medium after:absolute after:inset-0 focus-visible:outline-none focus-visible:after:outline-2 focus-visible:after:-outline-offset-2 focus-visible:after:outline-film"
              >
                {itemNumber(code)}
              </Link>
            )}
            <span className="block text-caption text-ink-2">
              {itemName(code)}
              {!hasText && <span className="block text-ink-3"> (no text here)</span>}
            </span>
            {current && hasText && (
              <span data-read className="block text-caption text-ink-2 tabular-nums noscript:hidden">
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
