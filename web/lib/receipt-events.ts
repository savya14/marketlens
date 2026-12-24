import { type ReceiptSubject, unpackReceipt } from "@/lib/receipt";

/** The element of a value: a link in a table or a sentence, or a mark in a chart. */
export type Anchor = HTMLElement | SVGElement;
/**
 * `label`: only the period and the value, beside a mark in a chart. `panel`: the receipt beside its value.
 * `sheet`: the receipt at the bottom of the screen, because a finger opened it.
 */
export type Shown = { anchor: Anchor; subject: ReceiptSubject; as: "label" | "panel" | "sheet" };

/** What a screen reader reads with the value while its receipt is open. */
export const FACTS_ID = "receipt-facts";

export const OPEN_AFTER_MS = 120;
/** Long enough to reach the panel, or the next value, without a rush. */
const CLOSE_AFTER_MS = 250;

const TABBABLE =
  "a[href], button:not(:disabled), input:not(:disabled), select:not(:disabled), summary, [tabindex]";

function valueAt(target: EventTarget | null): Anchor | null {
  return target instanceof Element ? target.closest<Anchor>("[data-receipt]") : null;
}

/**
 * The mark that an arrow key leads to from this one: left and right in time, up and down to another
 * company of the same period. The marks of one line are in the order of time.
 */
function neighbourOf(mark: Element, key: string): Anchor | undefined {
  const find = (from: Element | null, marks: string) => [
    ...(from?.querySelectorAll<Anchor>(marks) ?? []),
  ];
  const depth = (each: Anchor) => (each.querySelector("[data-spot]") ?? each).getBoundingClientRect().top;
  const chart = mark.closest("svg, [data-marks]");
  const marks = find(mark.closest("[data-line]") ?? chart, "[data-mark]");
  const at = marks.indexOf(mark as Anchor);
  const same = find(chart, `[data-mark="${(mark as Anchor).dataset.mark}"]`).sort(
    (a, b) => depth(a) - depth(b),
  );
  const here = same.indexOf(mark as Anchor);
  switch (key) {
    case "ArrowUp":
      return same[here - 1];
    case "ArrowDown":
      return same[here + 1];
    case "ArrowLeft":
      return marks[at - 1];
    case "ArrowRight":
      return marks[at + 1];
    case "Home":
      return marks[0];
    case "End":
      return marks.at(-1);
  }
}

/** Where Tab goes from a value once its receipt has been read. What cannot be seen takes no focus. */
function nextAfter(anchor: Anchor, panel: HTMLElement): HTMLElement | undefined {
  return [...document.querySelectorAll<HTMLElement>(TABBABLE)].find(
    (element) =>
      anchor.compareDocumentPosition(element) & Node.DOCUMENT_POSITION_FOLLOWING &&
      element.tabIndex >= 0 &&
      element.getClientRects().length > 0 &&
      getComputedStyle(element).visibility === "visible" &&
      !element.matches("[type=radio]:not(:checked)") && // Tab stops at the chosen one of a group
      !panel.contains(element) &&
      !anchor.contains(element),
  );
}

/**
 * Decides which value's receipt is shown, from what the visitor does. It listens on the document, so
 * every element with `data-receipt` has one, also those that come later, and a table of 150 values
 * costs no more than one value.
 *
 * Mouse: opens after a moment, stays while the pointer is on the value or in the panel, and moves to the
 * next value at once. Keyboard: opens with the focus; Tab goes into the panel and then on to the next
 * value, Escape closes. Finger: the first tap opens the sheet; its button leads to the filing.
 *
 * In a chart the pointer and the focus show only a small label, because there one looks at a shape. A click or
 * Enter opens the receipt, which then stays until something else is clicked; the arrow keys go from mark to mark.
 */
