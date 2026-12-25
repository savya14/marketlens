import { describe, expect, it } from "vitest";

import { type CompanyRow, largestBy } from "@/lib/company-rows";
import { rowsToJson } from "@/lib/csv";

import { metricValue } from "./values";

const row = (ticker: string, name: string, value?: string) =>
  ({ ticker, name, sector: "Technology", values: value ? { revenue: metricValue({ value }) } : {} }) as unknown as CompanyRow;
const rows = [row("NVDA", "NVIDIA CORP", "900.50"), row("BRK-B", "BERKSHIRE HATHAWAY INC"), row("AMZN", "AMAZON COM INC", "10000")];

describe("the newest figures of all companies", () => {
  it("finds the largest by number and not by text, and leaves out who has none", () => {
    expect(largestBy(rows, "revenue", 5).map(({ row: { ticker } }) => ticker)).toEqual(["AMZN", "NVDA"]);
    expect(largestBy(rows, "revenue", 1)).toHaveLength(1);
  });

  it("keep every digit as text in the file for programs", () => {
    const { companies } = JSON.parse(rowsToJson(rows, ["revenue"]));
    expect(companies).toHaveLength(3);
    expect(companies[0].figures.revenue.value).toBe("900.50");
    expect(companies[1].figures).toEqual({});
  });
});
