import { describe, expect, it } from "vitest";

import {
  curve,
  type Examples,
  layoutOf,
  phasesOf,
  type Row,
  seen,
  SIZE,
  undrawn,
} from "@/showcase/lib/pipeline";
import { goneThrough, revealAt, sentenceOpacity, sentencesAt } from "@/showcase/lib/scroll";

import { metricValue } from "./values";

/** What a browser makes of one of our expressions when the front of the drawing is at `front`. */
function inCss(expression: string, front: number): number {
  const script = expression
    .replaceAll(/var\(--front, \d+\)/g, String(front))
    .replaceAll("calc", "")
    .replaceAll("* 1px", "")
    .replaceAll("clamp", "between");
  const between = (low: number, value: number, high: number) =>
    Math.min(Math.max(value, low), high);
  return new Function("between", `return ${script}`)(between);
}

describe("the track", () => {
  // At 1440 × 900 the section is 3,940 px high: a track of 4,480 less the window's width, and one height.
  const [top, room, view] = [4_000, 3_040, 1_440];

  it("moves one pixel for one pixel, and only while its section is on the stage", () => {
    expect(goneThrough(3_000, top, room)).toBe(0);
    expect(goneThrough(4_000, top, room)).toBe(0);
    expect(goneThrough(4_001, top, room)).toBe(1);
    expect(goneThrough(5_234.5, top, room)).toBe(1_234.5);
    expect(goneThrough(7_040, top, room)).toBe(room);
    expect(goneThrough(9_000, top, room)).toBe(room);
  });

  it("stands still when it fits into the window", () => {
    expect(goneThrough(5_000, top, -200)).toBe(0);
    expect(revealAt(0, 0, view)).toBe(view);
  });

  it("is drawn from a quarter of the window to its right edge", () => {
    expect(revealAt(0, room, view)).toBe(360);
    expect(revealAt(room / 2, room, view)).toBe(1_520 + 1_440 * 0.625);
    expect(revealAt(room, room, view)).toBe(room + view);
  });
});

describe("the two sentences", () => {
  // 220% of a window of 900 px, with a stage of one window in it.
  const at = (y: number) => sentencesAt(y, 1_300, 1_080, 900);

  it("start when their section is 35% of a window below the top, and end a quarter before it leaves", () => {
    expect(at(1_300 - 315)).toBe(0);
    expect(at(900)).toBe(0);
    expect(at(1_300 + 1_080 - 225)).toBe(1);
    expect(at(9_999)).toBe(1);
    expect(at((985 + 2_155) / 2)).toBeCloseTo(0.5);
  });

  it("light up one after the other", () => {
    expect([0, 0.1, 0.25, 0.5, 1].map((p) => sentenceOpacity(p, 0))).toEqual([0.15, 0.4, 1, 1, 1]);
    expect([0, 0.25, 0.5, 0.6, 0.75, 1].map((p) => sentenceOpacity(p, 1))).toEqual([
      0.15,
      0.15,
      0.15,
      expect.closeTo(0.4),
      1,
      1,
    ]);
  });

  it("are lit when there is no way to go", () => {
    expect(sentencesAt(0, 0, 0, 900)).toBe(1);
  });
});

describe("layoutOf", () => {
  const { lines, split, width } = layoutOf([2, 2, 5, 1]);

  it("has a line from every card to the next, a longer one between two frames", () => {
    expect(lines).toHaveLength(9);
    expect(lines[0]).toEqual({ from: 64 + 22 + 292, to: 64 + 22 + 348 });
    expect(lines.map(({ from, to }) => to - from)).toEqual([56, 122, 56, 122, 56, 56, 56, 56, 122]);
  });

  it("ends with the two ends and the same space as before the first frame", () => {
    expect(split.to - split.from).toBe(SIZE.inset + SIZE.away);
    expect(width).toBe(split.to + SIZE.end + SIZE.side);
  });
});

describe("the drawing of a line", () => {
  const line = { from: 378, to: 434 };

  it("follows the front, and is complete without a script", () => {
    expect([0, 378, 406, 434, 5_000].map((front) => inCss(undrawn(line), front))).toEqual([
      1, 1, 0.5, 0, 0,
    ]);
    expect(undrawn(line)).toContain("var(--front, 99999)");
  });

  it("lets a label come in over 40 units", () => {
    expect([90, 100, 120, 140, 200].map((front) => inCss(seen(100), front))).toEqual([
      0, 0, 0.5, 1, 1,
    ]);
  });

  it("leaves and arrives level where it bends", () => {
    expect(curve({ from: 10, to: 30 }, 5, 50)).toBe("M10 5C20 5 20 50 30 50");
  });
});

describe("the cards", () => {
  const revenue = metricValue({ fiscal_year: 2026, value: "215938000000" });
  const quarter = metricValue({
    fiscal_year: 2026,
    fiscal_period: "Q4",
    value: "68127000000",
    derivation: "fy_minus_9m",
  });
  const rowsOf = (examples: Examples, id: string): Row[] =>
    phasesOf(examples)
      .flatMap(({ steps }) => steps)
      .find((step) => step.id === id)?.rows ?? [];

  it("subtract only figures that give the stored quarter", () => {
    const company = "NVIDIA";
    expect(rowsOf({ company, revenue, quarter }, "quarter")).toEqual([
      { label: "The year", subject: { label: "Revenue", value: revenue, company } },
      { label: "− its first nine months", text: "147,811" },
      { label: "= the fourth quarter", subject: { label: "Revenue", value: quarter, company } },
    ]);
    const other = { ...quarter, value: "68127000001" };
    expect(rowsOf({ revenue, quarter: other }, "quarter")).toEqual([]);
    expect(rowsOf({ revenue: metricValue(), quarter }, "quarter")).toEqual([]);
  });

  it("show an example only for the value it was read for", () => {
    const split = metricValue({ fiscal_year: 2022, value: "0.385", split_factor: "10" });
    const restated = metricValue({ fiscal_year: 2018, value: "27524000000", restated: true });
    expect(rowsOf({ split }, "split").map(({ label }) => label)).toEqual([
      "In the filing",
      "Split 10 for 1",
      "Shown",
    ]);
    expect(rowsOf({ split: { ...split, split_factor: "20" } }, "split")).toEqual([]);
    expect(rowsOf({ restated }, "restated")).toHaveLength(3);
    expect(rowsOf({ restated: { ...restated, fiscal_year: 2019 } }, "restated")).toHaveLength(1);
  });

  it("are complete without any example", () => {
    const steps = phasesOf({}).flatMap((phase) => phase.steps);
    expect(steps).toHaveLength(10);
    for (const { question, rule } of steps) {
      expect(question).toMatch(/\?$/);
      expect(rule).toMatch(/\.$/);
    }
  });
});
