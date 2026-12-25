import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";

import { NothingFound, nothingFound } from "@/components/nothing-found";
import { COMPANY_NAMES } from "@/lib/company-names";
import { askedSector, companiesMeant, findCompanies, nextRow, oneErrorApart, sectorUrl, sortCompanies } from "@/lib/search";

const all = Object.keys(COMPANY_NAMES).map((ticker) => ({ ticker, name: null as string | null, sector: null as string | null }));
const found = (text: string) => findCompanies(all, text);
const tickers = (text: string) => found(text).map(({ company }) => company.ticker);

describe("the search for a company", () => {
  it("has all of them in their order while nothing is typed", () => {
    expect(tickers("")).toEqual(all.map(({ ticker }) => ticker));
    expect(tickers("  ")).toHaveLength(all.length);
  });

  it.each(["-", "...", "🍎"])("finds nothing for a text without a letter or a digit: %s", (text) => {
    expect(tickers(text)).toEqual([]);
  });

  it.each(["V", "MA", "GE", "SO"])("has the company with the ticker %s first", (ticker) => {
    expect(tickers(ticker.toLowerCase())[0]).toBe(ticker);
  });

  it("puts the ticker before its start, and that before a name", () => {
    expect(tickers("ma")[0]).toBe("MA");
    expect(tickers("ma").slice(1, 3).sort()).toEqual(["MPC", "TJX"]); // Marathon and Marshalls
    expect(tickers("ge")[0]).toBe("GE");
  });

  it("does not mind capitals, spaces, dots, hyphens, apostrophes and the word and", () => {
    for (const text of ["cocacola", "Coca Cola", "COCA-COLA", " coca.cola "]) expect(tickers(text)[0]).toBe("KO");
    for (const text of ["johnson&johnson", "johnson and johnson", "johnson johnson"]) {
      expect(tickers(text)[0]).toBe("JNJ");
    }
    expect(tickers("sams club")[0]).toBe("WMT");
    expect(tickers("sam’s club")[0]).toBe("WMT");
  });

  it.each([
    ["gogle", "GOOGL"],
    ["nvida", "NVDA"],
    ["amazn", "AMZN"],
    ["mircosoft", "MSFT"],
    ["wallmart", "WMT"],
    ["aple", "AAPL"],
  ])("forgives one typing error: %s", (text, ticker) => {
    expect(tickers(text)[0]).toBe(ticker);
  });

  it("does not guess at short words", () => {
    expect(tickers("vsa")).toEqual([]);
    expect(oneErrorApart("google", "gogle")).toBe(true);
    expect(oneErrorApart("google", "gooogel")).toBe(false);
    expect(oneErrorApart("apple", "apple")).toBe(false);
  });

  it("says which other name led to a company, and only then", () => {
    expect(found("google")[0]).toMatchObject({ company: { ticker: "GOOGL" }, also: "Google" });
    expect(found("alphabet")[0]?.also).toBeUndefined();
    expect(found("goog")[0]?.company.ticker).toBe("GOOGL");
  });
});

describe("an address that names a company", () => {
  const meant = (asked: string) => companiesMeant(all, asked).map(({ ticker }) => ticker);

  it.each([
    ["AAPL", "AAPL"],
    ["aapl", "AAPL"],
    ["WELL", "WELL"], // and not Wells Fargo, which we do not have
    ["BRK.B", "BRK-B"],
    ["google", "GOOGL"],
    ["GOOG", "GOOGL"],
  ])("means what the search means: %s", (asked, ticker) => {
    expect(meant(asked)[0]).toBe(ticker);
  });

  it("means nothing of ours when it names a company that we do not have, or none", () => {
    for (const asked of ["UBER", "F", "ORCL", "zzz", "", "-"]) expect(meant(asked)).toEqual([]);
  });

  it("means at most three", () => {
    expect(meant("m")).toHaveLength(3);
  });
});

