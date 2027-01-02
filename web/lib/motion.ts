/** The motion of app/globals.css for the scripts: what leaves, arrives, slides, and answers a hand. */
export const LEAVE = { duration: 120, easing: "cubic-bezier(0.4, 0, 1, 1)" } as const;
export const ARRIVE = { duration: 220, easing: "cubic-bezier(0.22, 1, 0.36, 1)" } as const;
export const SLIDE = { duration: 280, easing: "cubic-bezier(0.22, 1, 0.36, 1)" } as const;
/** The sidebar, and a drawer. It goes a little sooner than it comes. */
export const SIDE = { duration: 380, easing: "cubic-bezier(0.3, 0.1, 0.2, 1)" } as const;
const SIDE_LEAVES = { ...SIDE, duration: 280 } as const;

/** Whether the visitor asked for less motion: then everything changes at once. */
export const wantsStillness = () => window.matchMedia("(prefers-reduced-motion: reduce)").matches;

/** The transition that runs now, between two pages or two themes. Not every browser tells of it. */
export const running = () => (document as { activeViewTransition?: ViewTransition | null }).activeViewTransition;

/** What a page plays when it is seen waits until the page has arrived: two motions at once would disturb each other. */
export function whenArrived(play: () => void): void {
  const change = running();
  if (change) void change.finished.finally(play);
  else play();
}

const RISES: Keyframe[] = [{ opacity: 0, transform: "translateY(8px)" }, { opacity: 1, transform: "none" }];

/**
 * A picture of an element as it is now, to lie over its place while the new content arrives. It is dead: no pointer,
 * no focus and no reader finds it.
 */
export function pictureOf(element: HTMLElement): HTMLElement {
  const picture = element.cloneNode(true) as HTMLElement;
  picture.inert = true;
  picture.ariaHidden = "true";
  picture.removeAttribute("id");
  for (const named of picture.querySelectorAll("[id]:not(pattern):not(clipPath)")) named.removeAttribute("id");
  // Else the receipts would find the values of the picture too.
  for (const value of picture.querySelectorAll("[data-receipt]")) value.removeAttribute("data-receipt");
  return picture;
}

/** Whether the new content comes up a little, only fades in, or does so below the head of a table. */
export type How = "rises" | "flat" | "rows";

export type Before = { picture: HTMLElement; height: number; opacity: number };

/** What `content` in `box` looks like before it changes. */
export function remember(box: HTMLElement, content: HTMLElement): Before {
  return {
    picture: pictureOf(content),
    height: box.offsetHeight,
    opacity: Number(getComputedStyle(content).opacity),
  };
}

/**
 * The content of a box has changed: the old one leaves, the new one arrives, and the box slides to its new height.
 * The new content is in its place from the first moment, so it can be used at once. A change on the way starts from
 * what is seen. `rows` is for a table: its head stays, and only what is below it changes.
 */
export function crossFade(box: HTMLElement, content: HTMLElement, before: Before, how: How = "rises"): void {
  const arriving = how === "rows" ? [...content.querySelectorAll("tbody")] : [content];
  for (const animation of [box, ...arriving].flatMap((each) => each.getAnimations())) animation.cancel();
  for (const left of box.querySelectorAll(":scope > [data-picture]")) left.remove();
  if (wantsStillness()) return;
  const { picture, height, opacity } = before;
  for (const head of how === "rows" ? picture.querySelectorAll("thead") : []) head.style.visibility = "hidden";
  picture.dataset.picture = "";
  Object.assign(picture.style, { position: "absolute", inset: "0 0 auto", pointerEvents: "none" });
  box.append(picture);
  picture.animate([{ opacity }, { opacity: 0 }], { ...LEAVE, fill: "forwards" }).onfinish = () => picture.remove();
  for (const each of arriving) each.animate(how === "rises" ? RISES : [{ opacity: 0 }, { opacity: 1 }], ARRIVE);
  glideHeight(box, height);
}

