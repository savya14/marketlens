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

/** What stands on lines of its own, in the window or soon in it. The rows of a table and the words of a line stay there. */
function partsOf(page: HTMLElement): HTMLElement[] {
  return [...page.querySelectorAll<HTMLElement>(":not(svg, svg *, table *)")].filter((part) => {
    const { top, bottom } = part.getBoundingClientRect();
    return (
      bottom > 0 && top < 2 * window.innerHeight && /^(block|flex|grid|list-item|table)$/.test(getComputedStyle(part).display)
    );
  });
}

/** Where a part stands in the one around it, without what only moves its picture. */
function placeOf(part: HTMLElement): { x: number; y: number } {
  const around = part.parentElement;
  const outside = around && around !== part.offsetParent;
  return {
    x: part.offsetLeft - (outside ? around.offsetLeft : 0),
    y: part.offsetTop - (outside ? around.offsetTop : 0),
  };
}

let following = 0;

/**
 * `side` changes its width, and the page beside it has another one in every picture. Where a line or a row of cards
 * breaks anew, all that stands below would jump at once: it glides there instead. To be called before the change.
 */
export function glideBeside(side: HTMLElement, page: HTMLElement): void {
  if (wantsStillness()) return;
  const turn = ++following;
  const parts = partsOf(page).map((part) => ({
    part,
    // Only a card finds another place beside where it was. What stands at the end of a line follows its edge.
    isCard: getComputedStyle(part.parentElement ?? page).display === "grid",
    place: placeOf(part),
  }));
  let width = side.offsetWidth;
  requestAnimationFrame(function step() {
    if (turn !== following) return; // it was asked to turn back on the way
    const edge = Math.abs(side.offsetWidth - width);
    const jumps: { part: HTMLElement; x: number; y: number }[] = [];
    for (const each of parts) {
      const { part, isCard, place } = each;
      each.place = placeOf(part);
      const x = isCard ? place.x - each.place.x : 0;
      const y = place.y - each.place.y;
      // What only follows the edge is never faster than it.
      if (Math.abs(y) < 4 && Math.abs(x) < edge + 4) continue;
      // What changes above the window moves nothing in it: the browser keeps the place that is read.
      const above = part.previousElementSibling?.getBoundingClientRect();
      if (above && above.bottom <= 0) continue;
      if (part.getBoundingClientRect().top < window.innerHeight + Math.abs(y)) jumps.push({ part, x, y });
    }
    for (const { part, x, y } of jumps)
      part.animate([{ transform: `translate(${x}px, ${y}px)` }, { transform: "none" }], { ...SIDE, composite: "add" });
    width = side.offsetWidth;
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