describe("a search without a result", () => {
  const ours = [
    { ticker: "AMZN", name: null, sector: "Consumer Discretionary" },
    { ticker: "CAT", name: null, sector: "Industrials" },
    { ticker: "GE", name: null, sector: "Industrials" },
    { ticker: "RTX", name: null, sector: "Industrials" },
    { ticker: "DE", name: null, sector: "Industrials" },
  ];
  const page = (text: string) =>
    renderToStaticMarkup(
      <NothingFound text={text} companies={ours} all="See all 5" offer={(_, name) => <b>{name}</b>} />,
    );

  it.each(["Uber", "uber", "UBER"])("says that we do not have the company: %s", (text) => {
    expect(nothingFound(text, all)).toBe("We don't have Uber yet. MarketLens covers 50 US companies.");
  });

  it("knows the ones that people ask for", () => {
    for (const text of ["Disney", "Nike", "Oracle", "ExxonMobil", "Exxon"]) {
      expect(nothingFound(text, all)).toMatch(/^We don't have .+ yet\./);
      expect(tickers(text)).toEqual([]);
    }
    expect(tickers("tesla")).toEqual(["TSLA"]); // it is covered
  });

  it("offers up to three of the same sector, and the way to all", () => {
    const html = page("uber");
    expect(html).toContain("In the same sector:");
    expect(html.match(/<b>/g)).toHaveLength(3);
    expect(html).not.toContain("Amazon");
    expect(html).toContain("See all 5");
  });

  it("says that a company is chosen already, when only the list does not offer it", () => {
    expect(nothingFound("gogle", all)).toBe("Alphabet is here already.");
  });

  it("does not offer one of the same sector that is chosen", () => {
    const html = renderToStaticMarkup(
      <NothingFound text="uber" companies={ours} without={["CAT"]} offer={(_, name) => <b>{name}</b>} />,
    );
    expect(html).not.toContain("Caterpillar");
  });

  it("says no more than that for anything else", () => {
    expect(nothingFound(" zzz ", all)).toBe("Nothing found for “zzz”.");
    expect(page("zzz")).not.toContain("In the same sector");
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

describe("the order of a table of companies", () => {
  const listed = [
    { ticker: "AAPL", name: null, sector: "Information Technology" },
    { ticker: "ZZZ", name: "ZED CORP", sector: null },
    { ticker: "NVDA", name: null, sector: "Information Technology" },
    { ticker: "ABBV", name: null, sector: "Health Care" },
  ];
  const revenue: Record<string, string> = { AAPL: "478834000000", ABBV: "61160000000", ZZZ: "-5" };
  const order = (by: string, down: boolean) =>
    sortCompanies(listed, { by, down }, (ticker) => revenue[ticker]).map(({ ticker }) => ticker);

  it("goes by the readable names", () => {
    expect(order("name", false)).toEqual(["ABBV", "AAPL", "NVDA", "ZZZ"]);
    expect(order("name", true)).toEqual(["ZZZ", "NVDA", "AAPL", "ABBV"]);
  });

  it("puts what is missing last in both directions", () => {
    expect(order("revenue", true)).toEqual(["AAPL", "ABBV", "ZZZ", "NVDA"]);
    expect(order("revenue", false)).toEqual(["ZZZ", "ABBV", "AAPL", "NVDA"]);
    expect(order("sector", true).at(-1)).toBe("ZZZ");
    expect(order("sector", false).at(-1)).toBe("ZZZ");
  });
});

describe("a sector in the address", () => {
  const listed = [{ sector: null }, { sector: "Health Care" }, { sector: "Energy" }];

  it("has a name that can be read, on the page of the list, and is found again", () => {
    expect(sectorUrl("Health Care")).toBe("/?sector=health-care");
    expect(sectorUrl("Health Care", "/dashboard")).toBe("/dashboard?sector=health-care");
    expect(askedSector(listed, "health-care")).toBe("Health Care");
  });

  it("is no filter when no company is in it", () => {
    for (const asked of [undefined, null, "", "Health Care", "tulips", ["energy", "health-care"]]) {
      expect(askedSector(listed, asked)).toBeUndefined();
    }
  });
});
