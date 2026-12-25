import { notFound } from "next/navigation";
import { cache } from "react";

import { type Elsewhere, metricsWithValues } from "@/lib/company";
import { DEFAULT_METRIC, MAX_COMPARED } from "@/lib/compare";
import { newestOf } from "@/lib/periods";

import { ApiError, type Body, type PublicPath, readAnswer, type Request, requestPath } from "./client";

/**
 * Calls from the web server. They all count in one rate-limit bucket, so only URLs from a fixed set
 * are asked for here; what a visitor's input decides is fetched by the browser (spec web-pages.md 2).
 */

/** How long a fetched answer is reused, in seconds: the API's own `Cache-Control`. */
export const FIVE_MINUTES = 300;
export const ONE_DAY = 86_400;
const TIMEOUT_MS = 10_000;

/** The API's largest page: more than the universe's companies, or one company's filings. */
export const LARGEST_PAGE = 200;
/** What the viewer's page has before anything else is loaded. */
export const FIRST_WINDOW = 20_000;

/** The API's address as this server sees it. Read when called, so one image runs anywhere. */
function apiBaseUrl(): string {
  return process.env.API_BASE_URL ?? "http://localhost:8000";
}

/** GET a public route from a server component: the typed body, or an `ApiError`. */
export async function apiGet<P extends PublicPath>(
  route: P,
  request: Request<P>,
  revalidate: number = FIVE_MINUTES,
): Promise<Body<P>> {
  const response = await fetch(new URL(requestPath(route, request), apiBaseUrl()), {
    headers: { Accept: "application/json" },
    next: { revalidate },
    signal: AbortSignal.timeout(TIMEOUT_MS),
  });
  return readAnswer<P>(response);
}

/** The answer, or the not-found page when the API says 404. */
export async function orNotFound<T>(answer: Promise<T>): Promise<T> {
  try {
    return await answer;
  } catch (error) {
    if (error instanceof ApiError && error.status === 404) notFound();
    throw error;
  }
}

// `cache`: a page and its metadata ask for the same thing, and one request is enough.

export const getCompanies = cache(async () => {
  const { companies } = await apiGet("/v1/companies", { query: { limit: LARGEST_PAGE } });
  return companies;
});

/**
 * The ticker of the universe that a URL means, in any case, or the not-found page. Looked up in the
 * list, which is cached: an invented ticker costs no request, and one company has one spelling.
 */
export async function knownTicker(ticker: string): Promise<string> {
  const wanted = ticker.toUpperCase();
  const companies = await getCompanies();
  return companies.find((company) => company.ticker === wanted)?.ticker ?? notFound();
}

/**
 * The newest annual revenue of every company, for the first page. The API compares five at a time, so these are ten
 * addresses, always the same. When one of them fails there are no revenues at all: a dash would say that a company
 * has none.
 */
export const getRevenues = cache(async () => {
  const tickers = (await getCompanies()).map(({ ticker }) => ticker);
  const groups = Array.from({ length: Math.ceil(tickers.length / MAX_COMPARED) }, (_, at) =>
    tickers.slice(at * MAX_COMPARED, (at + 1) * MAX_COMPARED),
  );
  try {
    const answers = await Promise.all(
      groups.map((group) =>
        apiGet("/v1/financials/compare", {
          query: { tickers: group.join(","), metric: DEFAULT_METRIC, period: "annual", years: 1 },
        }),
      ),
    );
    const newest = answers
      .flatMap(({ series }) => series)
      .flatMap(({ ticker, values }) => {
        const value = newestOf(values);
        return value ? [[ticker, value] as const] : [];
      });
    return Object.fromEntries(newest);
  } catch {
    return undefined;
  }
});

export const getFiling = cache((accession: string) => {
  if (!/^\d{10}-\d{2}-\d{6}$/.test(accession)) notFound();
  return orNotFound(apiGet("/v1/filings/{accession}", { path: { accession } }));
});

export type Period = "annual" | "quarterly";
/** Five fiscal years, or the quarters of two: what fits a table. */
export const YEARS: Record<Period, number> = { annual: 5, quarterly: 2 };

/** More fiscal years than any company has here. */
const ALL_YEARS = 10;

/** Which metrics a company has in its other periods, or in older years of any period: an empty row of its table says so. */
export const getElsewhere = cache(async (ticker: string, period: Period): Promise<Elsewhere> => {
  const all = (each: Period) =>
    apiGet("/v1/companies/{ticker}/financials", { path: { ticker }, query: { period: each, years: ALL_YEARS } });
  const [other, ...older] = await Promise.all([
    getFinancials(ticker, period === "annual" ? "quarterly" : "annual"),
    all("annual"),
    all("quarterly"),
  ]);
  return {
    other: metricsWithValues(other.metrics),
    older: [...new Set(metricsWithValues(older.flatMap(({ metrics }) => metrics)))],
  };
});

export const getFinancials = cache((ticker: string, period: Period) =>
  apiGet("/v1/companies/{ticker}/financials", {
    path: { ticker },
    query: { period, years: YEARS[period] },
  }),
);
