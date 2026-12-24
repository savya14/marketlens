"use client"; // It follows the pointer, the keyboard and the finger (lib/receipt-events.ts).

import { usePathname } from "next/navigation";
import { useEffect, useLayoutEffect, useRef, useState } from "react";

import { TipBody } from "@/components/chart-tip";
import { CloseIcon } from "@/components/icons";
import { ReceiptBody } from "@/components/receipt-body";
import { iconButton } from "@/components/ui/button";
import { formatRounded } from "@/lib/format";
import { ARRIVE, LEAVE, pictureOf, SLIDE, wantsStillness } from "@/lib/motion";
import { periodLabel } from "@/lib/periods";
import { type Box, placeReceipt, receiptOf, roomBeside } from "@/lib/receipt";
import { type Anchor, FACTS_ID, followValues, type Shown } from "@/lib/receipt-events";
import { cn } from "@/lib/utils";

const GROW: Keyframe[] = [
  { transform: "scale(0.2)", opacity: 0 },
  { opacity: 1, offset: 0.5 },
  { transform: "none", opacity: 1 },
];
const COME_UP: Keyframe[] = [{ transform: "translateY(100%)" }, { transform: "none" }];

/** The one receipt of a page. The layout has it once; the values are found by their attribute. */
export function ReceiptLayer() {
  // Another page starts without a receipt.
  return <Layer key={usePathname()} />;
}

function Layer() {
  const [shown, setShown] = useState<Shown | null>(null);
  const panelRef = useRef<HTMLDivElement>(null);
  const scrimRef = useRef<HTMLDivElement>(null);
  const hideRef = useRef<(refocus?: boolean) => void>(null);
  /** Where the panel was for the value before this one. */
  const lastRef = useRef<{ left: number; top: number }>(null);

  useEffect(() => {
    const { hide, stop } = followValues(
      () => panelRef.current,
      (next) => {
        if (next === null) leave(panelRef.current, scrimRef.current);
        setShown(next);
      },
    );
    hideRef.current = hide;
    return stop;
  }, []);

  useLayoutEffect(() => {
    const panel = panelRef.current;
    if (shown === null || panel === null || shown.as === "label") {
      lastRef.current = null;
      if (shown !== null && panel !== null) placeLabel(panel, shown.anchor);
      return;
    }
    const still = wantsStillness();
    if (shown.as === "sheet") {
      if (!still) {
        panel.animate(COME_UP, SLIDE);
        scrimRef.current?.animate([{ opacity: 0 }, { opacity: 1 }], ARRIVE);
      }
      panel.focus({ preventScroll: true });
      return;
    }

    const last = lastRef.current;
    const { left, top, origin } = place(panel, shown.anchor);
    lastRef.current = { left, top };
    if (!still && last === null) {
      // The lens lands: the panel grows out of the value.
      panel.style.transformOrigin = `${origin.x}px ${origin.y}px`;
      panel.animate(GROW, ARRIVE);
    } else if (!still && last !== null) {
      // The lens moves on: it is at the next value at once, and glides there.
      const from = `translate(${last.left - left}px, ${last.top - top}px)`;
      panel.animate([{ transform: from }, { transform: "none" }], SLIDE);
    }

    let frame = 0;
    const follow = () => {
      frame ||= requestAnimationFrame(() => {
        frame = 0;
        if (isVisible(shown.anchor, panel)) lastRef.current = place(panel, shown.anchor);
        else hideRef.current?.();
      });
    };
    // Its own words can unfold: then it goes up only as far as it must.
    const grows = new ResizeObserver(() => stay(panel, shown.anchor));
    grows.observe(panel);
    const stop = new AbortController();
    window.addEventListener("scroll", follow, { signal: stop.signal, capture: true, passive: true });
    window.addEventListener("resize", follow, { signal: stop.signal });
    return () => {
      stop.abort();
      grows.disconnect();
      cancelAnimationFrame(frame);
    };
  }, [shown]);

  if (shown === null) return null;
  if (shown.as === "label") return <MarkLabel ref={panelRef} shown={shown} />;
  const sheet = shown.as === "sheet";
  return (
    <>
      {sheet && (
        <div
          ref={scrimRef}
          aria-hidden
          onClick={() => hideRef.current?.(true)}
          className="fixed inset-0 z-50 touch-none bg-scrim"
        />
      )}
      <div
        ref={panelRef}
        role={sheet ? "dialog" : "group"}
        aria-modal={sheet || undefined}
        aria-label="Where this number comes from"
        tabIndex={-1}
        className={cn(
          "fixed z-50 bg-card shadow-window outline-none print:hidden",
          sheet
            ? "inset-x-0 bottom-0 max-h-[85dvh] overflow-y-auto overscroll-contain rounded-t-window p-5 pb-[max(1.25rem,env(safe-area-inset-bottom))]"
            : "top-0 left-0 max-h-[calc(100dvh-1rem)] w-92 max-w-[calc(100vw-1rem)] overflow-y-auto sm:low:max-w-[max(15rem,var(--beside))] rounded-window p-3.5",
        )}
      >
        <ReceiptBody
          // Unfolded for one value, it is folded for the next.
          key={shown.anchor.dataset.receipt}
          receipt={receiptOf(shown.subject)}
          sheet={sheet}
          factsId={FACTS_ID}
        />
        {sheet && (
          <button
            type="button"
            aria-label="Close"
            onClick={() => hideRef.current?.(true)}
            className={iconButton("absolute top-2 right-2")}
          >
            <CloseIcon />
          </button>
        )}
      </div>
    </>
  );
}

