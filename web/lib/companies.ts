import { useSyncExternalStore } from "react";

import { browserGet } from "@/lib/api/browser";
import type { Schemas } from "@/lib/api/client";

/**
 * The list of companies in the browser. The sidebar and the search both need it, on every page, so there is
 * one list and one request. The layout cannot ask for it on the server: the image is built without an API.
 */

type State = { companies?: Schemas["CompanyItem"][]; error?: unknown };

/** The API's largest page: more than the universe has. */
const ALL = 200;
const NOTHING: State = {};

let state = NOTHING;
let asking = false;
const listeners = new Set<() => void>();

function change(next: State) {
  state = next;
  for (const listener of listeners) listener();
}

/** Asks for the list, unless it is here or on its way. After a failure it asks again. */
export async function loadCompanies(): Promise<void> {
  if (asking || state.companies) return;
  asking = true;
  if (state.error !== undefined) change(NOTHING);
  try {
    const { companies } = await browserGet("/v1/companies", { query: { limit: ALL } });
    change({ companies });
  } catch (error) {
    change({ error });
  } finally {
    asking = false;
  }
}

function subscribe(listener: () => void) {
  listeners.add(listener);
  return () => void listeners.delete(listener);
}

/** What is known of the list now. `loadCompanies` starts it. */
export const useCompanies = (): State =>
  useSyncExternalStore(
    subscribe,
    () => state,
    () => NOTHING,
  );
