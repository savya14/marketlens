import type { Schemas } from "@/lib/api/client";
import type { Period } from "@/lib/api/server";
import { inSectors } from "@/lib/search";

/** The API's limit (FR-4.3). */
export const MAX_COMPARED = 5;
/** Every company has it, and most people look at it first. */
export const DEFAULT_METRIC = "revenue";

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

/** The colours of a chart with several companies (globals.css, `--series-*`). */
export type Slots = Record<string, number>;

/**
 * Which colour each company has. One that stays keeps its own when another is removed, so a line never
 * changes its colour under the reader's eyes; a new one gets the first that is free.
 */
export function assignSlots(before: Slots, tickers: string[]): Slots {
  const slots: Slots = {};
  for (const ticker of tickers) {
    const slot = before[ticker];
    if (slot !== undefined && slot < MAX_COMPARED) slots[ticker] = slot;
  }
  for (const ticker of tickers) {
    if (slots[ticker] !== undefined) continue;
    const taken = new Set(Object.values(slots));
    slots[ticker] = [0, 1, 2, 3, 4].find((slot) => !taken.has(slot)) ?? 0;
  }
  return slots;
}

/** Below this share of the largest value, a line lies on the axis and its changes cannot be seen. */
const FLAT = 0.1;

/** Whether one of the companies is so much smaller than another that one scale hides it. */
export function differMuch(series: Schemas["CompanySeries"][]): boolean {
  const sizes = series
    .filter(({ values }) => values.length > 0)
    .map(({ values }) => Math.max(...values.map(({ value }) => Math.abs(Number(value)))));
  return sizes.length > 1 && Math.min(...sizes) < FLAT * Math.max(...sizes);
}

/** Companies to begin with: those of a sector, as many as fit, for each sector that has two or more. */
export function bySector(
  companies: Pick<Schemas["CompanyItem"], "ticker" | "sector">[],
): { sector: string; tickers: string[] }[] {
  return inSectors(companies).flatMap(({ sector, companies: members }) =>
    sector === null || members.length < 2
      ? []
      : [{ sector, tickers: members.slice(0, MAX_COMPARED).map(({ ticker }) => ticker) }],
  );
}
