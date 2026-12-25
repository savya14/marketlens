import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";

import { CompanyBrowser } from "@/components/company-browser";
import { CompaniesBySector, CompanyTable } from "@/components/company-table";
import { rowOf } from "@/lib/company-rows";

import { metricValue } from "./values";

const nvidia = { ticker: "NVDA", name: "NVIDIA CORP", sector: "Information Technology" };
const unnamed = { ticker: "AAA", name: "<script>x</script>", sector: null };
const revenue = (...values: ReturnType<typeof metricValue>[]) => [
  { metric: "revenue", label: "Revenue", unit: "USD", values },
];
const reports = new Set(["0001045810-25-000023"]);
const METRICS = ["revenue", "cash"];
const text = (html: string) => html.replace(/<[^>]*>/g, "|").replace(/\|+/g, "|");

describe("a company in a list", () => {
  it("has the newest value of each metric, and its revenue from the oldest year on", () => {
    const row = rowOf(nvidia, revenue(metricValue(), metricValue({ fiscal_year: 2024, value: "60922000000" })), METRICS);

    expect(row.values.revenue?.fiscal_year).toBe(2025);
    expect(row.values.cash).toBeUndefined();
    expect(row.years).toEqual([
      { year: 2024, value: "60922000000" },
      { year: 2025, value: "130497000000" },
    ]);
    expect("stale" in row).toBe(false);
  });
});

describe("the table of all companies", () => {
  const table = (rows = [rowOf(nvidia, revenue(metricValue()), METRICS), rowOf(unnamed, [], METRICS)], more = {}) =>
    renderToStaticMarkup(
      <CompanyTable
        rows={rows}
        metrics={METRICS}
        narrow="revenue"
        sort={{ by: "revenue", down: true }}
        onSort={() => {}}
        reports={reports}
        {...more}
      />,
    );

  it("has a row for each company, the value with its receipt, and a dash for what is missing", () => {
    const html = table();

    expect(html.match(/<tr/g)).toHaveLength(3);
    expect(text(html)).toContain("NVIDIA");
    expect(html).toContain('href="/companies/NVDA"');
    expect(html).toContain('href="https://www.sec.gov/source"');
    expect(html).toContain("/filings/0001045810-25-000023"); // "Read it here", in the receipt
    expect(html).toContain("—");
  });

  it("escapes a name, which comes from outside", () => {
    expect(table()).not.toContain("<script>");
  });

  it("names the direction of the one column that it is sorted by", () => {
    const html = table();

    expect(html.match(/aria-sort="(ascending|descending)"/g)).toEqual(['aria-sort="descending"']);
  });

  it("says when a company was not refreshed today, and how old its data is", () => {
    const stale = rowOf(nvidia, revenue(metricValue()), METRICS, "2026-11-19");

    expect(text(table([stale]))).toMatch(/Not refreshed today.*Nov 19, 2026/);
  });

  it("shows no dashes while the values are on their way", () => {
    const html = table([rowOf(nvidia, [], METRICS)], { loading: true });

    expect(html).not.toContain("—");
  });
});

describe("the companies under their sectors", () => {
  it("have a heading for each sector, which leads to only those", () => {
    const companies = [
      nvidia,
      { ...nvidia, ticker: "ABBV", name: null, sector: "Health Care" },
      { ...nvidia, ticker: "AAPL", name: null },
      { ...nvidia, ticker: "ZZZ", name: null, sector: null },
    ].map((company) => rowOf(company, [], METRICS));

    const html = renderToStaticMarkup(<CompaniesBySector rows={companies} all={companies} list="/companies" reports={reports} />);

    expect(
      [...html.matchAll(/scope="rowgroup" rowSpan="(\d)"[^>]*>(.*?)<\/th>/g)].map(([, members, sector = ""]) => [
        sector.replace(/<[^>]*>/g, ""),
        members,
      ]),
    ).toEqual([
      ["Health Care", "1"],
      ["Information Technology", "2"],
      ["No sector known", "1"],
    ]);
    expect(html).toContain('href="/companies?sector=health-care"');
  });
});

describe("the list with its search", () => {
  it("has the companies in the page itself, also without JavaScript", () => {
    const html = renderToStaticMarkup(
      <CompanyBrowser rows={[rowOf(nvidia, revenue(metricValue()), METRICS)]} metrics={METRICS} list="/" />,
    );

    expect(html).toContain("NVIDIA");
    expect(html).toContain("https://www.sec.gov/source");
  });

  it("says so when there are none yet", () => {
    const html = renderToStaticMarkup(<CompanyBrowser rows={[]} list="/" />);

    expect(html).toContain("No companies yet.");
    expect(html).not.toContain("<table");
  });
});
