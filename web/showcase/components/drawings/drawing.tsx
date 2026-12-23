import type { CSSProperties, ReactNode } from "react";

import { cn } from "@/lib/utils";

import { type Block, facesOf } from "../../lib/iso";

/** How much a drawing may grow in a large card. */
const LARGEST = 1.35;

/**
 * A drawing made of its number, on a faint isometric ground. It is decoration for a screen reader: the words of
 * the card say what was counted. It is as large as fits into its place.
 */
export function Drawing({
  size: [width, height],
  origin: [x, y],
  className,
  children,
}: {
  size: [width: number, height: number];
  /** Where the point 0, 0, 0 lies in it, from its upper left corner. */
  origin: [x: number, y: number];
  className?: string;
  children: ReactNode;
}) {
  return (
    <div
      aria-hidden
      className={cn("drawing", className)}
      style={{ "--wide": `${width * LARGEST}px`, "--high": `${height * LARGEST}px` } as CSSProperties}
    >
      <svg viewBox={`${-x} ${-y} ${width} ${height}`}>{children}</svg>
    </div>
  );
}

/** One of the parts that arrive one after the other. */
export function Part({
  at,
  how,
  children,
}: {
  at: number;
  how: "pop" | "drop";
  children: ReactNode;
}) {
  return (
    <g className={how} style={{ "--part": at } as CSSProperties}>
      {children}
    </g>
  );
}

/** A block with a light top and a shaded side; `top` is the class of another colour for its top. */
export function Solid({ block, top: colour }: { block: Block; top?: string }) {
  const { top, left, right } = facesOf(block);
  return (
    <>
      <path d={left} className="fill-well" />
      <path d={colour ? right : right + top} className="fill-card" />
      {colour && <path d={top} className={colour} />}
    </>
  );
}

/** What a part stands on: a plate with a little room around it. */
export const plate = (w: number, d: number, margin: number, h = 4): Block => ({
  x: -margin,
  y: -margin,
  z: -h,
  w: w + 2 * margin,
  d: d + 2 * margin,
  h,
});
