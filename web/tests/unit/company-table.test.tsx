import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";

import { CompanySearch } from "@/components/company-search";
import { CompaniesBySector, CompanyTable } from "@/components/company-table";

import { metricValue } from "./values";

const nvidia = {
  ticker: "NVDA",
  name: "NVIDIA CORP",
  cik: "0001045810",
  sector: "Information Technology",
  industry: "Semiconductors",
  exchange: null,
};

/** The text of the parts of each body row, one for every link and line. */
function rows(html: string): string[][] {
  const body = html.split("<tbody")[1] ?? "";
  return [...body.matchAll(/<tr.*?<\/tr>/g)].map(([row]) =>
    row
      .split(/<[^>]*>/)
      .map((text) => text.trim())
      .filter(Boolean),
  );
}

describe("CompanyTable", () => {
  const unnamed = { ...nvidia, ticker: "AAA", name: null, sector: null, industry: null };

  it("shows a row per company, in the order given, and a dash for what is missing", () => {
    const html = renderToStaticMarkup(<CompanyTable companies={[nvidia, unnamed]} />);

    expect(rows(html)).toEqual([
      ["NVDA", "NVIDIA CORP", "Semiconductors", "Information Technology"],
      ["AAA", "—", "—", "—"],
    ]);
    expect(html).toContain('href="/companies/NVDA"');
    expect(html).not.toContain("Revenue"); // it could not be had, which is not the same as none
  });

  it("has the newest revenue with its year and its receipt", () => {
    const html = renderToStaticMarkup(
      <CompanyTable
        companies={[nvidia, unnamed]}
        revenues={{ NVDA: metricValue() }}
        reports={new Set(["0001045810-25-000023"])}
        oneSector
      />,
    );

    expect(rows(html)).toEqual([
      ["NVDA", "NVIDIA CORP", "Semiconductors", "$130.5 billion", "FY2025"],
      ["AAA", "—", "—", "—"],
    ]);
    expect(html).toContain('href="https://www.sec.gov/source"');
    expect(html).toContain("/filings/0001045810-25-000023"); // "Read it here", in the receipt
    expect(html).not.toContain(">Sector<");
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
    expect(html).toMatch(/aria-sort="descending".*?Company.*?<\/button>/);
  });
});

describe("CompaniesBySector", () => {
  it("has a heading over the rows of each sector, which leads to only those", () => {
    const companies = [
      nvidia,
      { ...nvidia, ticker: "ABBV", sector: "Health Care" },
      { ...nvidia, ticker: "AAPL" },
      { ...nvidia, ticker: "GEV", sector: null },
    ];

    const html = renderToStaticMarkup(<CompaniesBySector companies={companies} />);

    expect(html.match(/<th[^>]* scope="row"/g)).toHaveLength(companies.length);
    expect(
      [...html.matchAll(/scope="rowgroup" rowSpan="(\d)"[^>]*>(.*?)<\/th>/g)].map(
        ([, members, sector = ""]) => [sector.replace(/<[^>]*>/g, ""), members],
      ),
    ).toEqual([
      ["Health Care", "1"],
      ["Information Technology", "2"],
      ["No sector known", "1"],
    ]);
    expect(html).toContain('href="/?sector=health-care"');
  });
});

describe("CompanySearch", () => {
  it("has the companies under their sectors, or the list of one sector and a way back", () => {
    const all = renderToStaticMarkup(<CompanySearch companies={[nvidia]} />);
    expect(all).toContain('scope="rowgroup"');
    expect(all).toContain('aria-pressed="true"');

    const one = renderToStaticMarkup(<CompanySearch companies={[nvidia]} sector={nvidia.sector} />);
    expect(one).not.toContain('scope="rowgroup"');
    expect(one).toContain("One company in");
    expect(one).toMatch(/href="\/"[^>]*>Information Technology</);
  });

  it("says so when there are none yet", () => {
    const html = renderToStaticMarkup(<CompanySearch companies={[]} />);

    expect(html).toContain("No companies yet.");
    expect(html).not.toContain("<table");
  });
});
