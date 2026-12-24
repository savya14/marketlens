import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";

import { PeriodChart } from "@/components/period-chart";
import { columnsOf } from "@/lib/periods";

import { metricValue } from "./values";

const inYear = (fiscal_year: number, changes: Parameters<typeof metricValue>[0] = {}) =>
  metricValue({ fiscal_year, ...changes });

function draw(values: ReturnType<typeof metricValue>[], others: typeof values = []): string {
  const columns = columnsOf([values, others]);
  return renderToStaticMarkup(<PeriodChart label="Revenue" values={values} columns={columns} />);
}
const count = (html: string, tag: string) => html.split(`<${tag} `).length - 1;

describe("PeriodChart", () => {
  it("has a mark for each value and an empty place for a year without one", () => {
    const html = draw([inYear(2022), inYear(2025)], [inYear(2023), inYear(2024)]);

    expect(count(html, "a")).toBe(2);
    expect([...html.matchAll(/FY20\d\d<\/span>/g)]).toHaveLength(4);
  });

  it("draws a line only between neighbours", () => {
    const balance = { period_start: null };
    const html = draw([inYear(2021, balance), inYear(2022, balance), inYear(2024, balance)]);

    expect(count(html, "circle")).toBe(3);
    expect(count(html, "line")).toBe(2); // the line of zero, and 2021 to 2022
  });

  it("names each mark in words and links it to its filing", () => {
    const html = draw([inYear(2025, { value: "-3270000000" })]);

    expect(html).toContain('aria-label="Revenue FY2025: −$3.3 billion"');
    expect(html).toContain('href="https://www.sec.gov/source"');
    expect(html).toContain("data-receipt=");
  });

  it("has one mark on the way of the Tab key, the newest", () => {
    const html = draw([inYear(2024), inYear(2025), inYear(2023)]);

    expect(count(html, "a")).toBe(3);
    expect(html.match(/tabindex="0"/g)).toHaveLength(1);
    expect(html).toMatch(/aria-label="Revenue FY2025[^>]*tabindex="0"/);
  });
});
