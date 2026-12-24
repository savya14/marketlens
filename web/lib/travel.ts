import { wantsStillness } from "@/lib/motion";

/**
 * The way from page to page. React animates it (components/page.tsx): the old content leaves, the new one arrives, and
 * what has a name of its own in globals.css moves. This file does what React does not: it lets the name of a company
 * travel with the click, shows a line when a page takes long, and lets Back be animated too.
 */
const NAME = "page-name";
/** A wait that is shorter is not worth a sign. */
const PATIENCE = 150;
const PLACES_KEY = "marketlens-places";

/** The part of an address that makes it another page. */
const pageOf = ({ pathname, search }: { pathname: string; search: string }) => pathname.replace(/\/$/, "") + search;

/** The link that something is part of. One with `data-stays` changes this page in place, in its own way. */
export const linkOf = (target: EventTarget | null) =>
  target instanceof Element ? target.closest<HTMLAnchorElement>("a[href]:not([data-stays])") : null;

/** The page of ours that a click leads to, if it leads to another one in this tab. `base` is where the site begins. */
export function destination(event: MouseEvent, base: string): URL | null {
  const link = linkOf(event.target);
  if (!link || event.button !== 0 || event.metaKey || event.ctrlKey || event.shiftKey || event.altKey) return null;
  return ours(link, base);
}

/** The address of a link to one of our pages, and not to a place on this one. */
export function ours(
  { href, target, download }: Pick<HTMLAnchorElement, "href" | "target" | "download">,
  base: string,
  here: Pick<Location, "origin" | "pathname" | "search"> = window.location,
): URL | null {
  if (target !== "" || download !== "") return null;
  const url = new URL(href);
  if (url.origin !== here.origin || !`${url.pathname}/`.startsWith(`${base}/`)) return null;
  return pageOf(url) === pageOf(here) ? null : url;
}

/** The address of a link to a place on this page, such as #install. */
export function placeOn(
  { href, target }: Pick<HTMLAnchorElement, "href" | "target">,
  here: Pick<Location, "origin" | "pathname" | "search"> = window.location,
): URL | null {
  const url = new URL(href);
  return target === "" && url.hash.length > 1 && url.origin === here.origin && pageOf(url) === pageOf(here) ? url : null;
}

/** Further than this many windows the page would rush past and nobody could follow it. */
const NEAR = 1.5;

/**
 * Goes `distance` pixels along this page. To a near place the page glides. A far one comes like another page: what is
 * here leaves, what is there arrives.
 */
function moveBy(distance: number, move: (behavior: ScrollBehavior) => void): void {
  if (wantsStillness()) return move("instant");
  if (Math.abs(distance) <= NEAR * window.innerHeight) return move("smooth");
  if (!("startViewTransition" in document)) return move("instant");
  finishTransitions();
  note("before");
  const transition = document.startViewTransition(() => {
    move("instant");
    note("after");
  });
  transition.ready.catch(() => undefined); // another click was quicker
}

/** A click on a link to a place on this page, which gets the address too. */
export function followPlace(event: MouseEvent): void {
  const link = linkOf(event.target);
  if (!link || event.button !== 0 || event.metaKey || event.ctrlKey || event.shiftKey || event.altKey) return;
  const url = placeOn(link);
  const place = url && document.getElementById(decodeURIComponent(url.hash.slice(1)));
  if (!place) return;
  event.preventDefault();
  if (url.hash !== window.location.hash) window.history.pushState(null, "", url.href);
  moveBy(place.getBoundingClientRect().top, (behavior) => place.scrollIntoView({ block: "start", behavior }));
}

/**
 * For globals.css: which of the two pages is shown, and whether the bar can be seen. On the start page it scrolls
 * away, and then it must not fly in or out.
 */
function note(page: "before" | "after"): void {
  const bar = document.querySelector(".site-bar")?.getBoundingClientRect();
  document.documentElement.toggleAttribute("data-bar-away", !bar || bar.bottom <= 0);
  document.documentElement.toggleAttribute("data-turned", page === "after");
}

