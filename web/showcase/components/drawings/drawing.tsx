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
 * A part that slides along an edge, as a drawer does. It comes from `from` when its card is seen, and goes to `hover`
 * while the pointer is on the card; both are ways from the place where it rests. What it slides out of hides it: only
 * what lies `within` that block of the room is drawn, which is exact for a part that goes along one of its edges.
 */
export function Slide({
  from,
  hover,
  after = 0,
  time = 700,
  within,
  children,
}: {
  from?: Point;
  hover?: Point;
  /** When it begins, and how long it takes, in milliseconds. */
  after?: number;
  time?: number;
  within?: Block;
  children: ReactNode;
}) {
  const id = useId();
  const ways = {
    "--from": from && shift(from),
    "--hover": hover && shift(hover),
    "--after": `${after}ms`,
    "--time": `${time}ms`,
  };
  const part = (
    <g className={cn("slides", from && "slides-in", hover && "slides-on")} style={ways as CSSProperties}>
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

/** How long something falls from a height of 1, in milliseconds. From another height it is the root of that. */
const FALL = 95;

/**
 * A part that falls to its place. The time follows from the height, so of the sheets of a stack, which begin at the
 * same moment with room between them, the lowest lands first and none goes through another. A solid block bounces once.
 */
export function Fall({
  height,
  after = 0,
  bounces = false,
  children,
}: {
  height: number;
  after?: number;
  bounces?: boolean;
  children: ReactNode;
}) {
  const time = Math.round(FALL * Math.sqrt(height));
  return (
    <g
      className={bounces ? "falls bounces" : "falls"}
      style={{ "--height": `${height}px`, "--after": `${after}ms`, "--time": `${time}ms` } as CSSProperties}
    >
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
