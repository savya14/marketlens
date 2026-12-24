import { describe, expect, it } from "vitest";

import { companyTabs, fiscalYearEnd, plainText, quarterSentence, whyEmpty, yearSentence } from "@/lib/company";

import { metricValue } from "./values";

const revenue = (...values: ReturnType<typeof metricValue>[]) => [
  { metric: "revenue", label: "Revenue", unit: "USD", values },
];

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

const year = metricValue({ fiscal_year: 2025, period_end: "2025-12-31", value: "716924000000" });
const quarter = (changes: Parameters<typeof metricValue>[0]) =>
  metricValue({ fiscal_year: 2026, fiscal_period: "Q3", period_end: "2026-09-30", value: "201200000000", ...changes });

describe("the sentence about the newest year", () => {
  it("says what was reported, and when that year ended", () => {
    const older = metricValue({ fiscal_year: 2024, period_end: "2024-12-31" });
    expect(plainText(yearSentence("Amazon", revenue(older, year)))).toBe(
      "Amazon reported revenue of $716.9 billion for fiscal 2025, which ended Dec 31, 2025.",
    );
  });

  it("has a receipt for both of its figures", () => {
    const pieces = yearSentence("Amazon", revenue(year)) ?? [];
    expect(pieces.filter(({ value }) => value === year).map(({ text }) => text)).toEqual([
      "$716.9 billion",
      "Dec 31, 2025",
    ]);
  });

  it("is left out when there is no revenue of a whole year", () => {
    expect(yearSentence("X", [])).toBeNull();
    expect(yearSentence("X", revenue())).toBeNull();
    expect(yearSentence("X", revenue(quarter({})))).toBeNull();
  });
});

describe("the sentence about the newest quarter", () => {
  const annual = revenue(year);

  it("says when it ended and what its revenue was", () => {
    expect(plainText(quarterSentence(annual, revenue(quarter({}))))).toBe(
      "In its latest quarter, which ended Sep 30, 2026, revenue was $201.2 billion.",
    );
  });

  it("says so when the quarter was derived", () => {
    const derived = revenue(quarter({ fiscal_period: "Q2", derivation: "ytd_difference" }));
    expect(plainText(quarterSentence(annual, derived))).toMatch(
      /revenue was \$201\.2 billion, derived from longer periods\.$/,
    );
  });

  it("is left out for the last quarter of the year above, and without a quarter", () => {
    const fourth = quarter({ fiscal_year: 2025, fiscal_period: "Q4", period_end: "2025-12-31" });
    expect(quarterSentence(annual, revenue(fourth))).toBeNull();
    expect(quarterSentence(annual, revenue())).toBeNull();
    expect(quarterSentence(annual, [])).toBeNull();
  });

  it("does not call it the latest when a newer report is there", () => {
    const text = plainText(quarterSentence(annual, revenue(quarter({ period_end: "2026-03-31" })), "2026-09-30"));
    expect(text).toMatch(/^In the quarter that ended Mar 31, 2026,/);
    expect(text).toMatch(/not in our data yet\.$/);
  });

  it("never speaks of a change", () => {
    const text = plainText(quarterSentence(annual, revenue(quarter({}), quarter({ fiscal_period: "Q2" }))));
    expect(text).not.toMatch(/%|grew|rose|fell|up|down|more|less/);
  });
});

describe("a metric without a value", () => {
  it("says why", () => {
    expect(whyEmpty("capex", "annual", { other: [], older: [] })).toBe("Not in our data for this company");
    expect(whyEmpty("capex", "annual", { other: ["capex"], older: [] })).toBe("Only in its quarterly figures");
    expect(whyEmpty("capex", "quarterly", { other: ["capex"], older: [] })).toBe("Only in its yearly figures");
    expect(whyEmpty("capex", "annual", { other: [], older: ["capex"] })).toBe("Not in our data for these years");
  });
});

describe("the tabs of a company", () => {
  it("are its overview, its financials and a comparison", () => {
    expect(companyTabs("KO", "financials", "/compare?tickers=KO")).toEqual([
      { href: "/companies/KO", label: "Overview", current: false },
      { href: "/companies/KO/financials", label: "Financials", current: true },
      { href: "/compare?tickers=KO", label: "Compare" },
    ]);
  });
});
