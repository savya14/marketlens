import { describe, expect, it } from "vitest";

import { csvName, toCsv } from "@/lib/csv";

import { metricValue } from "./values";

describe("the figures as a CSV file", () => {
  const metrics = [
    {
      metric: "revenue",
      label: "Revenue",
      unit: "USD",
      values: [metricValue({ fiscal_year: 2024, value: "60922000000" }), metricValue()],
    },
    {
      metric: "cash",
      label: 'Cash, "liquid"',
      unit: "USD",
      values: [metricValue({ period_start: null, value: "-8589000000.25" })],
    },
    { metric: "capex", label: "Capex", unit: "USD", values: [] },
  ];
  const lines = toCsv(metrics).split("\r\n");

  it("has a line for each value, the newest first, with every digit and its source", () => {
    expect(lines[0]).toBe("Metric,Period,Start,End,Exact value,Unit,How it was obtained,Accession number,Source");
    expect(lines[1]).toBe(
      "Revenue,FY2025,2024-01-29,2025-01-26,130497000000,USD,Reported by the company in this filing.,0001045810-25-000023,https://www.sec.gov/source",
    );
    expect(lines[2]).toContain("FY2024");
    expect(lines).toHaveLength(5); // the head, three values and the end of the last line
  });

  it("quotes what has a comma or a quote, and leaves the start of a balance empty", () => {
    expect(lines[3]).toMatch(/^"Cash, ""liquid""",FY2025,,2025-01-26,-8589000000\.25,USD,/);
  });

  it("says how a quarter was derived", () => {
    const values = [metricValue({ fiscal_period: "Q4", derivation: "fy_minus_9m" })];
    expect(toCsv([{ metric: "revenue", label: "Revenue", unit: "USD", values }])).toContain(
      "Derived: the fiscal year minus its first three quarters.",
    );
  });

  it("has a name that says whose it is", () => {
    expect(csvName("AMZN", "annual")).toBe("marketlens-AMZN-annual.csv");
    expect(csvName("TSLA", "quarterly")).toBe("marketlens-TSLA-quarterly.csv");
  });
});
