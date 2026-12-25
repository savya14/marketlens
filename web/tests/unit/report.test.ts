import { readFileSync } from "node:fs";
import { inflateSync } from "node:zlib";

import { describe, expect, it } from "vitest";

import { MARK } from "@/components/mark";
import type { CompanyRow } from "@/lib/company-rows";

import { Font, Pdf, shapeOf } from "../../showcase/lib/pdf";
import { reportName, writeReport } from "../../showcase/lib/report";
import { metricValue } from "./values";

const fontOf = (name: string, file: string) =>
  new Font(name, readFileSync(new URL(`../../showcase/film/${file}`, import.meta.url)));
const fonts = { display: fontOf("CalSans", "cal-sans.ttf"), text: fontOf("Figtree", "figtree-500.ttf") };

/** The commands of the pages, and how many pages there are. */
function read(file: Buffer) {
  const raw = file.toString("latin1");
  const drawn = [...raw.matchAll(/\/Length (\d+)>>\nstream\n/g)]
    .map((found) => {
      const from = found.index + found[0].length;
      return inflateSync(file.subarray(from, from + Number(found[1]))).toString("latin1");
    })
    .filter((text) => text.includes(" TJ ET"));
  return { raw, drawn, pages: raw.match(/\/Type\/Page\//g)!.length, links: [...raw.matchAll(/\/URI\/URI\((.*?)\)>>/g)].map(([, url]) => url) };
}
const asDrawn = (text: string, inColumn = false) =>
  [...text].map((sign) => `<${fonts.text.glyph(sign, inColumn).toString(16).padStart(4, "0")}>`).join("");

describe("the writer of PDF files", () => {
  it("has digits of one width for a column, and refuses a sign that the font does not have", () => {
    const wide = (text: string, inColumn: boolean) => fonts.text.measure(text, 10, inColumn);
    expect(wide("1,111.1", true)).toBeCloseTo(wide("8,888.8", true));
    expect(wide("1,111.1", false)).toBeLessThan(wide("8,888.8", false));
    expect(() => fonts.text.glyph("→")).toThrow('Figtree has no "→"');
  });

  it("draws our mark: every part begins where it ends, and the lens is round", () => {
    const parts = shapeOf(MARK.pages).split(" h");
    expect(parts).toHaveLength(4); // three pages, and nothing after the last one
    const numbers = shapeOf(MARK.lens).match(/-?[\d.]+(?= )/g)!.map(Number);
    expect([Math.min(...numbers), Math.max(...numbers)]).toEqual([28, 94]);
    expect(() => shapeOf("M0 0Q1 1 2 2")).toThrow();
  });

  it("knows where each of its parts begins", () => {
    const pdf = new Pdf({ title: "A (test)", subject: "–" });
    pdf.addPage();
    pdf.text("One", 40, 40, { font: fonts.text, size: 10, colour: "#000000" });
    const { raw } = read(pdf.finish());
    const table = Number(/startxref\n(\d+)/.exec(raw)![1]);
    expect(raw.slice(table, table + 4)).toBe("xref");
    const places = [...raw.slice(table).matchAll(/^(\d{10}) 00000 n/gm)].map(([, place]) => Number(place));
    places.forEach((place, at) => expect(raw.slice(place).startsWith(`${at + 1} 0 obj`)).toBe(true));
  });
});

describe("the report", () => {
  const row = (ticker: string, sector: string, values: CompanyRow["values"]): CompanyRow => ({ ticker, name: ticker, sector, values, years: [] });
  const source = (name: string) => ({ source_url: `https://www.sec.gov/${name}` });
  const rows = [
    row("AVGO", "Information Technology", {
      revenue: metricValue({ fiscal_year: 2026, period_end: "2026-11-01", value: "106500000000", ...source("a") }),
      net_income: metricValue({ fiscal_year: 2024, period_end: "2024-11-03", value: "-5900000000", ...source("b") }),
    }),
    row("CVX", "Energy", { revenue: metricValue({ value: "189000000000", ...source("c") }) }),
  ];
  const subject = { rows, metrics: ["revenue", "net_income"], checked: "2026-12-24" };

  it("links every value to its filing, and says so when one is of an older year", () => {
    const { drawn, links, pages } = read(writeReport(subject, fonts));
    expect(new Set(links.filter((url) => url!.includes("sec.gov")))).toEqual(new Set(["a", "b", "c"].map((name) => `https://www.sec.gov/${name}`)));
    expect(links).toContain("https://savya14.github.io/marketlens/companies/AVGO/");
    const all = drawn.join("\n");
    for (const text of ["106.5", "−5.9", "189.0"]) expect(all).toContain(asDrawn(text, true));
    for (const text of ["of FY2024", "Nov 1, 2026", "–", "Checked with the SEC on Dec 24, 2026"]) expect(all).toContain(`[${asDrawn(text)}]`);
    expect(pages).toBe(2);
  });

  it("has our sentence at the foot of every page", () => {
    const { drawn, pages } = read(writeReport(subject, fonts));
    expect(drawn).toHaveLength(pages);
    for (const page of drawn) expect(page).toContain(asDrawn("Research only, not investment advice."));
  });

  it("is about one sector too, with a name of its own", () => {
    const { drawn } = read(writeReport({ ...subject, sector: "Energy", rows: rows.slice(1) }, fonts));
    expect(drawn[0]).toContain(asDrawn("Oil and gas"));
    expect([reportName(), reportName("Real Estate")]).toEqual(["marketlens-report.pdf", "marketlens-report-real-estate.pdf"]);
  });
});
