/**
 * Shapes made of small squares. The share of squares that are strong goes from none to all, and the order in which they
 * become strong is the one of Bayer, so that every shade is an even pattern. For a page without JavaScript the squares
 * are drawn as short lines of the height 1, one path for a whole shape.
 */

/** The order in which the squares of a field of 4 by 4 are set (B. E. Bayer, 1973). */
const ORDER = [
  [0, 8, 2, 10],
  [12, 4, 14, 6],
  [3, 11, 1, 9],
  [15, 7, 13, 5],
] as const;

/** How many squares it takes until the pattern repeats. */
export const PERIOD = 4;

/** Whether the square at this place is set when `share` of all squares are, from 0 to 1. */
export function isSet(x: number, y: number, share: number): boolean {
  const order = ORDER[y % PERIOD as 0]![x % PERIOD as 0]!;
  return share * PERIOD ** 2 > order + 0.5;
}

/** How strong a set square is at the pale end of a shape. At the other end it is 1. */
export const PALEST = 0.3;
/** What a square that is not set has of that. */
export const UNSET = 0.4;
/** How many squares a part of a ring comes out when it is pointed at. */
export const LIFTED = 3;

/** How strong a square is: `depth` goes from the pale end, 0, to the strong one, 1. `light` is the pointer's. */
export function shadeOf(x: number, y: number, depth: number, light = 0): number {
  const strength = (PALEST + (1 - PALEST) * depth) * (1 + 0.3 * light);
  return Math.min(1, isSet(x, y, depth + 0.14 * light) ? strength : strength * UNSET);
}

/** The squares of a field that are `on`, as one path: a line for each run of them. */
export function pathOf(width: number, height: number, on: (x: number, y: number) => boolean): string {
  let path = "";
  for (let y = 0; y < height; y++) {
    let end: number | undefined; // of the run before this one in the same row
    for (let x = 0; x < width; x++) {
      if (!on(x, y)) continue;
      const from = x;
      while (x < width && on(x, y)) x++;
      // From the end of the last run only the way to the next one: that keeps the page small.
      path += end === undefined ? `M${from} ${y}.5h${x - from}` : `m${from - end} 0h${x - from}`;
      end = x;
    }
  }
  return path;
}

/** The set squares of a bar of so many rows, one period of them, to be repeated aside. */
export function barPath(rows: number): string {
  return pathOf(PERIOD, rows, (x, y) => isSet(x, y, y / Math.max(1, rows - 1)));
}

export type Slice = { all: string; dots: string };

/** The parts of a ring, clockwise from the top: each with all of its squares, and with those that are set. */
export function ringPaths(shares: number[], size: number, hole: number): Slice[] {
  const middle = size / 2;
  const total = shares.reduce((sum, share) => sum + share, 0) || 1;
  let end = 0;
  const ends = shares.map((share) => (end += share / total));
  /** Which part a square belongs to, and how far out it lies: 0 at the hole, 1 at the edge. */
  const placeOf = (x: number, y: number) => {
    const [dx, dy] = [x + 0.5 - middle, y + 0.5 - middle];
    const out = (Math.hypot(dx, dy) - hole) / (middle - hole);
    const turn = (Math.atan2(dx, -dy) / (2 * Math.PI) + 1) % 1;
    return { out, part: ends.findIndex((each, at) => turn < each || at === ends.length - 1) };
  };
  return shares.map((_, at) => {
    const inPart = (x: number, y: number) => {
      const { out, part } = placeOf(x, y);
      return part === at && out >= 0 && out <= 1 ? out : undefined;
    };
    return {
      all: pathOf(size, size, (x, y) => inPart(x, y) !== undefined),
      dots: pathOf(size, size, (x, y) => {
        const out = inPart(x, y);
        return out !== undefined && isSet(x, y, out);
      }),
    };
  });
}
