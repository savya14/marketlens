import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";

import { FilingsTable } from "@/components/filings-table";
import { LatestFilings } from "@/components/latest-filings";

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
const same = { ...filing, accession_no: "0000320193-25-000001", ticker: "AAPL" };
const older = { ...filing, accession_no: "0000909832-25-000002", filing_date: "2025-02-25" };

describe("FilingsTable", () => {
  it("links to the company, to our viewer and to the original", () => {
    const html = renderToStaticMarkup(<FilingsTable filings={[filing]} />);

    expect(html).toContain('href="/companies/NVDA"');
    expect(html).toContain('href="/filings/0001045810-25-000023"');
    expect(html).toContain('href="https://www.sec.gov/original"');
    for (const text of ["NVIDIA CORP", "Feb 26, 2025", "FY2025", "Jan 26, 2025"]) {
      expect(html).toContain(text);
    }
  });

  it("has one heading for all filings of a day", () => {
    const html = renderToStaticMarkup(<FilingsTable filings={[filing, same, older]} />);

    expect(
      [...html.matchAll(/scope="rowgroup" rowSpan="(\d)"[^>]*>(.*?)<\/th>/g)].map(
        ([, rows, day = ""]) => [day.replace(/<[^>]*>/g, ""), rows],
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

    // Under the name on a phone, and in two columns of its own elsewhere.
    expect(html.match(/—/g)).toHaveLength(3);
  });

  it("says so when there are none", () => {
    expect(renderToStaticMarkup(<FilingsTable filings={[]} />)).toContain("No filings yet");
  });
});

describe("LatestFilings", () => {
  it("has the reports under their day, each as one link with its full name", () => {
    const html = renderToStaticMarkup(<LatestFilings filings={[filing, same, older]} />);

    expect([...html.matchAll(/<h3[^>]*>([^<]*)</g)].map(([, day]) => day)).toEqual([
      "Feb 26, 2025",
      "Feb 25, 2025",
    ]);
    expect(html.match(/<li/g)).toHaveLength(3);
    expect(html).toContain('aria-label="AAPL 10-K filed Feb 26, 2025"');
  });

  it("says so when there are none", () => {
    expect(renderToStaticMarkup(<LatestFilings filings={[]} />)).toContain("No filings yet");
  });
});
