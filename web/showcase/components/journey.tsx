import type { ReactNode } from "react";

import { ReceiptBody } from "@/components/receipt";
import { SecLink } from "@/components/text-link";
import type { Schemas } from "@/lib/api/client";
import { formatDate, formatRounded } from "@/lib/format";
import { receiptOf } from "@/lib/receipt";
import { cn } from "@/lib/utils";

import type { Story } from "../lib/story";
import { yearsOf } from "../lib/years";
import { Section } from "./section";

type Value = Schemas["MetricValue"];

/**
 * One number on its way from the filing to the screen, in five steps with their real values. The last one
 * ends in its receipt, which is open here, so that everybody sees one without pointing at anything.
 */
export function Journey({ story, reports }: { story: Story; reports: ReadonlySet<string> }) {
  const { company, annual, revenue: value } = story;
  const passage = story.places.find(({ name }) => name === "revenue")?.passage;
  if (!annual || !value) return null;
  const name = company.name ?? company.ticker;
  const derived = value.derivation !== "reported";
  const { most } = yearsOf(value.period_start ?? value.period_end, value.period_end);
  const receipt = receiptOf({
    label: "Revenue",
    value,
    company: company.ticker,
    here: reports.has(value.source_accession) ? `/filings/${value.source_accession}` : undefined,
  });
  return (
    <Section
      id="one-number"
      title="Follow one number from the filing to the screen"
      lead={`The revenue of ${name} for fiscal ${value.fiscal_year}. Every number here has come this way, and its receipt shows it.`}
    >
      <ol className="mt-12 grid grid-cols-1 gap-y-11 lg:mt-20 xl:grid-cols-[minmax(0,1.5fr)_repeat(3,minmax(0,1fr))_minmax(0,2.1fr)]">
        <Step
          title="The filing"
          shown={
            <Frame>
              <p className="flex flex-wrap justify-between gap-x-3 border-b border-line pb-2 text-micro text-ink-2">
                {annual.form_type}
                <span className="font-mono">{annual.accession_no}</span>
              </p>
              {passage && (
                <div className="-mr-4 -ml-1 overflow-hidden mask-[linear-gradient(to_right,#000_70%,transparent)] pt-2 pl-1 font-serif text-base leading-7 text-ink-3 *:whitespace-nowrap">
                  {passage.before.slice(-1).map((line) => (
                    <p key={line}>{line}</p>
                  ))}
                  <p className="text-ink">
                    {passage.line.start}
                    <span className="under-lens mx-0.5">{passage.line.figure}</span>
                    {passage.line.end}
                  </p>
                  {passage.after.slice(0, 1).map((line) => (
                    <p key={line}>{line}</p>
                  ))}
                </div>
              )}
            </Frame>
          }
        >
          {passage ? "This row is in" : "This is"} the annual report that {name} filed on{" "}
          {formatDate(annual.filing_date)}
          {passage && ", in millions"}.{" "}
          <SecLink href={value.source_url} className="whitespace-nowrap">
            Open the filing
          </SecLink>
        </Step>
        <Step
          title="The tag"
          shown={
            <Frame>
              <dl className="space-y-3 text-micro">
                <div>
                  <dt className="text-ink-3">Concept</dt>
                  <dd className="mt-1 font-mono wrap-anywhere">
                    <span className="under-lens box-decoration-clone">{value.source_concept}</span>
                  </dd>
                </div>
                <div>
                  <dt className="text-ink-3">Value</dt>
                  <dd className="mt-0.5 font-mono">{value.value}</dd>
                </div>
                <div>
                  <dt className="text-ink-3">Unit</dt>
                  <dd className="mt-0.5 font-mono">{value.unit}</dd>
                </div>
              </dl>
            </Frame>
          }
        >
          The same figure in the data that is filed with the report: every digit, and a name from a
          list that all companies use.
        </Step>
        <Step
          title="The period"
          shown={
            <Frame>
              <Calendar value={value} />
            </Frame>
          }
        >
          {value.period_start
            ? `${formatDate(value.period_start)} to ${formatDate(value.period_end)}. `
            : `As of ${formatDate(value.period_end)}. `}
          {most !== value.fiscal_year &&
            `Most of fiscal ${value.fiscal_year} lies in ${most}, so the days count and not the name of the year.`}
        </Step>
        <Step
          title="Reported or derived"
          shown={
            <Frame>
              <Way chosen={!derived} name="Reported">
                as the company gave it
              </Way>
              <Way chosen={derived} name="Derived">
                one figure minus others
              </Way>
            </Frame>
          }
        >
          {derived
            ? "It is not in the filing: it is the difference of two figures that are."
            : "It is in the filing. A fourth quarter often is not: then we take the year minus three quarters, and say “derived”."}
        </Step>
        <Step
          last
          title="The number, with its receipt"
          shown={
            <>
              <p className="pt-1 pl-1 text-title font-semibold">
                <span className="under-lens">{formatRounded(value.value, value.unit)}</span>
              </p>
              <div className="mt-4 rounded-panel border border-line bg-bg p-4 shadow-float">
                <ReceiptBody receipt={receipt} />
              </div>
            </>
          }
        >
          <span className="pointer-coarse:hidden">Point at</span>
          <span className="not-pointer-coarse:hidden">Tap</span> any number on this site, and this
          opens. The link leads to the filing, not to the line in it.
        </Step>
      </ol>
    </Section>
  );
}

