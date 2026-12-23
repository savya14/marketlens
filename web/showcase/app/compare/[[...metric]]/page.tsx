import type { Metadata } from "next";

import { ComparisonTable } from "@/components/comparison-table";
import { TextLink } from "@/components/text-link";
import { apiGet, YEARS } from "@/lib/api/server";

import { comparisonChoices } from "../../../lib/demo";

/** The first metric is at /compare itself, which the header links to; the others are below it. */
type Props = { params: Promise<{ metric?: string[] }> };

export const metadata: Metadata = { title: "Compare companies" };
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
  return (
    <>
      <h1 className="text-2xl font-semibold">Compare companies</h1>
      <p className="mt-2 mb-6 text-muted-foreground">
        One metric, {tickers.length} companies. Fiscal years end on different days, so each value
        shows when its period ended.
      </p>
      <nav aria-label="Metric" className="mb-8 flex flex-wrap gap-x-4 gap-y-2 text-sm">
        {metrics.map(({ metric, label }, index) =>
          metric === chosen ? (
            <span key={metric} aria-current="page" className="font-semibold">
              {label}
            </span>
          ) : (
            <TextLink key={metric} href={index === 0 ? "/compare" : `/compare/${metric}`}>
              {label}
            </TextLink>
          ),
        )}
      </nav>
      <ComparisonTable comparison={comparison} />
    </>
  );
}
