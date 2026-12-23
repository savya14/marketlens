import type { Metadata } from "next";
import Link from "next/link";

import { ComparisonFigure } from "@/components/comparison-figure";
import { PageHead } from "@/components/page-head";
import { buttonStyle } from "@/components/ui/button";
import { apiGet, YEARS } from "@/lib/api/server";
import { assignSlots } from "@/lib/compare";

import { allReports, comparisonChoices } from "../../../../lib/demo";

/** The first metric is at /compare itself, which the header links to; the others are below it. */
type Props = { params: Promise<{ metric?: string[] }> };

export async function generateMetadata({ params }: Props): Promise<Metadata> {
  const { tickers, metrics } = await comparisonChoices();
  const chosen = (await params).metric?.[0];
  const { label } = metrics.find(({ metric }) => metric === chosen) ?? metrics[0] ?? { label: "" };
  return {
    title: `${label} of ${tickers.join(", ")}`,
    description: `The same figure of ${tickers.length} companies side by side, each with the filing it came from.`,
  };
}

export const dynamicParams = false;

export async function generateStaticParams() {
  const { metrics } = await comparisonChoices();
  return metrics.map(({ metric }, index) => ({ metric: index === 0 ? [] : [metric] }));
}

export default async function ComparePage({ params }: Props) {
  const { tickers, metrics } = await comparisonChoices();
  const chosen = (await params).metric?.[0] ?? metrics[0]?.metric ?? "";
  const comparison = await apiGet("/v1/financials/compare", {
    query: { tickers: tickers.join(","), metric: chosen, period: "annual", years: YEARS.annual },
  });
  const reports = new Set((await allReports()).map(({ accession_no }) => accession_no));
  return (
    <>
      <PageHead title="Compare companies">
        One figure of {tickers.length} companies over the years. Every value links to its filing.
      </PageHead>
      {/* On a phone the choices are one row to swipe, which begins at the chosen one where the browser can. */}
      <nav
        aria-label="Metric"
        className="relative -mx-(--gutter) mb-4 flex gap-2 scroll-px-(--gutter) overflow-x-auto px-(--gutter) py-1 [scrollbar-width:none] @4xl/main:mx-0 @4xl/main:flex-wrap @4xl/main:px-0"
      >
        {metrics.map(({ metric, label }, index) => (
          <Link
            key={metric}
            href={index === 0 ? "/compare" : `/compare/${metric}`}
            prefetch={false}
            aria-current={metric === chosen ? "page" : undefined}
            className={buttonStyle(
              { variant: "soft" },
              "shrink-0 rounded-full aria-[current]:border-film aria-[current]:bg-film-soft aria-[current]:text-film aria-[current]:[scroll-initial-target:nearest]",
            )}
          >
            {label}
          </Link>
        ))}
      </nav>
      <ComparisonFigure
        comparison={comparison}
        slots={assignSlots({}, tickers)}
        reports={reports}
      />
    </>
  );
}