/** A box has another height than `before`: it slides there, and what is below it glides along. */
export function glideHeight(box: HTMLElement, before: number): void {
  const now = box.offsetHeight;
  if (now === before || wantsStillness()) return;
  box.animate(
    [
      { height: `${before}px`, minHeight: 0, overflow: "clip" },
      { height: `${now}px`, minHeight: 0, overflow: "clip" },
    ],
    SLIDE,
  );
}

/**
 * What stands on lines of its own and starts in the window, or soon below it. The rows of a table stay with it. What
 * starts above the window is left alone: there the browser keeps the place that is read.
 */
function partsOf(page: HTMLElement): HTMLElement[] {
  return [...page.querySelectorAll<HTMLElement>(":not(svg, svg *, table *)")].filter((part) => {
    const { top } = part.getBoundingClientRect();
    return (
      top >= 0 &&
      top < 2 * window.innerHeight &&
      /^(block|flow-root|flex|grid|list-item|table)$/.test(getComputedStyle(part).display)
    );
  });
}

const cardsOf = (grid: HTMLElement) => [...grid.children].filter((card) => card instanceof HTMLElement);
/** How many cards stand in a row. The columns do not tell: a card can take several of them. */
const inFirstRow = (grid: HTMLElement) =>
  cardsOf(grid).filter((card, _, [first]) => card.offsetTop === first!.offsetTop).length;

let heights: Animation[] = [];

/**
 * `change` gives `side` another width, and the page beside it gets one too. Where a line or a row of cards breaks
 * anew, a box would have another height at once, and all below it would jump. So each box goes from its height before to
 * its height after in step with the edge of `side`: the page moves as one piece, and no gap in it opens or closes.
 */
export function glideBeside(side: HTMLElement, change: () => void): void {
  const page = side.nextElementSibling;
  if (wantsStillness() || !(page instanceof HTMLElement)) return change();
  const parts = partsOf(page);
  const grids = parts.filter((part) => getComputedStyle(part).display === "grid");
  const measure = () => parts.map((part) => part.getBoundingClientRect().height);

  // It may be on its way already: then it turns back from what is seen.
  const before = measure();
  for (const each of heights) each.cancel();
  heights = [];
  const inRow = grids.map(inFirstRow);
  change();

  const edge = side.getAnimations().find((each) => (each as CSSTransition).transitionProperty === "width");
  const width = parseFloat(getComputedStyle(side).getPropertyValue("--side-width"));
  if (!edge?.effect || Number.isNaN(width)) return;
  page.style.flex = `0 0 ${(page.parentElement ?? page).clientWidth - width}px`; // as it will be: nobody sees this
  const after = measure();
  const turning = grids.filter((grid, at) => inFirstRow(grid) !== inRow[at]);
  page.style.flex = "";

  const { duration, easing } = edge.effect.getTiming();
  heights = parts.flatMap((part, at) => {
    if (Math.abs(after[at]! - before[at]!) < 0.5) return [];
    // A grid that has a row too many or too few on the way would stretch its cards to fill its height.
    const keeps = turning.includes(part) ? { alignContent: "start" } : {};
    const frames = [before[at]!, after[at]!].map((height) => ({ height: `${height}px`, ...keeps }));
    return [part.animate(frames, { duration, easing })];
  });
  if (turning.length > 0) glideCards(side, turning);
}

let following = 0;

/** When a row of a grid has room for more cards or for fewer, they glide to their new places. */
function glideCards(side: HTMLElement, grids: HTMLElement[]): void {
  const turn = ++following;
  const look = (grid: HTMLElement) => ({
    inRow: inFirstRow(grid),
    cards: cardsOf(grid).map((card) => ({ card, x: card.offsetLeft, y: card.offsetTop })),
  });
  let before = grids.map(look);
  requestAnimationFrame(function step() {
    if (turn !== following) return; // it was asked to turn back on the way
    const now = grids.map(look);
    now.forEach(({ inRow, cards }, at) => {
      if (inRow === before[at]!.inRow) return;
      cards.forEach(({ card, x, y }, each) => {
        const from = before[at]!.cards[each]!;
        const start = `translate(${from.x - x}px, ${from.y - y}px)`;
        card.animate([{ transform: start }, { transform: "none" }], { ...SIDE, composite: "add" });
      });
    });
    before = now;
    if (side.getAnimations().length > 0) requestAnimationFrame(step);
  });
}