/** What pointing at a mark in a chart shows: whose value it is, its period and the number. */
function MarkLabel({ ref, shown }: { ref: React.Ref<HTMLDivElement>; shown: Shown }) {
  const { value, company, label } = shown.subject;
  const number = formatRounded(value.value, value.unit);
  if (shown.anchor.closest("[data-dots]"))
    return (
      <div ref={ref} aria-hidden data-mark-label="" className="chart-tip fixed top-0 left-0 z-50 print:hidden">
        <TipBody
          title={`${company ?? label} · ${periodLabel(value.fiscal_year, value.fiscal_period)}`}
          name={label}
          text={number}
        />
      </div>
    );
  return (
    <div
      ref={ref}
      aria-hidden
      data-mark-label=""
      className="pointer-events-none fixed top-0 left-0 z-50 rounded-panel bg-card px-2.5 py-1.5 text-caption whitespace-nowrap shadow-window print:hidden"
    >
      <span className="text-ink-2">
        {company && <span className="block">{company}</span>}
        {periodLabel(value.fiscal_year, value.fiscal_period)}
      </span>
      <span className="ml-2 font-semibold tabular-nums">{number}</span>
    </div>
  );
}

/** Pictures of the panel and what is behind it go the way they came, while the page can be used already. */
function leave(panel: HTMLElement | null, scrim: HTMLElement | null) {
  if (panel === null || panel.hasAttribute("data-mark-label") || wantsStillness()) return;
  const goes: [HTMLElement | null, Keyframe][] = [
    [scrim, { opacity: 0 }],
    [panel, scrim ? { transform: "translateY(100%)" } : { transform: "scale(0.6)", opacity: 0 }],
  ];
  for (const [element, end] of goes) {
    if (element === null) continue;
    const picture = pictureOf(element);
    picture.style.pointerEvents = "none";
    document.body.append(picture);
    picture.animate([{ transform: "none", opacity: 1 }, end], { ...LEAVE, fill: "forwards" }).onfinish = () =>
      picture.remove();
  }
}

const screenNow = () => ({ width: document.documentElement.clientWidth, height: window.innerHeight });

/** The value itself. In a chart that is a point or a bar in the mark. */
const boxOf = (anchor: Anchor): Box => (anchor.querySelector("[data-spot]") ?? anchor).getBoundingClientRect();

const seenBoxes = (elements: (Element | null | undefined)[]): Box[] =>
  elements
    .flatMap((each) => each?.getBoundingClientRect() ?? [])
    .filter(({ width, top, bottom }) => width > 0 && bottom > 0 && top < window.innerHeight);

/**
 * What must stay readable: the name of the company, the sentences, and what the value itself is called. After that,
 * where there is room for it, the labels of the other values.
 */
function keptFor(anchor: Anchor): [keep: Box[], spare: Box[]] {
  const all = [...document.querySelectorAll("[data-keep]")];
  const isSpare = (each: Element) => each.getAttribute("data-keep") === "label" && !each.contains(anchor);
  return [
    seenBoxes([...all.filter((each) => !isSpare(each)), anchor.closest("tr")?.querySelector("th")]),
    seenBoxes(all.filter(isSpare)),
  ];
}

/** Puts the panel beside its value. */
function place(panel: HTMLElement, anchor: Anchor) {
  const value = boxOf(anchor);
  const screen = screenNow();
  // In a low window it stands beside the value, so there it is only as wide as that side.
  panel.style.setProperty("--beside", `${roomBeside(value, screen)}px`);
  const size = { width: panel.offsetWidth, height: panel.offsetHeight };
  const at = placeReceipt(value, size, screen, ...keptFor(anchor));
  panel.style.left = `${at.left}px`;
  panel.style.top = `${at.top}px`;
  return at;
}

/** Keeps a panel that has grown on the screen, where it is if that is possible. */
function stay(panel: HTMLElement, anchor: Anchor) {
  const { left, top, width, height } = {
    left: panel.offsetLeft,
    top: panel.offsetTop,
    width: panel.offsetWidth,
    height: panel.offsetHeight,
  };
  const highest = window.innerHeight - 8 - height;
  if (top <= highest) return;
  const value = boxOf(anchor);
  const beside = left >= value.left + value.width || left + width <= value.left;
  if (beside) panel.style.top = `${Math.max(8, highest)}px`;
  else place(panel, anchor);
}

/** The small label stands beside the point, or beside the top of the bar. */
function placeLabel(label: HTMLElement, anchor: Anchor) {
  const { left, top, width, height } = boxOf(anchor);
  const bar = height > 12;
  const size = { width: label.offsetWidth, height: label.offsetHeight };
  if (anchor.closest("[data-dots]")) {
    // Over the middle of its bar.
    const wanted = left + width / 2 - size.width / 2;
    label.style.left = `${Math.min(Math.max(8, wanted), screenNow().width - size.width - 8)}px`;
    label.style.top = `${Math.max(8, top - size.height - 6)}px`;
    return;
  }
  const at = placeReceipt({ left, top, width, height: bar ? 1 : height }, size, screenNow(), ...keptFor(anchor));
  label.style.left = `${at.left}px`;
  label.style.top = `${at.top}px`;
}

/** Whether some of the value can still be seen: it may have been scrolled away, or below a fixed header. */
function isVisible(anchor: Anchor, panel: HTMLElement): boolean {
  if (!anchor.isConnected) return false;
  const { left, top, width, height } = anchor.getBoundingClientRect();
  // The points of two companies can lie on each other, so for a mark its whole chart counts.
  const own = anchor.closest("svg") ?? anchor;
  return [0.5, 0.1, 0.9].some((part) => {
    const seen = document.elementFromPoint(left + width * part, top + height / 2);
    return seen !== null && (own.contains(seen) || panel.contains(seen));
  });
}
