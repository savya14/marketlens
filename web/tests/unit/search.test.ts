import { describe, expect, it } from "vitest";

import { bestFirst, matchCompanies, nextRow, sortCompanies } from "@/lib/search";

const companies = [
  { ticker: "AAPL", name: "Apple Inc." },
  { ticker: "BRK-B", name: "BERKSHIRE HATHAWAY INC" },
  { ticker: "PLD", name: null },
].map((company) => ({ ...company, cik: "0", sector: null, industry: null, exchange: null }));

describe("matchCompanies", () => {
  it.each([
    ["", ["AAPL", "BRK-B", "PLD"]],
    ["  ", ["AAPL", "BRK-B", "PLD"]],
    ["aa", ["AAPL"]],
    ["PL", ["AAPL", "PLD"]], // the start of a ticker, or any part of a name
    [" hathaway ", ["BRK-B"]],
    ["RK-B", []], // not the start of a ticker
    ["inc.", ["AAPL"]], // the text as it is, not a pattern
    ["zzz", []],
  ])("finds for %j: %j", (text, tickers) => {
    expect(matchCompanies(companies, text).map((company) => company.ticker)).toEqual(tickers);
  });
});

describe("bestFirst", () => {
  const listed = [
    { ticker: "ABBV", name: "AbbVie Inc." },
    { ticker: "CVX", name: "CHEVRON CORP" },
    { ticker: "GE", name: "GENERAL ELECTRIC CO" },
    { ticker: "GEV", name: "GE Vernova Inc." },
    { ticker: "V", name: "VISA INC." },
    { ticker: "VZ", name: "VERIZON COMMUNICATIONS INC" },
  ];

  it.each([
    ["v", ["V", "VZ", "GEV", "ABBV", "CVX"]], // the ticker, its start, a word of the name, the rest
    ["ge", ["GE", "GEV"]],
    ["visa", ["V"]],
    ["zzz", []],
  ])("has for %j: %j", (text, tickers) => {
    expect(bestFirst(listed, text).map(({ ticker }) => ticker)).toEqual(tickers);
  });

  it("keeps the order of the list while nothing is typed", () => {
    expect(bestFirst(listed, " ")).toEqual(listed);
  });
});

describe("the arrow keys in a list of companies", () => {
  it("go round, and begin at either end", () => {
    expect(nextRow(-1, "ArrowDown", 3)).toBe(0);
    expect(nextRow(2, "ArrowDown", 3)).toBe(0);
    expect(nextRow(-1, "ArrowUp", 3)).toBe(2);
    expect(nextRow(0, "ArrowUp", 3)).toBe(2);
    expect(nextRow(1, "a", 3)).toBe(1);
    expect(nextRow(1, "ArrowDown", 0)).toBe(-1);
  });
});

describe("sortCompanies", () => {
  const listed = [
    { ticker: "AAPL", name: "Apple Inc.", sector: "Information Technology" },
    { ticker: "GEV", name: null, sector: null },
    { ticker: "NVDA", name: "NVIDIA CORP", sector: "Information Technology" },
    { ticker: "ABBV", name: "AbbVie Inc.", sector: "Health Care" },
  ];
  const order = (sort: Parameters<typeof sortCompanies>[1]) =>
    sortCompanies(listed, sort).map(({ ticker }) => ticker);

  it("puts what is missing last in both directions, and keeps the tickers of a sector in order", () => {
    expect(order({ by: "name", down: false })).toEqual(["ABBV", "AAPL", "NVDA", "GEV"]);
    expect(order({ by: "name", down: true })).toEqual(["NVDA", "AAPL", "ABBV", "GEV"]);
    expect(order({ by: "sector", down: true })).toEqual(["AAPL", "NVDA", "ABBV", "GEV"]);
    expect(order({ by: "ticker", down: true })).toEqual(["NVDA", "GEV", "ABBV", "AAPL"]);
  });
});
