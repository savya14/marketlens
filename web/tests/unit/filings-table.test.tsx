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
  it("links to our viewer and to the original, and names the period", () => {
    const html = renderToStaticMarkup(<FilingsTable filings={[filing]} />);

    expect(html).toContain('href="/filings/0001045810-25-000023"');
    expect(html).toContain('href="https://www.sec.gov/original"');
    expect(html).toContain("Feb 26, 2025");
    expect(html).toContain("FY2025");
    expect(html).not.toContain("NVIDIA CORP"); // the page is already about one company
  });

  it("names the company in a list of several companies", () => {
    const html = renderToStaticMarkup(<FilingsTable filings={[filing]} withCompany />);

    expect(html).toContain('href="/companies/NVDA"');
    expect(html).toContain("NVIDIA CORP");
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
