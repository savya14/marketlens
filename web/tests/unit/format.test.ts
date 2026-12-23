import { describe, expect, it } from "vitest";

import { formatCount, formatDate, formatExact, formatMonthDay, formatValue, unitLabel } from "@/lib/format";

describe("formatValue", () => {
  it.each([
    ["416161000000", "USD", "416,161"],
    ["-1500000", "USD", "-2"],
    ["-400000", "USD", "0"], // not "-0"
    ["14532259000", "shares", "14,532"],
    ["7.46", "USD/shares", "7.46"],
    ["0.235", "USD/shares", "0.235"],
    ["-3", "USD/shares", "-3.00"],
  ])("shows %s %s as %s", (value, unit, shown) => {
    expect(formatValue(value, unit)).toBe(shown);
  });

  it("is exact where a float is not", () => {
    // 2^53 + 1 millions: the nearest float is one less.
    expect(formatValue("9007199254740993000000", "USD")).toBe("9,007,199,254,740,993");
    expect(formatExact("123456789012345678901234.567891", "USD")).toBe(
      "123,456,789,012,345,678,901,234.567891 USD",
    );
  });

  it("writes a unit as people do", () => {
    expect(formatExact("0.385", "USD/shares")).toBe("0.385 USD per share");
    expect(formatExact("8255338887", "shares")).toBe("8,255,338,887 shares");
  });

  it("names the unit it uses", () => {
    expect(["USD", "shares", "USD/shares"].map(unitLabel)).toEqual([
      "$ millions",
      "millions of shares",
      "$ per share",
    ]);
  });
});

describe("dates", () => {
  it("does not move a date to the day before in a western time zone", () => {
    expect(formatDate("2026-12-18")).toBe("Dec 18, 2026");
    expect(formatMonthDay("0926")).toBe("September 26");
    expect(formatMonthDay("0229")).toBe("February 29");
  });

  it("groups thousands in a count", () => {
    expect(formatCount(110_756)).toBe("110,756");
  });
});
