import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";

import { ComparisonTable } from "@/components/comparison-table";
import { comparisonUrl, readComparison } from "@/lib/compare";

import { metricValue } from "./values";

const known = {
  tickers: ["AAPL", "BRK-B", "COST", "DE", "JPM", "NVDA"],
  metrics: ["revenue", "net_income"],
};

function read(query: string) {
  return readComparison(new URLSearchParams(query), known);
}

describe("the comparison in the URL", () => {
  it("reads the choice", () => {
    expect(read("tickers=NVDA,brk-b&metric=net_income&period=quarterly")).toEqual({
      tickers: ["NVDA", "BRK-B"],
      metric: "net_income",
      period: "quarterly",
    });
  });

  it("drops what the API would refuse", () => {
    expect(read("tickers=NVDA,,ZZZZ, nvda ,AAPL&metric=magic&period=daily")).toEqual({
      tickers: ["NVDA", "AAPL"],
      metric: "revenue",
      period: "annual",
    });
    expect(read("tickers=AAPL,BRK-B,COST,DE,JPM,NVDA").tickers).toHaveLength(5);
    expect(read("").tickers).toEqual([]);
  });

  it("writes it back, without the defaults", () => {
    const choice = { tickers: ["NVDA", "BRK-B"], metric: "net_income", period: "quarterly" as const };
    const url = comparisonUrl(choice);

    expect(url).toBe("/compare?tickers=NVDA,BRK-B&metric=net_income&period=quarterly");
    expect(read(url.split("?")[1] ?? "")).toEqual(choice);
    expect(comparisonUrl({ tickers: [], metric: "revenue", period: "annual" })).toBe("/compare");
  });
});

describe("ComparisonTable", () => {
  const comparison = {
    metric: "gross_profit",
    label: "Gross profit",
    unit: "USD",
    period: "annual" as const,
  };

  it("shows when each company's own period ended, and a dash for a company without it", () => {
    const apple = metricValue({ period_end: "2025-09-27", value: "195201000000" });
    const series = [
      { ticker: "NVDA", name: "NVIDIA CORP", values: [metricValue()] },
      { ticker: "AAPL", name: "Apple Inc.", values: [apple] },
      { ticker: "JPM", name: null, values: [] },
    ];

    const html = renderToStaticMarkup(<ComparisonTable comparison={{ ...comparison, series }} />);

    expect(html.match(/FY2025/g)).toHaveLength(1);
    expect(html).toContain("Jan 26, 2025");
    expect(html).toContain("Sep 27, 2025");
    expect(html.match(/—/g)).toHaveLength(1);
  });

  it("says so when no company reports the metric", () => {
    const series = [{ ticker: "JPM", name: null, values: [] }];

    const html = renderToStaticMarkup(<ComparisonTable comparison={{ ...comparison, series }} />);

    expect(html).toContain("None of these companies reports gross profit");
  });
});
