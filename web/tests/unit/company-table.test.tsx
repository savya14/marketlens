import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";

import { CompanyTable } from "@/components/company-table";

const nvidia = {
  ticker: "NVDA",
  name: "NVIDIA CORP",
  cik: "0001045810",
  sector: "Information Technology",
  industry: null,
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
    const unnamed = { ...nvidia, ticker: "AAA", name: null, sector: null };

    const html = renderToStaticMarkup(<CompanyTable companies={[nvidia, unnamed]} />);

    expect(rows(html)).toEqual([
      ["NVDA", "NVIDIA CORP", "Information Technology"],
      ["AAA", "—", "—"],
    ]);
    expect(html).toContain('href="/companies/NVDA"');
  });

  it("escapes a name, which comes from outside", () => {
    const html = renderToStaticMarkup(
      <CompanyTable companies={[{ ...nvidia, name: "<script>x</script>" }]} />,
    );

    expect(html).not.toContain("<script>");
  });

  it("says so when no company is left", () => {
    const html = renderToStaticMarkup(<CompanyTable companies={[]} />);

    expect(html).toContain("No company matches");
    expect(html).not.toContain("<table");
  });
});
