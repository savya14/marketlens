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

/**
 * One number on its way from the filing to the screen, in five steps with their real values. The last one
 * ends in its receipt, which is open here, so that everybody sees one without pointing at anything.
 */
export function Journey({ story, reports }: { story: Story; reports: ReadonlySet<string> }) {
  const { company, annual, revenue: value } = story;
  const line = story.places.find(({ name }) => name === "revenue")?.passage.line;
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
      <ol className="mt-12 grid grid-cols-1 gap-y-11 lg:mt-20 lg:grid-cols-[minmax(0,1.25fr)_repeat(3,minmax(0,1fr))_minmax(0,1.95fr)]">
        <Step
          title="The filing"
          shown={
            <p className="overflow-hidden mask-[linear-gradient(to_right,#000_78%,transparent)] py-1.5 pl-1 font-serif text-heading whitespace-nowrap text-ink-3">
              {line ? (
                <>
                  {line.start}
                  <span className="under-lens">{line.figure}</span>
                  {line.end}
                </>
              ) : (
                `${annual.form_type} for fiscal ${annual.fiscal_year}`
              )}
            </p>
          }
        >
          {line ? "This row is in" : "This is"} the {annual.form_type} that {name} filed on{" "}
          {formatDate(annual.filing_date)}
          {line && ", in millions"}. <SecLink href={value.source_url}>Open the filing</SecLink>
        </Step>
        <Step
          title="The tag"
          shown={
            <p className="font-mono">
              <span className="block text-lead">{value.value}</span>
              <span className="block text-caption text-ink-3">{value.source_concept}</span>
            </p>
          }
        >
          The same figure in the data that is filed with the report: every digit, and a name from a
          list that all companies use.
        </Step>
        <Step title="The period" shown={<Period value={value} />}>
          {value.period_start
            ? `${formatDate(value.period_start)} to ${formatDate(value.period_end)}. `
            : `As of ${formatDate(value.period_end)}. `}
          {most !== value.fiscal_year &&
            `Most of fiscal ${value.fiscal_year} lies in ${most}, so the days count and not the name of the year.`}
        </Step>
        <Step
          title="Reported or derived"
          shown={
            <p className="pl-1 text-heading font-medium">
              <span className="under-lens">{derived ? "Derived" : "Reported"}</span>
            </p>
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
            <p className="pl-1 text-title font-semibold">
              <span className="under-lens">{formatRounded(value.value, value.unit)}</span>
            </p>
          }
        >
          <div className="mb-5 rounded-panel border border-line bg-bg p-4 text-ink shadow-float">
            <ReceiptBody receipt={receipt} />
          </div>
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
 * a narrow one.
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
    <li className="relative pl-8 lg:pt-10 lg:pr-7 lg:pl-0 lg:last:pr-0">
      {!last && (
        <span
          aria-hidden
          className="absolute top-3 -bottom-13 left-[7px] w-0.5 bg-film/30 lg:inset-x-0 lg:top-[7px] lg:bottom-auto lg:h-0.5 lg:w-auto"
        />
      )}
      {/* The aperture of the mark: open on the way, filled where the number is on the page. */}
      <span
        aria-hidden
        className={cn(
          "absolute top-1 left-0 size-4 rounded-[5px] border-2 border-film lg:top-0",
          last ? "bg-film" : "bg-bg",
        )}
      />
      <h3 className="text-sm font-medium text-ink-2">{title}</h3>
      <div className="mt-2 flex min-h-12 items-center lg:h-16">
        <div className="min-w-0 flex-1">{shown}</div>
      </div>
      <div className="mt-2 max-w-md text-sm text-ink-2">{children}</div>
    </li>
  );
}

/** The period on the calendar, to scale: a fiscal year is seldom a calendar year. */
function Period({ value }: { value: Schemas["MetricValue"] }) {
  const { years, from, to } = yearsOf(value.period_start ?? value.period_end, value.period_end);
  return (
    <div aria-hidden className="max-w-64">
      <div className="relative h-4">
        <span
          className="absolute inset-y-0 min-w-0.5 rounded-[2px] bg-film"
          style={{ left: `${from}%`, width: `${to - from}%` }}
        />
      </div>
      <div className="mt-1.5 flex border-t border-control text-micro text-ink-3 tabular-nums">
        {years.map((year) => (
          <span key={year} className="flex-1 border-l border-control pt-1 pl-1.5 last:border-r">
            {year}
          </span>
        ))}
      </div>
    </div>
  );
}