export function followValues(
  panel: () => HTMLElement | null,
  change: (shown: Shown | null) => void,
): { hide: (refocus?: boolean) => void; stop: () => void } {
  let shown: Shown | null = null;
  /** The focus opened it, or a click in a chart: it does not close when the pointer goes elsewhere. */
  let held = false;
  let opening: ReturnType<typeof setTimeout> | undefined;
  let closing: ReturnType<typeof setTimeout> | undefined;
  /** The value the pointer is on, before its receipt opens. */
  let waiting: Anchor | null = null;
  /** The other places of the value that is shown. */
  let twins: Anchor[] = [];
  /** The value that gets the focus back: its receipt was just closed and must not open again. */
  let quiet: Anchor | null = null;
  let finger = false;

  const isInside = (target: EventTarget | null) =>
    target instanceof Node && (panel()?.contains(target) ?? false);

  function keep() {
    clearTimeout(closing);
    closing = undefined;
  }

  function wait(anchor: Anchor | null) {
    clearTimeout(opening);
    waiting = anchor;
    if (anchor !== null) opening = setTimeout(() => show(anchor, "pointer"), OPEN_AFTER_MS);
  }

  function closeSoon() {
    wait(null);
    if (shown === null || shown.as === "sheet" || held) return;
    if (shown.as === "label") hide();
    else closing ??= setTimeout(hide, CLOSE_AFTER_MS);
  }

  function release() {
    wait(null);
    keep();
    shown?.anchor.removeAttribute("data-open");
    shown?.anchor.removeAttribute("aria-describedby");
    for (const twin of twins) twin.removeAttribute("data-twin");
    twins = [];
  }

  function show(anchor: Anchor, how: "pointer" | "focus" | "click" | "finger") {
    release();
    const label = anchor.hasAttribute("data-mark") && how !== "click" && how !== "finger";
    const subject = unpackReceipt(anchor.dataset.receipt ?? "", anchor.getAttribute("href") ?? "");
    anchor.removeAttribute("title"); // else the browser's own tooltip comes on top
    anchor.setAttribute("data-open", "");
    // The same value elsewhere on the page: its bar, its cell in the table, its place in a sentence.
    twins = [...document.querySelectorAll<Anchor>("[data-receipt]")].filter(
      (other) => other !== anchor && other.dataset.receipt === anchor.dataset.receipt,
    );
    for (const twin of twins) twin.setAttribute("data-twin", "");
    // A mark is called what its label says already.
    if (!label) anchor.setAttribute("aria-describedby", FACTS_ID);
    held = how === "focus" || how === "click";
    shown = { anchor, subject, as: how === "finger" ? "sheet" : label ? "label" : "panel" };
    change(shown);
  }

  function hide(refocus = false) {
    const anchor = shown?.anchor;
    release();
    shown = null;
    change(null);
    if (refocus && anchor) focusQuietly(anchor);
  }

  function focusQuietly(anchor: Anchor) {
    quiet = anchor;
    anchor.focus({ preventScroll: true });
    quiet = null;
  }

  /** Not `pointerover`: that also comes when the page scrolls under a pointer that rests. */
  function onPointerMove(event: PointerEvent) {
    // A pressed button means that text is being selected.
    if (event.pointerType === "touch" || event.buttons !== 0 || shown?.as === "sheet") return;
    const anchor = valueAt(event.target);
    if (anchor === null) {
      if (isInside(event.target)) keep();
      else closeSoon();
      return;
    }
    keep();
    if (anchor === shown?.anchor || anchor === waiting) return;
    const mark = anchor.hasAttribute("data-mark");
    if (mark && held && shown?.as === "panel") return; // it was opened to be read
    anchor.removeAttribute("title");
    if (mark) show(anchor, "pointer");
    else if (shown === null || shown.as === "label" || held) wait(anchor);
    else show(anchor, "pointer");
  }

  function onPointerDown(event: PointerEvent) {
    finger = event.pointerType !== "mouse";
    if (shown === null || shown.as === "sheet" || isInside(event.target)) return;
    if (finger || (held && valueAt(event.target) !== shown.anchor)) hide();
  }

  function onClick(event: MouseEvent) {
    const anchor = valueAt(event.target);
    if (anchor === null || event.metaKey || event.ctrlKey || event.shiftKey) return;
    const byKey = event.detail === 0;
    if (finger && !byKey) {
      event.preventDefault();
      show(anchor, "finger");
    } else if (anchor.hasAttribute("data-mark")) {
      event.preventDefault();
      if (shown?.anchor === anchor && shown.as === "panel") hide();
      else show(anchor, "click");
    }
  }

  /** One value that is copied is the plain number, as a spreadsheet wants it. */
  function onCopy(event: ClipboardEvent) {
    const selection = getSelection();
    const [from, to] = [selection?.anchorNode, selection?.focusNode].map((node) =>
      valueAt(node instanceof Element ? node : (node?.parentElement ?? null)),
    );
    if (!from || from !== to || selection?.isCollapsed) return;
    event.preventDefault();
    event.clipboardData?.setData("text/plain", unpackReceipt(from.dataset.receipt ?? "", "").value.value);
  }

  function onFocusIn(event: FocusEvent) {
    if (shown?.as === "sheet") {
      if (!isInside(event.target)) panel()?.focus();
      return;
    }
    const anchor = valueAt(event.target);
    if (anchor !== null && anchor === quiet) return;
    if (anchor?.matches(":focus-visible")) {
      // The browser is content with a part of it, or puts it behind the fixed column of a table.
      anchor.scrollIntoView({ block: "nearest", inline: "nearest" });
      show(anchor, "focus");
    } else if (shown !== null && held && anchor !== shown.anchor && !isInside(event.target)) hide();
  }

  function onKeyDown(event: KeyboardEvent) {
    const mark = document.activeElement?.closest("[data-mark]");
    const neighbour = mark && shown?.as !== "sheet" && neighbourOf(mark, event.key);
    if (neighbour) {
      event.preventDefault();
      neighbour.focus();
      return;
    }
    const box = panel();
    if (shown === null || box === null) return;
    if (event.key === "Escape") hide(shown.as === "sheet" || isInside(document.activeElement));
    if (event.key !== "Tab" || shown === null || shown.as === "label") return;

    const links = [...box.querySelectorAll<HTMLElement>("a[href], button, summary")];
    const at = links.indexOf(document.activeElement as HTMLElement);
    let next: Anchor | undefined;
    if (shown.as === "sheet") {
      next = links.at((at + (event.shiftKey ? -1 : 1)) % links.length); // it stays in the sheet
    } else if (document.activeElement === shown.anchor && !event.shiftKey) {
      next = links[0];
    } else if (at === 0 && event.shiftKey) {
      event.preventDefault();
      focusQuietly(shown.anchor);
    } else if (at !== -1 && at === links.length - 1 && !event.shiftKey) {
      next = nextAfter(shown.anchor, box);
      if (next !== undefined) hide();
    }
    if (next === undefined) return;
    event.preventDefault();
    next.focus();
  }

  const stop = new AbortController();
  const { signal } = stop;
  document.addEventListener("pointermove", onPointerMove, { signal });
  document.documentElement.addEventListener("pointerleave", closeSoon, { signal });
  document.addEventListener("pointerdown", onPointerDown, { signal });
  document.addEventListener("click", onClick, { signal, capture: true });
  document.addEventListener("focusin", onFocusIn, { signal });
  document.addEventListener("keydown", onKeyDown, { signal });
  document.addEventListener("copy", onCopy, { signal });
  // The keyboard may have been quicker than this script.
  const focused = valueAt(document.activeElement);
  if (focused?.matches(":focus-visible")) show(focused, "focus");
  return {
    hide,
    stop: () => {
      stop.abort();
      release();
    },
  };
}
