"use client"; // The address is the browser's.

import { useSearchParams } from "next/navigation";
import { useEffect, useLayoutEffect, useRef, useState, useSyncExternalStore } from "react";

import { queryWith } from "@/lib/query";

/**
 * What stands behind the "?" of the address, for parts of a page that the visitor chooses: a metric, companies, a
 * sector. The pages are finished files, so the server never knows it; the first render has none, and the browser's
 * comes right after.
 */
const CHANGED = "marketlens:address";

function subscribe(listener: () => void) {
  window.addEventListener("popstate", listener);
  window.addEventListener(CHANGED, listener);
  return () => {
    window.removeEventListener("popstate", listener);
    window.removeEventListener(CHANGED, listener);
  };
}

/** `known` is what the server knows of the address, if it does. */
export function useQuery(known = ""): URLSearchParams {
  const query = useSyncExternalStore(
    subscribe,
    () => window.location.search,
    () => known,
  );
  // On the way from another page the address changes with the new content, a moment after it was drawn the first time.
  const [, look] = useState(0);
  // eslint-disable-next-line react-hooks/set-state-in-effect -- one more look, before anything is painted
  useLayoutEffect(() => look(1), []);
  return new URLSearchParams(query);
}

/** The last part of the path, such as a metric at /compare/net_income/. */
export const useLastPart = (known: string): string =>
  useSyncExternalStore(
    subscribe,
    () => window.location.pathname.split("/").filter(Boolean).at(-1) ?? "",
    () => known,
  );

/** Tells the parts of a page that a link changed what is behind the "?" of its address. In a layout, in Suspense. */
export function AddressWatcher(): null {
  const query = useSearchParams().toString();
  useLayoutEffect(() => void window.dispatchEvent(new Event(CHANGED)), [query]);
  return null;
}

/** Another choice on the same page: the address says it, the page stays where it is, and Back leaves the page. */
export function setAddress(url: string): void {
  window.history.replaceState(null, "", url);
  window.dispatchEvent(new Event(CHANGED));
}

const inFragment = () => new URLSearchParams(window.location.hash.slice(1)).get("q") ?? "";

/**
 * What somebody types into a search of a list, kept behind the "#" of the address: so the view can be shared, and no
 * browser ever sends that part to a server. It is written when the typing pauses, and at the latest before a click has
 * its effect: Next drops a page change that has begun when the address of the old page changes after it.
 */
export function useTypedText(): [text: string, type: (text: string) => void] {
  const [text, setText] = useState("");
  const timer = useRef<ReturnType<typeof setTimeout>>(undefined);
  const unwritten = useRef<string>(undefined);
  function write() {
    clearTimeout(timer.current);
    if (unwritten.current === undefined) return;
    const typed = unwritten.current.trim();
    unwritten.current = undefined;
    const { pathname, search } = window.location;
    setAddress(pathname + search + (typed === "" ? "" : `#q=${encodeURIComponent(typed)}`));
  }
  useEffect(() => {
    const read = () => setText(inFragment());
    if (inFragment() !== "") read();
    window.addEventListener("hashchange", read);
    window.addEventListener("click", write, { capture: true });
    return () => {
      window.removeEventListener("hashchange", read);
      window.removeEventListener("click", write, { capture: true });
      clearTimeout(timer.current);
    };
  }, []);
  return [
    text,
    (next) => {
      setText(next);
      unwritten.current = next;
      clearTimeout(timer.current);
      timer.current = setTimeout(write, 300);
    },
  ];
}

export function setQuery(changes: Record<string, string | undefined>): void {
  const { pathname, search, hash } = window.location;
  setAddress(pathname + queryWith(search, changes) + hash);
}
