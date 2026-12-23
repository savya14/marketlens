import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";

import { ReportCard, ReportsTable } from "@/components/company-reports";
import type { Schemas } from "@/lib/api/client";

const annual: Schemas["FilingItem"] = {
  accession_no: "0001045810-25-000023",
  ticker: "NVDA",
  company_name: "NVIDIA CORP",
  form_type: "10-K",
  filing_date: "2025-02-26",
  period_of_report: "2025-01-26",
  fiscal_year: 2025,
  fiscal_period: "FY",
  parse_status: "ok",
  sec_url: "https://www.sec.gov/original",
};
const quarter = { ...annual, accession_no: "0001045810-25-000116", form_type: "10-Q", fiscal_year: 2026, fiscal_period: "Q1" };

const rows = (html: string) =>
  [...(html.split("<tbody")[1] ?? "").matchAll(/<tr.*?<\/tr>/g)].map(([row]) =>
    [...row.matchAll(/<t[dh][^>]*>(.*?)<\/t[dh]>/g)].map(([, cell]) => cell?.replace(/<[^>]*>/g, "")),
  );

describe("ReportsTable", () => {
  it("has a row for each fiscal year, newest first, and a dash where a report is missing", () => {
    expect(rows(renderToStaticMarkup(<ReportsTable filings={[quarter, annual]} />))).toEqual([
      ["FY2026", "—", "—", "—", "10-Q Feb 26, 2025"],
      ["FY2025", "10-K Feb 26, 2025", "—", "—", "—"],
    ]);
  });

  it("names a link by more than the form", () => {
    const html = renderToStaticMarkup(<ReportsTable filings={[annual]} />);

    expect(html).toContain('aria-label="NVDA 10-K filed Feb 26, 2025"');
    expect(html).toContain('href="/filings/0001045810-25-000023"');
  });

  it("says so when there are none", () => {
    expect(renderToStaticMarkup(<ReportsTable filings={[]} />)).toContain("No reports yet");
  });
});

describe("ReportCard", () => {
  const section = {
    item_code: "1A",
    section_kind: "risk_factors",
    title: "Risk Factors",
    char_count: 110_756,
    parse_method: "heading",
    parse_confidence: 0.9,
  } as Schemas["FilingDetail"]["sections"][number];
  const report: Schemas["FilingDetail"] = { ...annual, sections: [section], item_statuses: {} };

  it("links to each section, at the address that the page gives", () => {
    const app = renderToStaticMarkup(<ReportCard report={report} />);
    const showcase = renderToStaticMarkup(<ReportCard report={report} hrefOf={() => "/elsewhere"} />);

    expect(app).toContain('href="/filings/0001045810-25-000023?item=1A"');
    expect(showcase).toContain('href="/elsewhere"');
    expect(app).toContain("Risk factors");
  });

  it("says so when no section can be read", () => {
    const html = renderToStaticMarkup(<ReportCard report={{ ...report, sections: [] }} />);

    expect(html).toContain("No section of this report can be read here yet.");
    expect(html).toContain('href="https://www.sec.gov/original"');
  });
});
