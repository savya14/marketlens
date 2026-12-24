import { type CSSProperties, type ReactNode, useId } from "react";

import { cn } from "@/lib/utils";

import { type Block, facesOf, type Point, shift, silhouette } from "../../lib/iso";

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

/**
 * A part that slides along an edge to its place, as a drawer does, when its card is seen. `from` is the way from that
 * place to where it begins. What it slides out of hides it: only what lies `within` that block of the room is drawn,
 * which is exact for a part that goes along one of its edges.
 */
export function Slide({
  from,
  after = 0,
  time = 600,
  within,
  children,
}: {
  from: Point;
  /** When it begins, and how long it takes, in milliseconds. */
  after?: number;
  time?: number;
  within?: Block;
  children: ReactNode;
}) {
  const id = useId();
  const way = { "--from": shift(from), "--after": `${after}ms`, "--time": `${time}ms` };
  const part = (
    <g className="slides" style={way as CSSProperties}>
      {children}
    </g>
  );
  if (!within) return part;
  const { x = 0, y = 0, z = 0, w, d, h } = within;
  // A little more than the block, for half of its lines.
  const room = { x: x - 0.7, y: y - 0.7, z: z - 0.7, w: w + 1.4, d: d + 1.4, h: h + 1.4 };
  return (
    <g clipPath={`url(#${id})`}>
      <clipPath id={id}>
        <path d={silhouette(room)} />
      </clipPath>
      {part}
    </g>
  );
}

/**
 * A piece that is set down on what is there already. All pieces need the same time for the same way, so one that comes
 * later is always above the one before it. A label has no way: it only appears.
 */
export function Place({ after, drop = 18, children }: { after: number; drop?: number; children: ReactNode }) {
  return (
    <g className="placed" style={{ "--after": `${Math.round(after)}ms`, "--drop": `${drop}px` } as CSSProperties}>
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
