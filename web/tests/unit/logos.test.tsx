import { existsSync, readdirSync, readFileSync } from "node:fs";
import path from "node:path";
import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";

import { CompanyTile, FullLogo, logoSize } from "@/components/company-logo";
import { FULL_LOGOS } from "@/lib/logos/full";
import { SYMBOLS } from "@/lib/logos/symbols";

const LOGOS = path.join(import.meta.dirname, "../../lib/logos");
const universe = [
  ...readFileSync(path.join(import.meta.dirname, "../../../config/universe.yaml"), "utf8").matchAll(/ticker: ([\w-]+)/g),
].map(([, ticker]) => ticker);

describe("the logos", () => {
  it("are there for every company, and for no other", () => {
    expect(universe).toHaveLength(50);
    expect(Object.keys(FULL_LOGOS).sort()).toEqual([...universe].sort());
    for (const ticker of SYMBOLS) expect(universe).toContain(ticker);
    expect(new Set(SYMBOLS).size).toBe(SYMBOLS.length);
  });

  it("are only pictures: no script, and nothing from another site", () => {
    for (const file of readdirSync(path.join(LOGOS, "full")).filter((name) => name.endsWith(".svg"))) {
      const svg = readFileSync(path.join(LOGOS, "full", file), "utf8");
      expect(svg, file).toMatch(/viewBox="/);
      expect(svg, file).not.toMatch(/<script|<foreignObject|<image|<!ENTITY|\son\w+=|javascript:|href="(?!#)|url\((?!['"]?#)/i);
    }
  });

  it("say where they come from, and whose they are", () => {
    const sources = readFileSync(path.join(LOGOS, "SOURCES.md"), "utf8");
    for (const ticker of universe) expect(sources).toContain(`| ${ticker} | [`);
    expect(sources).toContain("trademarks of their owners");
    expect(existsSync(path.join(LOGOS, "symbols.webp"))).toBe(true);
  });

  it("look equally large, whether they are a square or a long word", () => {
    expect(logoSize(1)).toEqual({ width: 34, height: 34 });
    expect(logoSize(3)).toEqual({ width: 95, height: 32 });
    expect(logoSize(14)).toEqual({ width: 148, height: 11 });
  });

  it("stand on a tile, and a company with a long word has its first letter", () => {
    const tile = (ticker: string) => renderToStaticMarkup(<CompanyTile ticker={ticker} />);
    expect(tile(SYMBOLS[0]!)).toContain("background-position-x:0%");
    expect(tile(SYMBOLS.at(-1)!)).toContain("background-position-x:100%");
    expect(tile("JPM")).toContain("<span>J</span>");
    expect(tile("JPM")).toContain('aria-hidden="true"');
    expect(renderToStaticMarkup(<CompanyTile ticker="ZZZZ" name="Zebra Corp" />)).toContain("<span>Z</span>");
    expect(renderToStaticMarkup(<FullLogo ticker="ZZZZ" />)).toBe("");
  });
});
