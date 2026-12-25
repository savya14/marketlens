import { describe, expect, it } from "vitest";

import {
  barOf,
  depthOf,
  isFlow,
  lengthOf,
  middleOf,
  roundScale,
  scaleOf,
  shares,
  spread,
  stretches,
} from "@/lib/chart";
import { columnsOf, newestOf, timeline } from "@/lib/periods";

import { metricValue } from "./values";

const valued = (value: string) => metricValue({ value });
const inYear = (fiscal_year: number) => metricValue({ fiscal_year });

describe("a bar in a table", () => {
  it("is as long as its value beside the largest one", () => {
    const all = ["716900000000", "358450000000", "-5"];
    expect(all.map((value) => lengthOf(value, all))).toEqual([100, 50, 0]);
    expect(lengthOf("0", ["0"])).toBe(0);
  });
});

describe("the scale of a chart", () => {
  it("always has zero, so that a bar is as long as its value", () => {
    expect(scaleOf([valued("60922000000"), valued("130497000000")])).toEqual({
      low: 0,
      high: 130_497_000_000,
    });
    expect(scaleOf([valued("-3270000000"), valued("-100")])).toEqual({
      low: -3_270_000_000,
      high: 0,
    });
  });

  it("does not divide by nothing when there is nothing, or only zeros", () => {
    expect(scaleOf([])).toEqual({ low: 0, high: 1 });
    expect(depthOf(0, scaleOf([valued("0")]))).toBe(100);
  });

  it.each([
    [["215938000000"], [0, 50e9, 100e9, 150e9, 200e9, 250e9]],
    [["4.9", "0.17"], [0, 1, 2, 3, 4, 5]],
    [["-28805000000", "44982000000"], [-50e9, -25e9, 0, 25e9, 50e9]],
    [["29089000000"], [0, 10e9, 20e9, 30e9]],
    [["-3270000000", "-1200000000"], [-4e9, -3e9, -2e9, -1e9, 0]],
    [["1000"], [0, 250, 500, 750, 1000]],
  ])("draws lines at round numbers for %j", (values, lines) => {
    const { low, high, ticks } = roundScale(values.map(valued));

    expect(ticks.map((tick) => tick || 0)).toEqual(lines);
    expect([low || 0, high || 0]).toEqual([lines[0], lines.at(-1)]);
  });

  it("finds three to five steps for every range, and leaves less than half of the plot empty", () => {
    for (let at = 0; at < 2_000; at++) {
      const high = 1.013 ** at / 1e4;
      for (const share of [0, 1 / 1_000, 1 / 50, 1 / 7, 1 / 3, 1]) {
        // And the same upside down: a small gain among large losses.
        for (const [low, top] of [[-high * share, high], [-high, high * share]] as const) {
          const scale = roundScale([valued(`${low}`), valued(`${top}`)]);
          expect(scale.ticks.length).toBeGreaterThanOrEqual(4);
          expect(scale.ticks.length).toBeLessThanOrEqual(6);
          expect(scale.ticks.map((tick) => tick || 0)).toContain(0);
          expect(scale.low).toBeLessThanOrEqual(low * 0.999_999);
          expect(scale.high).toBeGreaterThanOrEqual(top * 0.999_999);
          expect((top - low) / (scale.high - scale.low)).toBeGreaterThan(0.5);
        }
      }
    }
  });

  it("gives a small loss among large profits only the room it needs, and no line of its own", () => {
    // Net income of Amazon in fiscal 2022, next to the largest of the five companies.
    const { low, high, ticks } = roundScale([valued("-2722000000"), valued("133749000000")]);

    expect(ticks).toEqual([0, 50e9, 100e9, 150e9]);
    expect(high).toBe(150e9);
    expect(low).toBeLessThan(-2_722_000_000);
    expect(low).toBeGreaterThan(-10e9);
  });

  it("puts a negative value below the line of zero", () => {
    const scale = scaleOf([valued("30"), valued("-10")]);

    expect(barOf(valued("30"), scale)).toEqual({ top: 0, height: 75 });
    expect(barOf(valued("-10"), scale)).toEqual({ top: 75, height: 25 });
    expect(barOf(valued("0"), scale)).toEqual({ top: 75, height: 0 });
  });
});

describe("the periods along a chart", () => {
  it("go from old to new, with an empty place for a year that nobody reported", () => {
    const places = timeline(columnsOf([[inYear(2022)], [inYear(2025), inYear(2023)]]));

    expect(places.map(({ label }) => label)).toEqual(["FY2022", "FY2023", "FY2024", "FY2025"]);
    expect(timeline([])).toEqual([]);
  });

  it("go on over the end of a fiscal year in quarters", () => {
    const from = metricValue({ fiscal_year: 2025, fiscal_period: "Q3" });
    const to = metricValue({ fiscal_year: 2026, fiscal_period: "Q2" });

    expect(timeline(columnsOf([[from, to]])).map(({ label }) => label)).toEqual([
      "Q3 FY2025",
      "Q4 FY2025",
      "Q1 FY2026",
      "Q2 FY2026",
    ]);
  });

  it("have the middle of their share of the width", () => {
    expect([0, 1, 2, 3].map((at) => middleOf(at, 4))).toEqual([12.5, 37.5, 62.5, 87.5]);
  });

  it("leave a gap in a line, and never a way through it", () => {
    const [a, b, d, e] = [inYear(2021), inYear(2022), inYear(2024), inYear(2025)];

    expect(stretches([a, b, undefined, d, e])).toEqual([
      [0, 1],
      [3, 4],
    ]);
    expect(stretches([undefined, b, undefined])).toEqual([]);
  });
});

describe("several lines in one chart", () => {
  it("have labels that do not cover each other and stay on the plot", () => {
    expect(spread([10, 50, 90], 6)).toEqual([10, 50, 90]);
    // A crowd opens to both sides of its middle, and one that is far away stays.
    expect(spread([50, 51, 52], 6)).toEqual([45, 51, 57]);
    expect(spread([50, 10, 51], 5)).toEqual([48, 10, 53]);
    expect(spread([0, 1], 6)).toEqual([0, 6]);
    expect(spread([98, 99, 100], 6)).toEqual([88, 94, 100]);
    expect(spread([99, 20, 98], 6)).toEqual([100, 20, 94]);
    expect(spread([], 6)).toEqual([]);
  });

  it("share the column of a period: the pointer finds the nearest point", () => {
    expect(shares([20, undefined, 80])).toEqual([
      { top: 0, height: 50 },
      { top: 0, height: 0 },
      { top: 50, height: 50 },
    ]);
    expect(shares([90, 30])).toEqual([
      { top: 60, height: 40 },
      { top: 0, height: 60 },
    ]);
    expect(shares([40])).toEqual([{ top: 0, height: 100 }]);
  });
});

describe("what a chart draws", () => {
  it("is bars for amounts of a period and points for balances", () => {
    expect(isFlow([metricValue()])).toBe(true);
    expect(isFlow([metricValue({ period_start: null })])).toBe(false);
  });

  it("has the newest value, wherever it is in the series", () => {
    expect(newestOf([inYear(2024), inYear(2026), inYear(2025)])?.fiscal_year).toBe(2026);
    expect(newestOf([])).toBeUndefined();
  });
});