/** Whether all of it can be seen, in one piece: a name on two lines cannot fly. */
function isSeen(element: Element): boolean {
  const pieces = element.getClientRects();
  const [box] = pieces;
  return pieces.length === 1 && box!.width > 0 && box!.top >= 0 && box!.bottom <= window.innerHeight;
}

/**
 * Runs before everything else in the page. The events of a window reach its listeners in the order in which they were
 * added, and `followHistory` must hear of Back before Next.js does.
 */
export const BACK_SCRIPT = `addEventListener("popstate",function(e){window.marketlensBack&&window.marketlensBack(e)})`;

let named: HTMLElement[] = [];

function call(element: Element | null | undefined, name: string): void {
  if (!(element instanceof HTMLElement) || !isSeen(element)) return;
  // One name for one element: the title of this page gives it away.
  for (const other of document.querySelectorAll<HTMLElement>(`.${name}`)) lend(other, "none");
  lend(element, name);
}

function lend(element: HTMLElement, name: string): void {
  element.style.viewTransitionName = name;
  named.push(element);
}

function takeNamesBack(): void {
  for (const element of named) element.style.viewTransitionName = "";
  named = [];
}

/** The company of a page, such as NVDA for /companies/NVDA/financials. */
export const companyOf = (path: string): string | undefined => /\/companies\/([^/]+)/.exec(path)?.[1];

/** The company in the title of this page. */
const titleOf = () => document.querySelector<HTMLElement>(`.${NAME}`)?.dataset.of;

/** Its name in this part of the page, where it can be seen. */
const nameIn = (within: ParentNode | null | undefined, ticker: string) =>
  [...(within?.querySelectorAll(`[data-name="${CSS.escape(ticker)}"]`) ?? [])].find(isSeen);

let line: ReturnType<typeof setTimeout> | undefined;
/** On the way back: the position on the page that comes, and the company whose page is left. */
let back: { y: number; ticker?: string } | undefined;

/** The name of this company is in the title of the other page: it flies there, or comes from there. */
function join(ticker: string, from?: Element | null): void {
  const name = nameIn(from?.closest("a, tr, [role=row]"), ticker) ?? nameIn(document.getElementById("content"), ticker);
  if (name) call(name, NAME);
}

/** A page was asked for, with a click on `from` if there was one. */
export function leavingFor(path: string, from?: Element | null): void {
  back = undefined;
  finishTransitions();
  takeNamesBack();
  note("before");
  const ticker = companyOf(path);
  if (ticker && ticker !== titleOf()) join(ticker, from);
  clearTimeout(line);
  line = setTimeout(() => (document.documentElement.dataset.waits = ""), PATIENCE);
}

/** The transition that runs now. Not every browser tells of it. */
const running = () => (document as { activeViewTransition?: ViewTransition | null }).activeViewTransition;

const CONTROLS = "a, button, input, select, label, summary, [role=option]";

/**
 * While a page changes, the browser gives no click to anything that has a picture in the change: it lands on the page
 * around it. So a press ends the change, and its click is handed to what lies under the pointer.
 */
export function clickThrough(signal: AbortSignal): void {
  let pressed: ViewTransition | null | undefined;
  const options = { signal, capture: true };
  window.addEventListener(
    "pointerdown",
    () => {
      pressed = running();
      if (!pressed) return;
      finishTransitions();
      // Its pictures may not be there yet. Skipping it would be simpler, but React takes that for an error.
      pressed.ready.then(finishTransitions, () => {});
    },
    options,
  );
  window.addEventListener(
    "click",
    (event) => {
      const change = pressed;
      pressed = undefined;
      const { target, clientX, clientY, metaKey, ctrlKey, shiftKey, altKey } = event;
      if (!change || !event.isTrusted || !(target instanceof Element) || target.closest(CONTROLS)) return;
      event.stopImmediatePropagation();
      event.preventDefault();
      const same = { bubbles: true, cancelable: true, view: window, clientX, clientY, metaKey, ctrlKey, shiftKey, altKey };
      void change.finished.then(() =>
        document.elementFromPoint(clientX, clientY)?.dispatchEvent(new MouseEvent("click", same)),
      );
    },
    options,
  );
}

