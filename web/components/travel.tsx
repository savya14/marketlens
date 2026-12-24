"use client"; // Clicks, the history and the address are the browser's.

import { usePathname, useRouter, useSearchParams } from "next/navigation";
import { useEffect, useLayoutEffect } from "react";

import { followClicks } from "@/lib/motion";
import { arrived, BACK_SCRIPT, clickThrough, destination, followHistory, followPlace, growFrom, leavingFor, linkOf, ours } from "@/lib/travel";

/** In <head>: see BACK_SCRIPT. */
export function BackScript() {
  return <script dangerouslySetInnerHTML={{ __html: BACK_SCRIPT }} />;
}

/** For a way to a page that is no link, such as a search. */
export function useGo(): (path: string) => void {
  const router = useRouter();
  return (path) => {
    leavingFor(path);
    router.push(path);
  };
}

/** The pointer rests on a link this long before its page is fetched: on the way over a list it does not. */
const RESTS = 40;

/**
 * Once for each site, in its layout and in Suspense. `prepares` says when a page is fetched: when the pointer or the
 * focus comes near its link, or, where a server has to work for it, when the link is pressed. `hasWindow`: the first
 * page has a window that the others grow out of.
 */
export function Travel({
  base = "",
  prepares,
  hasWindow = false,
}: {
  base?: string;
  prepares: "near" | "pressed";
  hasWindow?: boolean;
}) {
  const router = useRouter();
  const address = `${usePathname()}?${useSearchParams().toString()}`;

  useLayoutEffect(arrived, [address]);

  useEffect(() => {
    const end = new AbortController();
    const { signal } = end;
    if (hasWindow) growFrom(base, signal);
    clickThrough(signal);
    followClicks(signal);
    followHistory(signal);

    let rest: ReturnType<typeof setTimeout>;
    const prepare = ({ target }: Event) => {
      const link = linkOf(target);
      const url = link && ours(link, base);
      if (url) router.prefetch(url.href);
    };
    document.addEventListener("pointerdown", prepare, { signal, passive: true });
    if (prepares === "near") {
      document.addEventListener("focusin", prepare, { signal });
      document.addEventListener(
        "pointerover",
        (event) => {
          clearTimeout(rest);
          rest = setTimeout(() => prepare(event), RESTS);
        },
        { signal, passive: true },
      );
    }
    document.addEventListener(
      "click",
      (event) => {
        const url = destination(event, base);
        if (url) leavingFor(url.pathname, event.target as Element);
        else followPlace(event);
      },
      { signal, capture: true },
    );
    return () => end.abort();
  }, [router, base, prepares, hasWindow]);

  return <div aria-hidden className="waiting-line" />;
}
