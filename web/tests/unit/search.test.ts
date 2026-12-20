import { describe, expect, it } from "vitest";

import { matchCompanies } from "@/lib/search";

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
