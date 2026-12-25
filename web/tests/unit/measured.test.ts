import { describe, expect, it } from "vitest";

import {
  COVERAGE,
  FOUND,
  percent,
  REPORTS,
  SECTIONS,
  SECTORS,
  TOTALS,
} from "@/showcase/lib/measured";

const sum = (counts: number[]) => counts.reduce((total, count) => total + count, 0);

describe("the counts behind the drawings", () => {
  it("add up to the numbers beside them", () => {
    expect(sum(SECTORS.map(([, companies]) => companies))).toBe(TOTALS.companies);
    expect(sum(REPORTS.map(({ annual }) => annual))).toBe(TOTALS.annual);
    expect(sum(REPORTS.map(({ quarterly }) => quarterly))).toBe(TOTALS.quarterly);
    expect(TOTALS.annual + TOTALS.quarterly).toBe(TOTALS.reports);
    expect(sum(SECTIONS.map(({ count }) => count))).toBe(TOTALS.sections);
    expect(COVERAGE).toHaveLength(TOTALS.metrics);
  });

  it("agree with what was found in the reports", () => {
    const counted = (form: string, item: string) =>
      SECTIONS.find((each) => each.form === form && each.item === item)?.count;
    expect(counted("10-K", "Item 7")).toBe(FOUND.annual);
    expect(counted("10-Q", "Item 2")).toBe(FOUND.quarterly);
    expect(percent(FOUND.annual, TOTALS.annual)).toBe("99.0%");
    expect(percent(FOUND.quarterly, TOTALS.quarterly)).toBe("98.0%");
  });
});
