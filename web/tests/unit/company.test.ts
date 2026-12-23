import { describe, expect, it } from "vitest";

import { fiscalYearEnd, openingSentence } from "@/lib/company";

import { metricValue } from "./values";

const revenue = (...values: ReturnType<typeof metricValue>[]) => [
  { metric: "revenue", label: "Revenue", unit: "USD", values },
];
const read = (pieces: ReturnType<typeof openingSentence>) =>
  pieces?.map(({ text }) => text).join("");

describe("the day a fiscal year ends", () => {
  const years = (...ends: string[]) =>
    revenue(...ends.map((period_end, at) => metricValue({ fiscal_year: 2024 + at, period_end })));

  it("is the day of the SEC's record when all years ended on it", () => {
    expect(fiscalYearEnd("1231", years("2024-12-31", "2025-12-31"))).toBe("December 31");
    expect(fiscalYearEnd("1231", [])).toBe("December 31");
  });

  it("is only near it for a year of whole weeks", () => {
    expect(fiscalYearEnd("0131", years("2025-01-26", "2026-01-25"))).toBe("Around January 31");
    expect(fiscalYearEnd("0926", years("2025-09-27", "2026-09-26"))).toBe("Around September 26");
  });

  it("is not made up when the SEC has none", () => {
    expect(fiscalYearEnd(null, years("2025-12-31"))).toBeNull();
  });
});

describe("the sentence that opens a company's page", () => {
  const newest = metricValue({
    fiscal_year: 2026,
    period_end: "2026-01-25",
    value: "215938000000",
  });

  it("says what was reported for the newest fiscal year, and when that ended", () => {
    const pieces = openingSentence("NVIDIA CORP", revenue(metricValue(), newest));

    expect(read(pieces)).toBe(
      "NVIDIA CORP reported revenue of $215.9 billion for fiscal 2026, which ended Jan 25, 2026.",
    );
  });

  it("has a receipt for both numbers", () => {
    const pieces = openingSentence("NVIDIA CORP", revenue(newest)) ?? [];

    expect(pieces.filter(({ value }) => value).map(({ text }) => text)).toEqual([
      "$215.9 billion",
      "Jan 25, 2026",
    ]);
    expect(pieces.every(({ value }) => value === undefined || value === newest)).toBe(true);
  });

  it("is left out when there is no revenue of a whole year", () => {
    const quarter = metricValue({ fiscal_period: "Q1" });

    expect(openingSentence("X", [])).toBeNull();
    expect(openingSentence("X", revenue())).toBeNull();
    expect(openingSentence("X", revenue(quarter))).toBeNull();
  });
});
