import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";

import { CompaniesBySector, CompanyTable } from "@/components/company-table";

const nvidia = {
  ticker: "NVDA",
  name: "NVIDIA CORP",
  cik: "0001045810",
  sector: "Information Technology",
  industry: "Semiconductors",
  exchange: null,
};

/** The text of each body row's cells. */
function rows(html: string): string[][] {
  const body = html.split("<tbody")[1] ?? "";
  return [...body.matchAll(/<tr.*?<\/tr>/g)].map(([row]) =>
    [...row.matchAll(/<td[^>]*>(.*?)<\/td>/g)].map(([, cell]) => (cell ?? "").replace(/<[^>]*>/g, "")),
  );
}

describe("CompanyTable", () => {
  it("shows a row per company, in the order given, and a dash for what is missing", () => {
    const unnamed = { ...nvidia, ticker: "AAA", name: null, sector: null, industry: null };

    const html = renderToStaticMarkup(<CompanyTable companies={[nvidia, unnamed]} />);

    expect(rows(html)).toEqual([
      ["NVDA", "NVIDIA CORP", "Information Technology", "Semiconductors"],
      ["AAA", "—", "—", "—"],
    ]);
    expect(html).toContain('href="/companies/NVDA"');
  });

  it("escapes a name, which comes from outside", () => {
    const html = renderToStaticMarkup(
      <CompanyTable companies={[{ ...nvidia, name: "<script>x</script>" }]} />,
    );

    expect(html).not.toContain("<script>");
  });

  it("names the direction of the column it is sorted by", () => {
    const html = renderToStaticMarkup(
      <CompanyTable companies={[nvidia]} sort={{ by: "name", down: true }} onSort={() => {}} />,
    );

    expect(html.match(/aria-sort/g)).toHaveLength(1);
    expect(html).toMatch(/aria-sort="descending"[^>]*><button[^>]*>Company/);
  });

  it("says so when no company is left", () => {
    const html = renderToStaticMarkup(<CompanyTable companies={[]} />);

    expect(html).toContain("No company matches");
    expect(html).not.toContain("<table");
  });
});

describe("CompaniesBySector", () => {
  it("has a row per company, and a heading over the rows of each sector", () => {
    const companies = [
      nvidia,
      { ...nvidia, ticker: "ABBV", sector: "Health Care" },
      { ...nvidia, ticker: "AAPL" },
      { ...nvidia, ticker: "GEV", sector: null },
    ];

    const html = renderToStaticMarkup(<CompaniesBySector companies={companies} />);

    expect(html.match(/<tr/g)).toHaveLength(companies.length + 1);
    expect(
      [...html.matchAll(/scope="rowgroup" rowSpan="(\d)"[^>]*><span[^>]*>([^<]*)</g)].map(
        ([, rows, sector]) => [sector, rows],
      ),
    ).toEqual([
      ["Health Care", "1"],
      ["Information Technology", "2"],
      ["No sector known", "1"],
    ]);
  });
});
