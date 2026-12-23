import { describe, expect, it } from "vitest";

import { barOf, depthOf, isFlow, middleOf, roundScale, scaleOf, stretches } from "@/lib/chart";
import { columnsOf, newestOf, timeline } from "@/lib/periods";

import { metricValue } from "./values";

const valued = (value: string) => metricValue({ value });
const inYear = (fiscal_year: number) => metricValue({ fiscal_year });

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
    [["215938000000"], [0, 100e9, 200e9, 300e9]],
    [["4.9", "0.17"], [0, 2, 4, 6]],
    [["-8805000000", "44982000000"], [-20e9, 0, 20e9, 40e9, 60e9]],
    [["-3270000000", "-1200000000"], [-4e9, -3e9, -2e9, -1e9, 0]],
    [["1000"], [0, 250, 500, 750, 1000]],
  ])("draws lines at round numbers for %j", (values, lines) => {
    const { low, high, ticks } = roundScale(values.map(valued));

    expect(ticks.map((tick) => tick || 0)).toEqual(lines);
    expect([low || 0, high || 0]).toEqual([lines[0], lines.at(-1)]);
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
