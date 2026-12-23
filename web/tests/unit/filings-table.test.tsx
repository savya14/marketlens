import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";

import { FilingsTable } from "@/components/filings-table";

const filing = {
  accession_no: "0001045810-25-000023",
  ticker: "NVDA",
  company_name: "NVIDIA CORP",
  form_type: "10-K",
  filing_date: "2025-02-26",
  period_of_report: "2025-01-26",
  fiscal_year: 2025,
  fiscal_period: "FY",
  parse_status: "ok" as const,
  sec_url: "https://www.sec.gov/original",
};

describe("FilingsTable", () => {
  it("links to our viewer, and names the day and the period", () => {
    const html = renderToStaticMarkup(<FilingsTable filings={[filing]} narrow />);

    expect(html).toContain('href="/filings/0001045810-25-000023"');
    expect(html).toContain("Feb 26, 2025");
    expect(html).toContain("FY2025");
    expect(html).not.toContain("NVIDIA CORP"); // there is room for the ticker only
  });

  it("names the company and links to the original where there is room", () => {
    const html = renderToStaticMarkup(<FilingsTable filings={[filing]} />);

    expect(html).toContain('href="/companies/NVDA"');
    expect(html).toContain('href="https://www.sec.gov/original"');
    expect(html).toContain("NVIDIA CORP");
  });

  it("has one heading for all filings of a day", () => {
    const same = { ...filing, accession_no: "0000320193-25-000001", ticker: "AAPL" };
    const older = { ...filing, accession_no: "0000909832-25-000002", filing_date: "2025-02-25" };

    const html = renderToStaticMarkup(<FilingsTable filings={[filing, same, older]} narrow />);

    expect(
      [...html.matchAll(/scope="rowgroup" rowSpan="(\d)"[^>]*>([^<]*)</g)].map(
        ([, rows, day]) => [day, rows],
      ),
    ).toEqual([
      ["Feb 26, 2025", "2"],
      ["Feb 25, 2025", "1"],
    ]);
  });

  it("leads to sec.gov for a form whose text we do not have", () => {
    const current = { ...filing, form_type: "8-K", fiscal_year: null, fiscal_period: null };

    const html = renderToStaticMarkup(<FilingsTable filings={[current]} />);

    expect(html).not.toContain('href="/filings/');
    expect(html).not.toContain("Fiscal period");
    expect(html).toContain('aria-label="NVDA 8-K filed Feb 26, 2025, on sec.gov"');
  });

  it("shows a dash for a period that is not known", () => {
    const unknown = { ...filing, period_of_report: null, fiscal_year: null, fiscal_period: null };

    const html = renderToStaticMarkup(<FilingsTable filings={[unknown]} />);

    expect(html.match(/—/g)).toHaveLength(2);
  });

  it("says so when there are none", () => {
    expect(renderToStaticMarkup(<FilingsTable filings={[]} />)).toContain("No filings yet");
  });
});
