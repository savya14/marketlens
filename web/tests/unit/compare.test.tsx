import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";

import { ComparisonChart } from "@/components/comparison-chart";
import { ComparisonTable } from "@/components/comparison-table";
import { ComparisonView } from "@/components/comparison-view";
import {
  assignSlots,
  bySector,
  comparisonQuery,
  comparisonWith,
  differMuch,
  firstCompared,
  peersOf,
  readComparison,
  comparisonTitle,
  leftOut,
} from "@/lib/compare";
import { queryWith } from "@/lib/query";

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
    const query = queryWith("?sector=energy", comparisonQuery(choice));

    expect(query).toBe("?sector=energy&tickers=NVDA,BRK-B&metric=net_income&period=quarterly");
    expect(read(query)).toEqual(choice);
    expect(queryWith("", comparisonQuery({ tickers: [], metric: "revenue", period: "annual" }))).toBe("");
  });

  it("keeps what the page begins with when the address says nothing, also in the address", () => {
    const start = { tickers: ["AAPL", "NVDA"], metric: "net_income", period: "annual" as const };

    expect(readComparison(new URLSearchParams(), known, start)).toEqual({ ...start, focus: undefined });
    expect(queryWith("", comparisonQuery(start, start))).toBe("");
    expect(queryWith("", comparisonQuery({ ...start, tickers: [] }, start))).toBe("?tickers=");
    expect(readComparison(new URLSearchParams("tickers="), known, start).tickers).toEqual([]);
  });

  it("stands out the company that the visitor came from", () => {
    const address = comparisonWith("COST", ["NVDA", "AAPL"]);

    expect(address).toBe("/compare?tickers=COST,NVDA,AAPL&focus=COST");
    expect(read(address.split("?")[1] ?? "")).toMatchObject({ tickers: ["COST", "NVDA", "AAPL"], focus: "COST" });
    expect(read("tickers=NVDA&focus=COST").focus).toBeUndefined();
  });
});

describe("what an address asks for and the chart does not show", () => {
  const known = { tickers: ["AAPL", "AMZN", "GOOGL", "KO", "MSFT", "NVDA", "V"], metrics: ["revenue", "cash"] };
  const left = (query: string) => leftOut(new URLSearchParams(query), known);

  it("is said, each with its reason", () => {
    expect(left("tickers=uber,AAPL")).toEqual(["We don't have Uber."]);
    expect(left("tickers=XX,YY,AAPL")).toEqual(["We don't have XX and YY."]);
    expect(left("tickers=AAPL,AMZN,GOOGL,KO,MSFT,NVDA")).toEqual(["Five companies at most, so NVIDIA is left out."]);
    expect(left("tickers=AAPL,AMZN,GOOGL,KO,MSFT,NVDA,V")).toEqual([
      "Five companies at most, so NVIDIA and Visa are left out.",
    ]);
    expect(left("metric=capex")).toEqual(["This chart does not have Capex."]);
  });

  it("is nothing for an address that the chart follows", () => {
    for (const query of ["", "tickers=", "tickers=AAPL,aapl,KO&metric=cash&period=quarterly"]) expect(left(query)).toEqual([]);
  });
});

describe("the title of a comparison", () => {
  it("has the metric as it is written in a sentence", () => {
    expect(["net_income", "rnd_expense", "eps_diluted"].map(comparisonTitle)).toEqual([
      "Compare companies: net income",
      "Compare companies: R&D",
      "Compare companies: EPS (diluted)",
    ]);
  });
});

describe("the companies of a comparison at first", () => {
  it("are five that everybody knows, as far as they are there", () => {
    const listed = ["AAPL", "AMZN", "COST", "GOOGL", "MSFT", "NVDA"].map((ticker) => ({ ticker }));
    expect(firstCompared(listed)).toEqual(["AAPL", "AMZN", "GOOGL", "MSFT", "NVDA"]);
    expect(firstCompared([{ ticker: "COST" }, { ticker: "DE" }])).toEqual(["COST", "DE"]);
  });

  it("are the largest others of the same sector on the page of a company", () => {
    const listed = [
      { ticker: "A", sector: "Tech" },
      { ticker: "B", sector: "Tech" },
      { ticker: "C", sector: "Tech" },
      { ticker: "D", sector: "Energy" },
      { ticker: "E", sector: null },
    ];
    const revenue: Record<string, string> = { A: "9000000000", B: "10000000000", C: "2" };
    expect(peersOf("C", listed, (ticker) => revenue[ticker])).toEqual(["B", "A"]);
    expect(peersOf("D", listed, () => undefined)).toEqual([]);
    expect(peersOf("E", listed, () => undefined)).toEqual([]);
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
    const html = renderToStaticMarkup(
      <ComparisonView
        companies={[{ ticker: "JPM", name: null, sector: "Financials" }]}
        start={{ tickers: ["JPM"], metric: "gross_profit", period: "annual" }}
        inPage={{ JPM: { annual: [{ metric: "gross_profit", label: "Gross profit", unit: "USD", values: [] }], quarterly: [] } }}
        metrics={[{ metric: "gross_profit", href: "/compare/gross_profit" }]}
        address="query"
      />,
    );

    expect(html).toMatch(/None of these companies/);
    expect(html).not.toContain("<table");
  });
});
