import { describe, expect, it } from "vitest";

import { cellsPath, rowsOf } from "../../showcase/lib/cells";
import { COVERAGE, FIGURES, REPORTS } from "../../showcase/lib/measured";

/** How many cells an outline has, from the rectangles in it. */
function area(path: string): number {
  return [...path.matchAll(/M(\d+) (\d+)H(\d+)V(\d+)H\1Z/g)].reduce(
    (sum, [, left, top, right, bottom]) =>
      sum + (Number(right) - Number(left)) * (Number(bottom) - Number(top)),
    0,
  );
}

describe("a field of cells", () => {
  it("has as many cells as there are things, however they are divided into rows", () => {
    for (const columns of [10, 59, 118]) {
      for (const [from, to] of [[0, 1593], [398, 1593], [0, 398], [3, 5], [9, 11], [10, 20]] as const) {
        expect(area(cellsPath(from, to, columns)), `${from} to ${to} in ${columns}`).toBe(to - from);
      }
    }
  });

  it("starts where the part before it ended", () => {
    expect(cellsPath(0, 3, 10)).toBe("M0 0H3V1H0Z");
    expect(cellsPath(3, 12, 10)).toBe("M3 0H10V1H3ZM0 1H2V2H0Z");
    expect(cellsPath(5, 5, 10)).toBe("");
  });

  it("counts a row that is not full", () => {
    expect(rowsOf(1593, 59)).toBe(27);
    expect(rowsOf(1593, 118)).toBe(14);
  });
});

describe("the measurements", () => {
  it("are drawn with the numbers that are said", () => {
    const reports = REPORTS.parts.reduce((sum, { count }) => sum + count, 0);
    expect(reports.toLocaleString("en-US")).toBe(REPORTS.number);
    expect(FIGURES.count.toLocaleString("en-US")).toBe(FIGURES.number);
    for (const { number, percent, how } of COVERAGE) {
      expect(`${percent.toFixed(1)}%`).toBe(number);
      const [, found = "", all = ""] = /^([\d,]+) of ([\d,]+)\./.exec(how) ?? [];
      const share = (Number(found.replace(",", "")) / Number(all.replace(",", ""))) * 100;
      expect(share.toFixed(1)).toBe(percent.toFixed(1));
    }
  });
});
