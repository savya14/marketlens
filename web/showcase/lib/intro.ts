/**
 * The short film of the start page: the reader pulls itself up behind the window, the lens glides from it to a figure,
 * and the receipt of that figure opens. It plays on every visit, over a table that is complete and plain from the
 * start. On the first visit in a session the headline types itself before.
 *
 * Both functions also run as text in the page, before the first paint (components/hero.tsx). So everything that
 * they use has to be inside of them.
 */

/** GitHub Pages gives all projects of one account the same storage, so the name says whose it is. */
const PLAYED = "marketlens-intro";

/** All of it, in milliseconds, with the headline and without; app/hero.css has the moments in between. */
const LENGTHS = { first: 2700, again: 2100 };

/** Lets the film play in `hero`, until its end or until the visitor does anything. */
export function play(hero: HTMLElement, played: string, lengths: { first: number; again: number }) {
  if (location.hash || matchMedia("(prefers-reduced-motion: reduce)").matches) return;
  let visit: "first" | "again" = "again";
  try {
    if (sessionStorage.getItem(played) === null) visit = "first";
    sessionStorage.setItem(played, "1");
  } catch {
    // Storage is closed: nobody knows whether the headline has typed itself before.
  }
  hero.dataset.intro = visit;
  const signs = ["pointerdown", "touchstart", "wheel", "scroll", "keydown"];
  const end = () => {
    delete hero.dataset.intro;
    for (const sign of signs) removeEventListener(sign, end);
  };
  for (const sign of signs) addEventListener(sign, end, { passive: true });
  setTimeout(end, lengths[visit]);
}

/** The lens as in app/hero.css, the receipt at its widest, and how close to the edge of the window it may lie. */
export type Lens = { x: number; y: number; width: number; height: number };

/**
 * Tells the stylesheet where the lens lies in the window, and where its receipt does: beside the lens if there is
 * room, else under it. The edge of the receipt never goes through a line of text: it covers all of the header, or
 * begins below the value.
 */
export function placeLens(root: HTMLElement | null) {
  const link = root?.querySelector("tbody [data-receipt]");
  if (!root || !link) return;
  const [value, frame, panel] = [link, root, link.closest("[role=tabpanel]") ?? root].map((each) =>
    each.getBoundingClientRect(),
  ) as [DOMRect, DOMRect, DOMRect];
  if (value.width === 0) return; // The other tab is open.
  const lens = { width: 140, height: 46 };
  const receipt = { width: 368, edge: 12 };
  const x = value.left + value.width / 2 - frame.left - lens.width / 2;
  const y = value.top + value.height / 2 - frame.top - lens.height / 2;
  const widest = Math.min(receipt.width, frame.width - 2 * receipt.edge);
  const farthest = frame.width - widest - receipt.edge;
  const beside = x + lens.width + 18;
  const fits = beside <= farthest;
  const places = {
    "--lens-x": x,
    "--lens-y": y,
    "--window": frame.width,
    "--receipt-x": fits ? beside : Math.min(x, farthest),
    "--receipt-y": fits ? panel.top - frame.top + 5 : y + lens.height + 1,
  };
  for (const [name, at] of Object.entries(places)) root.style.setProperty(name, `${Math.round(at)}px`);
  root.dataset.measured = "";
}

/** For a visitor who comes from another page of the site: there the scripts of this page do not run. */
export function playHere(hero: HTMLElement) {
  play(hero, PLAYED, LENGTHS);
}

/** The first thing in the hero, and the first thing after its window. */
export const INTRO_SCRIPT = `(${play})(document.currentScript.parentElement,"${PLAYED}",${JSON.stringify(LENGTHS)})`;
export const LENS_SCRIPT = `(${placeLens})(document.currentScript.parentElement.querySelector(".explorer"))`;
