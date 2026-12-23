"use client"; // It follows the pointer, the keyboard and the finger (lib/receipt-events.ts).

import { usePathname } from "next/navigation";
import { useEffect, useLayoutEffect, useRef, useState } from "react";

import { CloseIcon } from "@/components/icons";
import { ReceiptBody } from "@/components/receipt";
import { iconButton } from "@/components/ui/button";
import { placeReceipt, receiptOf, roomBeside } from "@/lib/receipt";
import { type Anchor, FACTS_ID, followValues, type Shown } from "@/lib/receipt-events";
import { cn } from "@/lib/utils";

/** `--arrive`, `--slide` and `ease-lens` of app/globals.css. */
const [ARRIVE, SLIDE, LENS] = [220, 280, "cubic-bezier(0.22, 1, 0.36, 1)"];
const GROW: Keyframe[] = [
  { transform: "scale(0.2)", opacity: 0 },
  { opacity: 1, offset: 0.5 },
  { transform: "none", opacity: 1 },
];

/** The one receipt of a page. The layout has it once; the values are found by their attribute. */
export function ReceiptLayer() {
  // Another page starts without a receipt.
  return <Layer key={usePathname()} />;
}

function Layer() {
  const [shown, setShown] = useState<Shown | null>(null);
  const panelRef = useRef<HTMLDivElement>(null);
  const hideRef = useRef<(refocus?: boolean) => void>(null);
  /** Where the panel was for the value before this one. */
  const lastRef = useRef<{ left: number; top: number }>(null);

  useEffect(() => {
    const { hide, stop } = followValues(() => panelRef.current, setShown);
    hideRef.current = hide;
    return stop;
  }, []);

  useLayoutEffect(() => {
    const panel = panelRef.current;
    if (shown === null || panel === null) {
      lastRef.current = null;
      return;
    }
    const still = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    if (shown.sheet) {
      if (!still) {
        panel.animate([{ transform: "translateY(100%)" }, { transform: "none" }], {
          duration: SLIDE,
          easing: LENS,
        });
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
      panel.animate(GROW, { duration: ARRIVE, easing: LENS });
    } else if (!still && last !== null) {
      // The lens moves on: it is at the next value at once, and glides there.
      const from = `translate(${last.left - left}px, ${last.top - top}px)`;
      panel.animate([{ transform: from }, { transform: "none" }], {
        duration: SLIDE,
        easing: LENS,
      });
    }

    let frame = 0;
    const follow = () => {
      frame ||= requestAnimationFrame(() => {
        frame = 0;
        if (isVisible(shown.anchor, panel)) lastRef.current = place(panel, shown.anchor);
        else hideRef.current?.();
      });
    };
    const stop = new AbortController();
    window.addEventListener("scroll", follow, { signal: stop.signal, capture: true, passive: true });
    window.addEventListener("resize", follow, { signal: stop.signal });
    return () => {
      stop.abort();
      cancelAnimationFrame(frame);
    };
  }, [shown]);

  if (shown === null) return null;
  const { sheet } = shown;
  return (
    <>
      {sheet && (
        <div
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
        <ReceiptBody receipt={receiptOf(shown.subject)} sheet={sheet} factsId={FACTS_ID} />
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

/** Puts the panel beside its value. In a chart that is a point or the end of a bar in the mark. */
function place(panel: HTMLElement, anchor: Anchor) {
  const value = (anchor.querySelector("[data-spot]") ?? anchor).getBoundingClientRect();
  const screen = { width: document.documentElement.clientWidth, height: window.innerHeight };
  // In a low window it stands beside the value, so there it is only as wide as that side.
  panel.style.setProperty("--beside", `${roomBeside(value, screen)}px`);
  const at = placeReceipt(value, { width: panel.offsetWidth, height: panel.offsetHeight }, screen);
  panel.style.left = `${at.left}px`;
  panel.style.top = `${at.top}px`;
  return at;
}

/** Whether some of the value can still be seen: it may have been scrolled away, or below a fixed header. */
function isVisible(anchor: Anchor, panel: HTMLElement): boolean {
  const { left, top, width, height } = anchor.getBoundingClientRect();
  // The points of two companies can lie on each other, so for a mark its whole chart counts.
  const own = anchor.closest("svg") ?? anchor;
  return [0.5, 0.1, 0.9].some((part) => {
    const seen = document.elementFromPoint(left + width * part, top + height / 2);
    return seen !== null && (own.contains(seen) || panel.contains(seen));
  });
}
