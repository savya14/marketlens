import type { ReactNode } from "react";

import { ComparisonChart } from "@/components/comparison-chart";
import { ALONE, TextLink } from "@/components/text-link";
import { assignSlots } from "@/lib/compare";
import { formatCount } from "@/lib/format";
import { linesOf } from "@/lib/lines";
import { cn } from "@/lib/utils";

import { comparisonOf, type Story } from "../lib/story";
import { Section } from "./section";

/** The two other things to do here: read a report, and put companies side by side. */
export async function ReadAndCompare({
  story: { company, annual, excerpt },
  reports,
}: {
  story: Story;
  reports: ReadonlySet<string>;
}) {
  const compared = await comparisonOf("net_income");
  const kinds = linesOf(excerpt?.lines ?? []);
  return (
    <Section
      id="read-and-compare"
      title="Read the report. Compare the companies."
      className="border-t border-line"
    >
      <div className="mt-14 grid gap-x-12 gap-y-16 lg:mt-20 lg:grid-cols-2">
        {annual && excerpt && (
          <Plate
            caption={`From the risk factors of ${company.name ?? company.ticker}, ${annual.form_type} for fiscal ${annual.fiscal_year}. All ${formatCount(excerpt.characters)} characters are here to read.`}
            action={
              <TextLink href={excerpt.href} className={ALONE}>
                Read the whole section
              </TextLink>
            }
            className="h-110"
          >
            {/* The frame cuts the text off, and a shade says that it goes on. */}
            <div className="h-full space-y-4 overflow-hidden px-5 pt-5 font-serif text-filing mask-[linear-gradient(#000_70%,transparent_97%)] sm:px-8 sm:pt-7">
              {excerpt.lines.map((line, at) => (
                <p key={at} className={cn(kinds[at] === "title" && "font-semibold")}>
                  {line}
                </p>
              ))}
            </div>
          </Plate>
        )}
        {compared && (
          <Plate
            caption={`${compared.comparison.label} of ${compared.tickers.length} companies. Fiscal years end on different days, so the same year is not the same twelve months.`}
            action={
              <TextLink href={compared.href} className={ALONE}>
                Compare them
              </TextLink>
            }
            className="lg:h-110"
          >
            <div className="flex h-full flex-col justify-center py-6 pr-2 pl-2 sm:pr-6 sm:pl-4">
              <ComparisonChart
                comparison={compared.comparison}
                slots={assignSlots({}, compared.tickers)}
                reports={reports}
              />
            </div>
          </Plate>
        )}
      </div>
    </Section>
  );
}

/** A framed part of the product with a line about it below. */
function Plate({
  caption,
  action,
  className,
  children,
}: {
  caption: string;
  action: ReactNode;
  className: string;
  children: ReactNode;
}) {
  return (
    <figure className="min-w-0">
      <div className={cn("overflow-hidden rounded-panel border border-line bg-bg", className)}>
        {children}
      </div>
      <figcaption className="mt-4 text-caption text-ink-2">
        {caption} <span className="font-medium whitespace-nowrap">{action}</span>
      </figcaption>
    </figure>
  );
}