/**
 * The mark of the chosen one of several tabs, which is a pseudo-element of it or `to` itself, slides over from the one
 * before, or from the place where that was. Only a picture moves: the tabs are chosen already.
 */
export function slideMark(
  from: Element | DOMRect | null | undefined,
  to: Element | null | undefined,
  pseudoElement: string | null = "::after",
): void {
  if (!from || !to || from === to || wantsStillness()) return;
  const before = from instanceof Element ? from.getBoundingClientRect() : from;
  const now = to.getBoundingClientRect();
  if (before.width === 0 || now.width === 0) return;
  const start = `translate(${before.left - now.left}px, ${before.top - now.top}px) scaleX(${before.width / now.width})`;
  to.animate(
    [
      { transform: start, transformOrigin: "0 0" },
      { transform: "none", transformOrigin: "0 0" },
    ],
    { ...SLIDE, pseudoElement },
  );
}

/** Where on the screen something was clicked, for what opens from there. */
let clicked: { x: number; y: number } | undefined;

/** Follows the clicks. A key has no place, so there the button with the focus counts. */
export function followClicks(signal: AbortSignal): void {
  document.addEventListener(
    "click",
    ({ clientX, clientY, detail }) => {
      const focused = document.activeElement?.getBoundingClientRect();
      clicked =
        detail > 0
          ? { x: clientX, y: clientY }
          : focused && { x: focused.x + focused.width / 2, y: focused.y + focused.height / 2 };
    },
    { capture: true, signal },
  );
}

const small: Keyframe = { opacity: 0, transform: "scale(0.94)" };
const large: Keyframe = { opacity: 1, transform: "none" };

/** Opens a dialog out of the place that was clicked. */
export function openFrom(dialog: HTMLDialogElement): void {
  if (dialog.open) return;
  dialog.showModal();
  for (const animation of dialog.getAnimations({ subtree: false })) animation.cancel();
  if (wantsStillness()) return;
  const { x, y } = dialog.getBoundingClientRect();
  dialog.style.transformOrigin = clicked ? `${clicked.x - x}px ${clicked.y - y}px` : "50% 0";
  dialog.animate([small, large], ARRIVE);
  dialog.animate([{ opacity: 0 }, { opacity: 1 }], { ...ARRIVE, pseudoElement: "::backdrop" });
}

/** The same way back. */
export const closeBack = (dialog: HTMLDialogElement): void => leave(dialog, [large, small]);

/** A drawer slides in from its side of the screen, and out again. `from` is what `translate()` takes. */
export function slideIn(dialog: HTMLDialogElement, from: string): void {
  if (wantsStillness()) return;
  dialog.animate([{ transform: `translate(${from})` }, { transform: "none" }], SIDE);
  dialog.animate([{ opacity: 0 }, { opacity: 1 }], { ...SIDE, pseudoElement: "::backdrop" });
}
/** From where it is: it may still be on its way in. */
export const slideOut = (dialog: HTMLDialogElement, to: string): void =>
  leave(dialog, [{ transform: `translate(${to})` }], SIDE_LEAVES);

/** The dialog is closed when it has gone. */
function leave(dialog: HTMLDialogElement, frames: Keyframe[], timing: KeyframeAnimationOptions = LEAVE): void {
  if (!dialog.open || dialog.dataset.leaving !== undefined) return;
  if (wantsStillness()) return dialog.close();
  dialog.dataset.leaving = "";
  dialog.animate([{ opacity: 0 }], { ...timing, fill: "forwards", pseudoElement: "::backdrop" });
  const leaving = dialog.animate(frames, { ...timing, fill: "forwards" });
  leaving.onfinish = leaving.oncancel = () => {
    delete dialog.dataset.leaving;
    dialog.close();
    for (const animation of dialog.getAnimations({ subtree: true })) animation.cancel();
  };
}
