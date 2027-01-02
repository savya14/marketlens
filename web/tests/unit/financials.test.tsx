import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";

import { FinancialsTable } from "@/components/financials-table";
import { columnsOf, periodEnd, periodLabel, valueAt } from "@/lib/periods";
import { marksOf } from "@/lib/receipt";

import { metricValue } from "./values";

/** The text of the cells of each body row, without the row's heading. */
function cells(html: string): string[][] {
  const body = html.split("<tbody")[1] ?? "";
  return [...body.matchAll(/<tr.*?<\/tr>/g)].map(([row]) =>
    [...row.matchAll(/<td[^>]*>(.*?)<\/td>/g)].map(([, cell]) => (cell ?? "").replace(/<[^>]*>/g, "")),
  );
}

describe("periods", () => {
  const q1 = metricValue({ fiscal_year: 2026, fiscal_period: "Q1", period_end: "2025-04-27" });
  const q4 = metricValue({ fiscal_period: "Q4" });
  const q3 = metricValue({ fiscal_period: "Q3", period_end: "2024-10-27" });

  it("takes the columns from all series together, newest first and once each", () => {
    const columns = columnsOf([[q3, q4], [q1, q4], []]);

    expect(columns.map((column) => column.label)).toEqual(["Q1 FY2026", "Q4 FY2025", "Q3 FY2025"]);
    expect(columnsOf([])).toEqual([]);
  });

  it("finds a value by its period, never by its position", () => {
    const [first, second] = columnsOf([[q4, q3]]);

    expect(valueAt([q3], first!)).toBeUndefined();
    expect(valueAt([q3], second!)).toBe(q3);
    expect(periodEnd([[], [q3]], second!)).toBe("2024-10-27");
  });

  it("names a year and a quarter", () => {
    expect(periodLabel(2025, "FY")).toBe("FY2025");
    expect(periodLabel(2025, "Q3")).toBe("Q3 FY2025");
  });
});

describe("FinancialsTable", () => {
  const last = metricValue();
  const before = metricValue({ fiscal_year: 2024, period_end: "2024-01-28", value: "60922000000" });

  it("leaves a gap where a metric lacks a year that another one has", () => {
    const html = renderToStaticMarkup(
      <FinancialsTable
        metrics={[
          { metric: "revenue", label: "Revenue", unit: "USD", values: [last, before] },
          { metric: "rnd_expense", label: "R&D", unit: "USD", values: [before] },
        ]}
      />,
    );

    expect(cells(html)).toEqual([
      ["130,497", "60,922"],
      ["—", "60,922"],
    ]);
  });

  it("links a value to its source and has every digit at hand", () => {
    const html = renderToStaticMarkup(
      <FinancialsTable
        metrics={[{ metric: "revenue", label: "Revenue", unit: "USD", values: [last] }]}
      />,
    );

    expect(html).toContain('href="https://www.sec.gov/source"');
    expect(html).toContain('title="130,497,000,000 USD"');
    expect(html).not.toContain("derived"); // a legend only for marks that are there
  });

  it("marks and explains what is derived, restated or counted on another day", () => {
    const derived = metricValue({ derivation: "fy_minus_9m", restated: true });
    const shares = metricValue({ unit: "shares", count_date: "2025-02-21" });

    expect(marksOf(derived)).toEqual(["d", "r"]);
    expect(marksOf(shares)).toEqual(["c"]);
    expect(marksOf(metricValue({ count_date: "2025-01-26" }))).toEqual([]); // the period's last day
    expect(marksOf(metricValue({ mixed_basis: true }))).toEqual(["m"]);
    expect(marksOf(last)).toEqual([]);
    const html = renderToStaticMarkup(
      <FinancialsTable
        metrics={[
          { metric: "revenue", label: "Revenue", unit: "USD", values: [derived] },
          { metric: "shares_outstanding", label: "Shares", unit: "shares", values: [shares] },
        ]}
      />,
    );
    expect(html).toContain("derived:");
    expect(html).toContain("restated:");
    expect(html).toContain("counted Feb 21, 2025");
  });

  it("says so when there is nothing", () => {
    const empty = { metric: "revenue", label: "Revenue", unit: "USD", values: [] };

    expect(renderToStaticMarkup(<FinancialsTable metrics={[empty]} />)).toContain(
      "No financial data yet",
    );
  });
});
