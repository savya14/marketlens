import { useEffect, useSyncExternalStore } from "react";

import { browserGet } from "@/lib/api/browser";
import type { Schemas } from "@/lib/api/client";

/**
 * All figures of a company in the browser, once for all parts of the page that need them. The app asks its API; the
 * showcase has a file for each company (web/showcase/app/data/). They are asked for when a pointer or the focus comes
 * near, so nothing has to wait for them.
 */
export type Figures = {
  annual: Schemas["MetricSeries"][];
  quarterly: Schemas["MetricSeries"][];
  /** The reports that have a page here, where that is not known otherwise. */
  reports?: Pick<Schemas["FilingItem"], "accession_no">[];
};

type State = { figures?: Figures; error?: unknown };

const NOTHING: State = {};
const states = new Map<string, State>();
const asked = new Set<string>();
const listeners = new Set<() => void>();
let version = 0;

function change(ticker: string, state: State) {
  states.set(ticker, state);
  version++;
  for (const listener of listeners) listener();
}

/** Five years, or the quarters of two, as on the pages (lib/api/server.ts). */
const YEARS = { annual: 5, quarterly: 2 } as const;

async function fromApi(ticker: string): Promise<Figures> {
  const [annual, quarterly] = await Promise.all(
    (["annual", "quarterly"] as const).map((period) =>
      browserGet("/v1/companies/{ticker}/financials", {
        path: { ticker },
        query: { period, years: YEARS[period] },
      }),
    ),
  );
  return { annual: annual?.metrics ?? [], quarterly: quarterly?.metrics ?? [] };
}

async function fromFile(folder: string, ticker: string): Promise<Figures> {
  const response = await fetch(`${folder}/${ticker}.json`);
  if (!response.ok) throw new Error(`${ticker}.json: ${response.status}`);
  return response.json();
}

/** `files` is the folder of the showcase's data files; without it the API is asked. A failure is asked for again. */
export const loadFigures = (tickers: string[], files?: string): Promise<void> => load(tickers, files);

/** The same for a pointer that comes near: it does not ask again for what failed, or the message would go away from under it. */
export const prepareFigures = (tickers: string[], files?: string): Promise<void> =>
  load(
    tickers.filter((ticker) => states.get(ticker)?.error === undefined),
    files,
  );

async function load(tickers: string[], files?: string): Promise<void> {
  await Promise.all(
    tickers
      .filter((ticker) => !asked.has(ticker) && states.get(ticker)?.figures === undefined)
      .map(async (ticker) => {
        asked.add(ticker);
        if (states.get(ticker)?.error !== undefined) change(ticker, NOTHING);
        try {
          change(ticker, { figures: await (files === undefined ? fromApi(ticker) : fromFile(files, ticker)) });
        } catch (error) {
          change(ticker, { error });
        } finally {
          asked.delete(ticker);
        }
      }),
  );
}

function subscribe(listener: () => void) {
  listeners.add(listener);
  return () => void listeners.delete(listener);
}

/** What is known of these companies now; asks for what is missing. */
export function useFigures(tickers: string[], files?: string): Map<string, State> {
  useSyncExternalStore(
    subscribe,
    () => version,
    () => 0,
  );
  const wanted = tickers.join(",");
  useEffect(() => {
    if (wanted !== "") void loadFigures(wanted.split(","), files);
  }, [wanted, files]);
  return new Map(tickers.map((ticker) => [ticker, states.get(ticker) ?? NOTHING]));
}
