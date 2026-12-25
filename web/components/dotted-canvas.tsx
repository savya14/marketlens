"use client"; // The squares come one after the other, and answer the pointer.

import { useLayoutEffect, useRef, useState } from "react";

import { TipBody } from "@/components/chart-tip";
import { barsTake, drawBars, drawRing, paintDots, partAt, polar, RING_TAKES, SQUARE } from "@/lib/dots";

type Painter = ReturnType<typeof paintDots>;

/** Draws over the picture that the page has without JavaScript, and takes its place (`data-drawn`). */
function useDots(begin: (canvas: HTMLCanvasElement) => Painter, key: string) {
  const canvasRef = useRef<HTMLCanvasElement>(null);
  const painterRef = useRef<Painter>(null);
  const beginRef = useRef(begin);
  useLayoutEffect(() => {
    beginRef.current = begin;
  });
  useLayoutEffect(() => {
    const canvas = canvasRef.current;
    if (canvas === null) return;
    const painter = beginRef.current(canvas);
    painterRef.current = painter;
    const host = canvas.closest<HTMLElement>("[data-dots]");
    if (host) host.dataset.drawn = "";
    return () => {
      painter.stop();
      if (host) delete host.dataset.drawn;
    };
  }, [key]);
  return { canvasRef, painterRef };
}

const CANVAS = "pointer-events-none absolute top-0 left-0 [image-rendering:pixelated]";

/** The bars of `DottedBars`. Which one is pointed at, it learns from their links. */
export function BarsCanvas({ shares }: { shares: number[] }) {
  const { canvasRef, painterRef } = useDots(
    (canvas) => paintDots(canvas, drawBars(shares), shares.length, barsTake(shares.length)),
    shares.join(),
  );

  useLayoutEffect(() => {
    const plot = canvasRef.current?.parentElement;
    if (!plot) return;
    const look = () => {
      const marks = [...plot.querySelectorAll("[data-mark]")];
      const by = (is: string) => marks.findIndex((mark) => mark.matches(is));
      const at = [":hover", "[data-open]", ":focus-visible"].map(by).find((each) => each >= 0);
      painterRef.current?.point(at);
    };
    const stop = new AbortController();
    for (const type of ["pointerover", "pointerleave", "focusin"]) plot.addEventListener(type, look, stop);
    // While it is told, the focus is nowhere yet.
    plot.addEventListener("focusout", () => requestAnimationFrame(look), stop);
    const opened = new MutationObserver(look);
    opened.observe(plot, { subtree: true, attributeFilter: ["data-open"] });
    return () => {
      stop.abort();
      opened.disconnect();
    };
  }, [canvasRef, painterRef]);

  return <canvas ref={canvasRef} aria-hidden className={CANVAS} />;
}

type Part = { name: string; text: string };
/** How wide the label of a part is, in pixels. */
const TIP = 148;

/** The ring of `DottedRing`, and the small label of the part that is pointed at. */
export function RingCanvas({
  shares,
  radius,
  hole,
  parts,
  title,
}: {
  shares: number[];
  /** In squares. */
  radius: number;
  hole: number;
  parts: Part[];
  title: string;
}) {
  const [tip, setTip] = useState<{ at: number; x: number; y: number }>();
  const { canvasRef, painterRef } = useDots(
    (canvas) => paintDots(canvas, drawRing(shares, radius, hole), shares.length, RING_TAKES),
    `${shares.join()} ${radius} ${hole}`,
  );

  /** The part below the pointer. */
  function look({ clientX, clientY, currentTarget }: React.PointerEvent<HTMLElement>) {
    const { left, top, width, height } = currentTarget.getBoundingClientRect();
    const [x, y] = [clientX - left, clientY - top];
    const { out, turn } = polar((x - width / 2) / SQUARE, (y - height / 2) / SQUARE);
    const total = shares.reduce((sum, share) => sum + share, 0);
    let end = 0;
    const at = partAt(turn, shares.map((share) => (end += share / total)));
    const on = out >= hole && out <= radius + 1;
    painterRef.current?.point(on ? at : undefined);
    // Beside the pointer, away from the middle, where the number is; and on the screen.
    const beside = x < width / 2 ? Math.max(x - 12 - TIP, 8 - left) : Math.min(x + 12, window.innerWidth - 8 - TIP - left);
    setTip(on ? { at, x: beside, y } : undefined);
  }
  const away = () => {
    painterRef.current?.point(undefined);
    setTip(undefined);
  };

  const part = tip && parts[tip.at];
  return (
    <div className="absolute inset-0" onPointerMove={look} onPointerDown={look} onPointerLeave={away}>
      <canvas ref={canvasRef} aria-hidden className={CANVAS} />
      {part && (
        <div
          aria-hidden
          data-ring-label=""
          className="chart-tip absolute z-10 -translate-y-1/2"
          style={{ left: tip.x, top: tip.y, width: TIP }}
        >
          <TipBody title={title} name={part.name} text={part.text} pale={tip.at > 0} />
        </div>
      )}
    </div>
  );
}
