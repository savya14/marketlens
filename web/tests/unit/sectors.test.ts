import { readFileSync } from "node:fs";
import path from "node:path";

import { describe, expect, it } from "vitest";

import { plainText } from "@/lib/company";
import type { CompanyRow } from "@/lib/company-rows";
import { sectorPage } from "@/lib/search";

import { floorOf, halvesOf, leadersSentence, olderOf, standsOf, yearsOf } from "../../showcase/lib/sector-page";
import { ABOUT_SECTORS, WHAT_THEY_DO } from "../../showcase/lib/sectors";
import { metricValue } from "./values";

const universe = [
  ...readFileSync(path.join(import.meta.dirname, "../../../config/universe.yaml"), "utf8").matchAll(
    /ticker:\s*"?([A-Z-]+)"?.*?sector:\s*"?([^"}\n]+?)"?\s*[}\n]/gs,
  ),
].map(([, ticker = "", sector = ""]) => ({ ticker, sector }));

const row = (ticker: string, values: Record<string, string>) =>
  ({
    ticker,
    name: null,
    sector: "Energy",
    values: Object.fromEntries(Object.entries(values).map(([metric, value]) => [metric, metricValue({ value })])),
  }) as unknown as CompanyRow;

describe("the texts of the sectors", () => {
  it("say something about every sector and every company, and about no other", () => {
    expect(universe).toHaveLength(50);
    expect(Object.keys(ABOUT_SECTORS).sort()).toEqual([...new Set(universe.map(({ sector }) => sector))].sort());
    expect(Object.keys(WHAT_THEY_DO).sort()).toEqual(universe.map(({ ticker }) => ticker).sort());
  });

  it("have an address without spaces", () => {
    expect(sectorPage("Information Technology")).toBe("/sectors/information-technology");
  });
});

describe("the towers", () => {
  it("stand by size, and leave out who has no value", () => {
    const stands = standsOf([row("COP", { cash: "9" }), row("CVX", {}), row("MPC", { cash: "10" })], "cash");
    expect(stands.map(({ key, name }) => [key, name])).toEqual([
      ["MPC", "Marathon Petroleum"],
      ["COP", "ConocoPhillips"],
    ]);
  });

  it("do not compare a value from an earlier year, and say whose it is", () => {
    const old = row("MPC", { revenue: "5" });
    old.values.cash = metricValue({ value: "99", fiscal_year: 2020 });
    const rows = [old, row("COP", { revenue: "4", cash: "9" })];
    expect(standsOf(rows, "cash").map(({ key }) => key)).toEqual(["COP"]);
    expect(olderOf(rows, "cash")).toEqual([{ name: "Marathon Petroleum", year: "FY2020" }]);
    expect(olderOf(rows, "revenue")).toEqual([]);
  });

  it("are the years of a company that is alone, the newest first", () => {
    const years = [2023, 2025, 2024].map((fiscal_year) => metricValue({ fiscal_year }));
    expect(yearsOf(years).map(({ key }) => key)).toEqual(["FY2025", "FY2024", "FY2023"]);
  });

  it.each([
    [478_834_000_000, 50_000_000_000],
    [10_838_034_000, 1_000_000_000],
    [4_424_900_000_000, 500_000_000_000],
    [0, 1],
    [-5, 1],
  ])("have a round distance between the lines for %d", (largest, every) => {
    expect(floorOf(largest)).toBe(every);
  });
});

describe("the sentence about the largest", () => {
  it("names one company once, or two", () => {
    const [big, small] = [row("CVX", { revenue: "189000000000", net_income: "9000000000" }), row("COP", { revenue: "58000000000", net_income: "12000000000" })];
    expect(plainText(leadersSentence([big, small]))).toBe(
      "Chevron has the largest revenue here, $189.0 billion, and ConocoPhillips the largest net income, $12.0 billion.",
    );
    expect(plainText(leadersSentence([big, row("COP", { revenue: "1", net_income: "1" })]))).toBe(
      "Chevron has the largest revenue here, $189.0 billion, and also the largest net income, $9.0 billion.",
    );
  });

  it("is not said about one company, or without the values", () => {
    expect(leadersSentence([row("WELL", { revenue: "1", net_income: "1" })])).toBeNull();
    expect(leadersSentence([row("CVX", { revenue: "1" }), row("COP", {})])).toBeNull();
  });
});

it("no card is left alone in a row", () => {
  for (const cards of [2, 3, 4, 5, 6, 7, 10]) expect((cards - halvesOf(cards)) % 3).toBe(0);
  expect([3, 4, 5, 10].map(halvesOf)).toEqual([0, 4, 2, 4]);
});
