import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";

import { ComparisonChart } from "@/components/comparison-chart";
import { ComparisonFigure } from "@/components/comparison-figure";
import { ComparisonTable } from "@/components/comparison-table";
import { assignSlots, bySector, comparisonUrl, differMuch, readComparison } from "@/lib/compare";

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

describe("the colours of the companies", () => {
  it("stay with a company when another one leaves, and a new one takes the free one", () => {
    const three = assignSlots({}, ["NVDA", "AAPL", "COST"]);
    expect(three).toEqual({ NVDA: 0, AAPL: 1, COST: 2 });

    const two = assignSlots(three, ["AAPL", "COST"]);
    expect(two).toEqual({ AAPL: 1, COST: 2 });
    expect(assignSlots(two, ["AAPL", "COST", "DE"])).toEqual({ AAPL: 1, COST: 2, DE: 0 });
  });
});

describe("companies of different size", () => {
  const company = (ticker: string, ...values: string[]) => ({
    ticker,
    name: null,
    values: values.map((value, at) => metricValue({ value, fiscal_year: 2021 + at })),
  });

  it("are found when one would lie flat on the axis of the other", () => {
    expect(differMuch([company("WMT", "600", "700"), company("PLD", "4", "5")])).toBe(true);
    expect(differMuch([company("AMZN", "600", "700"), company("NVDA", "27", "216")])).toBe(false);
  });

  it("counts a loss by its size, and leaves out a company without the metric", () => {
    expect(differMuch([company("BAC", "-700"), company("PLD", "5")])).toBe(true);
    expect(differMuch([company("BAC", "700"), company("JPM")])).toBe(false);
    expect(differMuch([])).toBe(false);
  });
});

describe("companies to begin with", () => {
  it("are those of a sector, at most five, and never one alone", () => {
    const listed = ["A", "B", "C", "D", "E", "F"].map((ticker) => ({ ticker, sector: "Tech" }));
    const others = [
      { ticker: "PLD", sector: "Real Estate" },
      { ticker: "JPM", sector: null },
    ];

    expect(bySector([...listed, ...others])).toEqual([
      { sector: "Tech", tickers: ["A", "B", "C", "D", "E"] },
    ]);
  });
});

describe("ComparisonChart", () => {
  const series = [
    { ticker: "NVDA", name: "NVIDIA CORP", values: [2024, 2025].map((year) => metricValue({ fiscal_year: year })) },
    { ticker: "JPM", name: null, values: [] },
  ];
  const about = { metric: "revenue", label: "Revenue", unit: "USD", period: "annual" as const };

  it("names each line at its end, and each point by its company", () => {
    const html = renderToStaticMarkup(
      <ComparisonChart comparison={{ ...about, series }} slots={{ NVDA: 0, JPM: 1 }} />,
    );

    expect(html).toContain("NVDA</text>");
    expect(html).not.toContain("JPM</text>"); // it has no line
    expect(html).toContain('aria-label="NVIDIA CORP FY2025: $130.5 billion"');
    expect(html.match(/tabindex="0"/g)).toHaveLength(1);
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

  it("is not there when no company reports the metric, and the page says so", () => {
    const series = [{ ticker: "JPM", name: null, values: [] }];

    const html = renderToStaticMarkup(
      <ComparisonFigure comparison={{ ...comparison, series }} slots={{ JPM: 0 }} />,
    );

    expect(html).toContain("None of these companies reports gross profit");
    expect(html).not.toContain("<table");
  });
});