/**
 * A station on the line. The line is drawn piece by piece with the steps: across on a wide screen, down on
 * a narrow one, where a tablet has room for the words beside what they are about.
 */
function Step({
  title,
  shown,
  children,
  last = false,
}: {
  title: string;
  shown: ReactNode;
  children: ReactNode;
  last?: boolean;
}) {
  return (
    <li className="relative pl-8 sm:max-xl:grid sm:max-xl:grid-cols-[minmax(0,23rem)_minmax(0,1fr)] sm:max-xl:items-center sm:max-xl:gap-x-10 xl:pt-10 xl:pr-7 xl:pl-0 xl:last:pr-0">
      {!last && (
        <span
          aria-hidden
          className="absolute top-3 -bottom-13 left-[7px] w-0.5 bg-film/30 xl:inset-x-0 xl:top-[7px] xl:bottom-auto xl:h-0.5 xl:w-auto"
        />
      )}
      {/* The aperture of the mark: open on the way, filled where the number is on the page. */}
      <span
        aria-hidden
        className={cn(
          "absolute top-0.5 left-0 size-4 rounded-[5px] border-2 border-film xl:top-0",
          last ? "bg-film" : "bg-bg",
        )}
      />
      <h3 className="text-sm font-medium sm:max-xl:col-span-2">{title}</h3>
      <div className="mt-3 min-w-0">{shown}</div>
      <p className="mt-3 max-w-md text-sm text-ink-2 xl:mt-4">{children}</p>
    </li>
  );
}

/** What a step shows. On a wide screen all are as high as each other. */
function Frame({ children }: { children: ReactNode }) {
  return (
    <div className="flex flex-col justify-center overflow-hidden rounded-panel border border-line p-4 xl:h-50">
      {children}
    </div>
  );
}

/** One of the two ways to a number; the one that was taken lies under the lens. */
function Way({ chosen, name, children }: { chosen: boolean; name: string; children: ReactNode }) {
  return (
    <p className="py-2 pl-1 text-micro text-ink-3">
      <span className={cn("text-base font-medium", chosen && "under-lens")}>{name}</span>
      <span className="mt-1.5 block">{children}</span>
    </p>
  );
}

/** The days of the period on the calendar, to scale: a fiscal year is seldom a calendar year. */
function Calendar({ value }: { value: Value }) {
  const { years, from, to } = yearsOf(value.period_start ?? value.period_end, value.period_end);
  /** Where a place on the whole calendar lies in the year number `at`, in percent. */
  const within = (place: number, at: number) =>
    Math.min(100, Math.max(0, place * years.length - at * 100));
  return (
    <div aria-hidden className="space-y-3 text-micro text-ink-3 tabular-nums">
      {years.map((year, at) => (
        <div key={year}>
          {year}
          <div className="relative mt-1 grid h-6 grid-cols-12 overflow-hidden rounded-[2px] bg-film-soft">
            <span
              className="absolute inset-y-0 bg-film"
              style={{ left: `${within(from, at)}%`, right: `${100 - within(to, at)}%` }}
            />
            {Array.from({ length: 12 }, (_, month) => (
              <span key={month} className="relative border-bg not-first:border-l" />
            ))}
          </div>
        </div>
      ))}
      <p className="-mt-1.5 flex justify-between">
        <span>Jan</span>
        <span>Dec</span>
      </p>
    </div>
  );
}
