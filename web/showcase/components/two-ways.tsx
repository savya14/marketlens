import type { ReactNode } from "react";

import { ComparisonChart } from "@/components/comparison-chart";
import { OpeningSentence } from "@/components/company-header";
import { PeriodChart } from "@/components/period-chart";
import { assignSlots } from "@/lib/compare";
import { columnsOf } from "@/lib/periods";

import { comparisonOf, type Story } from "../lib/story";
import { LinkButton } from "./result-card";
import { Section, SectionHead } from "./section";

/** Where to go from here: the page of a company, and all of them side by side. Both are the real thing. */
export async function TwoWays({
  story: { company, metrics },
  reports,
}: {
  story: Story;
  reports: ReadonlySet<string>;
}) {
  const compared = await comparisonOf("net_income");
  const cash = metrics.find(({ metric }) => metric === "operating_cash_flow");
  return (
    <Section id="two-ways" tall="[--tall:1325px] sm:[--tall:1260px] lg:[--tall:895px]">
      <SectionHead id="two-ways" lines={["Two ways in"]}>
        Look at one company, or at several of them side by side. Every value here has its receipt too.
      </SectionHead>
      <div className="mt-11 grid gap-3.5 lg:mt-13 lg:grid-cols-2">
        <Way
          title={company.name ?? company.ticker}
          about={cash && `${cash.label}, fiscal years`}
          link={{ href: `/companies/${company.ticker}`, text: "Open the company" }}
        >
          <OpeningSentence company={company} metrics={metrics} reports={reports} />
          {cash && (
            <div className="mt-auto">
              <PeriodChart
                label={cash.label}
                values={cash.values}
                columns={columnsOf([cash.values])}
                reports={reports}
                className="h-44 xl:h-56"
              />
            </div>
          )}
        </Way>
        {compared && (
          <Way
            title={`${compared.tickers.length} companies`}
            about={`${compared.comparison.label}. Fiscal years end on different days, so the same year is not the same twelve months.`}
            link={{ href: compared.href, text: "Compare them" }}
          >
            <div className="-mx-2 my-auto sm:-mx-3">
              <ComparisonChart
                comparison={compared.comparison}
                slots={assignSlots({}, compared.tickers)}
                reports={reports}
              />
            </div>
          </Way>
        )}
      </div>
    </Section>
  );
}

function Way({
  title,
  about,
  link,
  children,
}: {
  title: string;
  about?: string;
  link: { href: string; text: string };
  children: ReactNode;
}) {
  return (
    <article className="flex min-w-0 flex-col rounded-window border border-line bg-card [--bg:var(--card)]">
      <div className="flex flex-1 flex-col gap-8 p-5 sm:p-7">{children}</div>
      <footer className="flex flex-wrap items-end justify-between gap-x-8 gap-y-4 border-t border-line p-5 sm:px-7">
        <div className="min-w-0 flex-1 basis-56">
          <h3 className="font-display text-title">{title}</h3>
          {about && <p className="mt-1 text-caption text-ink-2">{about}</p>}
        </div>
        <LinkButton href={link.href}>{link.text}</LinkButton>
      </footer>
    </article>
  );
}
