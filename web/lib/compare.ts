import type { Period } from "@/lib/api/server";

/** The API's limit (FR-4.3). */
export const MAX_COMPARED = 5;
const DEFAULT_METRIC = "revenue";

export type Comparison = { tickers: string[]; metric: string; period: Period };

/**
 * The comparison a URL asks for. Whatever is not a known ticker or metric is dropped, so an edited
 * or old link still shows something, and the API is never asked for what it would refuse.
 */
export function readComparison(
  params: URLSearchParams,
  known: { tickers: string[]; metrics: string[] },
): Comparison {
  const asked = (params.get("tickers") ?? "").split(",").map((part) => part.trim().toUpperCase());
  const metric = params.get("metric") ?? "";
  return {
    tickers: [...new Set(asked)]
      .filter((ticker) => known.tickers.includes(ticker))
      .slice(0, MAX_COMPARED),
    metric: known.metrics.includes(metric) ? metric : DEFAULT_METRIC,
    period: params.get("period") === "quarterly" ? "quarterly" : "annual",
  };
}

/** The page's address for a comparison; what is at its default is left out. */
export function comparisonUrl({ tickers, metric, period }: Comparison): string {
  const params: string[] = [];
  if (tickers.length > 0) params.push(`tickers=${tickers.map(encodeURIComponent).join(",")}`);
  if (metric !== DEFAULT_METRIC) params.push(`metric=${encodeURIComponent(metric)}`);
  if (period !== "annual") params.push(`period=${period}`);
  return params.length > 0 ? `/compare?${params.join("&")}` : "/compare";
}
