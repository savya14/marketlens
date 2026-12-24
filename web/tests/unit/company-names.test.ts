import { readFileSync } from "node:fs";
import path from "node:path";

import { describe, expect, it } from "vitest";

import { NOT_COVERED } from "@/lib/companies-not-covered";
import { COMPANY_NAMES, companyName, nameAndTicker } from "@/lib/company-names";
import { findCompanies } from "@/lib/search";

const universe = [
  ...readFileSync(path.join(import.meta.dirname, "../../../config/universe.yaml"), "utf8").matchAll(
    /ticker:\s*"?([A-Z-]+)"?.*?sector:\s*"?([^"}\n]+?)"?\s*[}\n]/gs,
  ),
].map(([, ticker = "", sector = ""]) => ({ ticker, sector }));
const listed = universe.map(({ ticker }) => ({ ticker, name: null }));
const first = (text: string) => findCompanies(listed, text)[0]?.company.ticker;

/** What people type, by company: the readable names and the other names of the brief for this search. */
const TYPED: Record<string, string[]> = {
  NVDA: ["NVIDIA", "GeForce"],
  AAPL: ["Apple", "iPhone"],
  MSFT: ["Microsoft", "Windows", "Xbox", "LinkedIn", "GitHub", "Azure"],
  AVGO: ["Broadcom", "VMware"],
  MU: ["Micron", "Micron Technology"],
  AMD: ["AMD", "Advanced Micro Devices", "Ryzen"],
  INTC: ["Intel"],
  PLTR: ["Palantir"],
  CSCO: ["Cisco", "Webex", "Splunk"],
  LRCX: ["Lam Research", "Lam"],
  "BRK-B": ["Berkshire Hathaway", "BRK.B", "BRK B", "BRKB", "Geico"],
  JPM: ["JPMorgan Chase", "JP Morgan", "Chase"],
  V: ["Visa"],
  MA: ["Mastercard"],
  BAC: ["Bank of America", "BofA", "Merrill"],
  MS: ["Morgan Stanley"],
  GS: ["Goldman Sachs", "Goldman"],
  LLY: ["Eli Lilly", "Lilly"],
  JNJ: ["Johnson & Johnson", "J&J", "Johnson and Johnson"],
  ABBV: ["AbbVie"],
  MRK: ["Merck", "MSD"],
  UNH: ["UnitedHealth", "UnitedHealthcare", "Optum"],
  TMO: ["Thermo Fisher", "Thermo Fisher Scientific"],
  AMZN: ["Amazon", "AWS", "Whole Foods", "Twitch"],
  TSLA: ["Tesla"],
  HD: ["Home Depot"],
  MCD: ["McDonald's", "McDonalds"],
  TJX: ["TJX", "TJ Maxx", "Marshalls", "HomeGoods"],
  CAT: ["Caterpillar"],
  GE: ["GE Aerospace", "General Electric"],
  RTX: ["RTX", "Raytheon", "Pratt & Whitney", "Collins Aerospace"],
  DE: ["Deere", "John Deere"],
  ETN: ["Eaton"],
  WMT: ["Walmart", "Sam's Club"],
  COST: ["Costco"],
  KO: ["Coca-Cola", "Coke", "Coca Cola"],
  PG: ["Procter & Gamble", "P&G", "Gillette", "Pampers"],
  PM: ["Philip Morris International", "Philip Morris"],
  GOOGL: ["Alphabet", "Google", "YouTube", "Android", "GOOG"],
  META: ["Meta", "Facebook", "Instagram", "WhatsApp"],
  NFLX: ["Netflix"],
  VZ: ["Verizon"],
  CVX: ["Chevron"],
  COP: ["ConocoPhillips", "Conoco"],
  MPC: ["Marathon Petroleum", "Marathon"],
  NEE: ["NextEra Energy", "NextEra", "Florida Power & Light"],
  SO: ["Southern Company", "Georgia Power"],
  LIN: ["Linde"],
  NEM: ["Newmont"],
  WELL: ["Welltower"],
};

describe("the names of the companies", () => {
  it("reads all 50 companies of the universe", () => {
    expect(universe).toHaveLength(50);
    expect(Object.keys(TYPED).sort()).toEqual(universe.map(({ ticker }) => ticker).sort());
  });

  it("has every company of the universe, and no other", () => {
    expect(Object.keys(COMPANY_NAMES).sort()).toEqual(universe.map(({ ticker }) => ticker).sort());
  });

  it("leads from no name to two companies", () => {
    const names = Object.entries(COMPANY_NAMES).flatMap(([ticker, { name, also = [] }]) =>
      [name, ...also].map((each) => [each.toLowerCase(), ticker] as const),
    );
    const owners = new Map<string, Set<string>>();
    for (const [name, ticker] of names) owners.set(name, (owners.get(name) ?? new Set()).add(ticker));
    expect([...owners].filter(([, tickers]) => tickers.size > 1)).toEqual([]);
  });

  it.each(Object.entries(TYPED))("finds %s first by all of its names", (ticker, names) => {
    for (const name of names) {
      for (const typed of [name, name.toLowerCase(), name.toUpperCase()]) {
        expect([typed, first(typed)]).toEqual([typed, ticker]);
      }
    }
  });

  it("finds every company first by its ticker", () => {
    for (const { ticker } of universe) {
      expect([ticker, first(ticker.toLowerCase())]).toEqual([ticker, ticker]);
    }
  });

  it("shows the SEC's name for a company without an entry, and the ticker without any name", () => {
    expect(companyName("ZZZ", "ZED CORP")).toBe("ZED CORP");
    expect(companyName("ZZZ", null)).toBe("ZZZ");
    expect(companyName("NVDA", "NVIDIA CORP")).toBe("NVIDIA");
  });

  it("stands with its ticker in a title, but is not said twice", () => {
    expect(nameAndTicker("NVDA")).toBe("NVIDIA (NVDA)");
    expect(nameAndTicker("AMD", "ADVANCED MICRO DEVICES INC")).toBe("AMD");
    expect(nameAndTicker("ZZZ", "ZED CORP")).toBe("ZED CORP (ZZZ)");
  });
});

describe("the companies that we do not have", () => {
  it("are about a hundred, and none of them is one that we have", () => {
    const ours = new Set(universe.map(({ ticker }) => ticker));
    expect(NOT_COVERED.length).toBeGreaterThanOrEqual(100);
    expect(NOT_COVERED.filter(({ ticker }) => ours.has(ticker))).toEqual([]);
  });

  it("have tickers of their own, and the sectors of the universe", () => {
    const sectors = new Set(universe.map(({ sector }) => sector));
    expect(new Set(NOT_COVERED.map(({ ticker }) => ticker)).size).toBe(NOT_COVERED.length);
    expect(NOT_COVERED.filter(({ sector }) => !sectors.has(sector))).toEqual([]);
  });
});
