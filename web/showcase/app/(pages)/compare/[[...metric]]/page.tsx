import type { Metadata } from "next";

import { ComparisonFigure } from "@/components/comparison-figure";
import { ALONE, TextLink } from "@/components/text-link";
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
      <h1 className="text-title font-semibold">Compare companies</h1>
      <nav
        aria-label="Metric"
        className="mt-6 mb-10 flex flex-wrap gap-x-5 gap-y-2 border-y border-line py-3 text-sm pointer-coarse:gap-y-6"
      >
        {metrics.map(({ metric, label }, index) =>
          metric === chosen ? (
            <span key={metric} aria-current="page" className="font-medium">
              {label}
            </span>
          ) : (
            <TextLink
              key={metric}
              href={index === 0 ? "/compare" : `/compare/${metric}`}
              className={ALONE}
            >
              {label}
            </TextLink>
          ),
        )}
      </nav>
      <ComparisonFigure
        comparison={comparison}
        slots={assignSlots({}, tickers)}
        reports={reports}
      />
    </>
  );
}
