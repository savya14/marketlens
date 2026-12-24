import { getCompanies, getFinancials } from "@/lib/api/server";
import { type Comparison, DEFAULT_METRIC, firstCompared } from "@/lib/compare";
import type { Figures } from "@/lib/figures";

/** What a comparison begins with, and the figures of these companies; the browser loads those of the others. */
export async function comparedAtFirst(
  metrics: string[],
): Promise<{ start: Comparison; figures: Record<string, Figures> }> {
  const tickers = firstCompared(await getCompanies());
  const figures = await Promise.all(
    tickers.map(async (ticker): Promise<[string, Figures]> => {
      const { metrics: annual } = await getFinancials(ticker, "annual");
      const shown = annual.filter(({ metric }) => metrics.includes(metric));
      return [ticker, { annual: shown, quarterly: [] }];
    }),
  );
  return {
    start: { tickers, metric: DEFAULT_METRIC, period: "annual" },
    figures: Object.fromEntries(figures),
  };
}

/** The first metric is at /compare itself, which the header links to; the others are below it. */
export const comparisonLinks = (metrics: string[]) =>
  metrics.map((metric) => ({
    metric,
    href: metric === DEFAULT_METRIC ? "/compare" : `/compare/${metric}`,
  }));
