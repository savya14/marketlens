import { describe, expect, it } from "vitest";

import { barPath, isSet, pathOf, PERIOD, ringPaths } from "@/lib/dither";

/** The squares that a path draws, row by row. */
function squaresOf(path: string): Set<string> {
  const squares = new Set<string>();
  let [x, y] = [0, 0];
  for (const [, how, a, b, length] of path.matchAll(/([Mm])(\d+) ([\d.]+)h(\d+)/g)) {
    [x, y] = how === "M" ? [Number(a), Math.floor(Number(b))] : [x + Number(a), y];
    for (const end = x + Number(length); x < end; x++) squares.add(`${x} ${y}`);
  }
  return squares;
}
const field = Array.from({ length: PERIOD ** 2 }, (_, at) => [at % PERIOD, Math.floor(at / PERIOD)] as const);

describe("shapes of small squares", () => {
  it("sets as many squares as the share says", () => {
    for (const [share, count] of [[0, 0], [0.25, 4], [0.5, 8], [1, 16]] as const)
      expect(field.filter(([x, y]) => isSet(x, y, share))).toHaveLength(count);
  });

  it("writes every run of a field, also two in one row", () => {
    const on = (x: number, y: number) => (y === 0 ? x !== 2 : y === 1 && x === 3);
    expect(pathOf(4, 3, on)).toBe("M0 0.5h2m1 0h1M3 1.5h1");
    expect([...squaresOf(pathOf(4, 3, on))]).toEqual(["0 0", "1 0", "3 0", "3 1"]);
  });

  it("fills a bar at its foot and leaves its top almost empty", () => {
    const squares = squaresOf(barPath(80));
    const inRows = (from: number, to: number) => [...squares].filter((each) => {
      const y = Number(each.split(" ")[1]);
      return y >= from && y < to;
    }).length;
    expect(inRows(76, 80)).toBe(16);
    expect(inRows(0, 4)).toBe(0);
    const shades = [0, 20, 40, 60].map((from) => inRows(from, from + 20));
    expect(shades).toEqual([...shades].sort((a, b) => a - b));
  });

  it("gives each part of a ring the share of its squares, and no square to two parts", () => {
    const [large, small] = ringPaths([9, 1], 100, 30).map(({ all }) => squaresOf(all)) as [Set<string>, Set<string>];
    expect([...large].filter((each) => small.has(each))).toEqual([]);
    expect(small.size / (small.size + large.size)).toBeCloseTo(0.1, 2);
    // Clockwise from the top: the last part lies left of the middle.
    expect([...small].every((each) => Number(each.split(" ")[0]) < 50)).toBe(true);
  });

  it("draws the dots of a part only inside of it", () => {
    for (const { all, dots } of ringPaths([2, 1], 60, 18)) {
      const inside = squaresOf(all);
      expect([...squaresOf(dots)].every((each) => inside.has(each))).toBe(true);
    }
  });
});