/** What still moves is at its end at once, so that the next page never waits for it. */
export function finishTransitions(): void {
  for (const animation of document.getAnimations()) {
    const { effect } = animation;
    if (effect instanceof KeyframeEffect && effect.pseudoElement?.startsWith("::view-transition")) animation.finish();
  }
}

/** Where the visitor was on each page of this tab, by the key of its entry in the history. */
let places: Record<string, number> = {};

/** Another page is there, and nothing of it has been painted yet. */
export function arrived(): void {
  clearTimeout(line);
  delete document.documentElement.dataset.waits;
  takeNamesBack();
  if (!back) return note("after");
  const { y, ticker } = back;
  back = undefined;
  window.scrollTo({ top: y, behavior: "instant" });
  note("after");
  // Not to a page of the same company, which has the name in its title.
  if (ticker && document.querySelector(`.${NAME}`) === null) join(ticker);
  // They are lent until the name has arrived, or until the next page is asked for.
  const lent = named;
  void running()?.finished.finally(() => named === lent && takeNamesBack());
}

type Changed = Event & { navigationType: "push" | "replace" | "traverse"; from: { key: string } };
type BackWindow = Window & { marketlensBack?: (event: PopStateEvent) => void };
type History = EventTarget & { currentEntry: { key: string } | null };

/**
 * React changes the page at once and without a transition while the browser tells of Back, so that the browser can
 * restore the scroll position. So the event is stopped and told again from here, a moment later: then it is a change
 * like any other, and the position is restored here before anything is painted. Browsers that cannot do both go back
 * as they always did.
 */
export function followHistory(signal: AbortSignal): void {
  const history = (window as { navigation?: History }).navigation;
  if (!history || !("startViewTransition" in document) || wantsStillness()) return;
  try {
    places = JSON.parse(sessionStorage.getItem(PLACES_KEY) ?? "{}");
  } catch {
    // Nothing is stored: only the pages seen from now on are known.
  }
  let here = pageOf(window.location);
  const take = () => (window.history.scrollRestoration = "manual");
  // The browser restores the position of a page that is loaded as a whole, and until then that is its work.
  if (document.readyState === "complete") take();
  else window.addEventListener("load", () => setTimeout(take), { once: true, signal });
  window.addEventListener("pageshow", ({ persisted }) => persisted && take(), { signal });
  window.addEventListener(
    "pagehide",
    () => {
      window.history.scrollRestoration = "auto";
      if (history.currentEntry) places[history.currentEntry.key] = window.scrollY;
      try {
        sessionStorage.setItem(PLACES_KEY, JSON.stringify(places));
      } catch {
        // Storage is closed or full: Back then begins at the top of a page.
      }
    },
    { signal },
  );
  history.addEventListener(
    "currententrychange",
    (event) => {
      const { navigationType, from } = event as Changed;
      // The same entry gets another address: on the way back, before the position is restored.
      if (navigationType !== "replace") places[from.key] = window.scrollY;
      // After it, because the address of a click changes with this event.
      if (navigationType !== "traverse") queueMicrotask(() => (here = pageOf(window.location)));
    },
    { signal },
  );

  const page: BackWindow = window;
  signal.addEventListener("abort", () => delete page.marketlensBack);
  page.marketlensBack = (event) => {
    if (!event.isTrusted) return;
    const y = places[history.currentEntry?.key ?? ""] ?? 0;
    const same = pageOf(window.location) === here;
    here = pageOf(window.location);
    if (same) return moveBy(y - window.scrollY, (behavior) => window.scrollTo({ top: y, behavior }));
    event.stopImmediatePropagation();
    leavingFor(window.location.pathname);
    back = { y, ticker: titleOf() };
    const { state } = event;
    setTimeout(() => window.dispatchEvent(new PopStateEvent("popstate", { state })));
  };
}
