import { describe, expect, it } from "vitest";

import { inWords } from "@/showcase/lib/story";

import { metricValue } from "./values";

type Told = Parameters<typeof inWords>[0];
const company = { ticker: "NVDA", name: "NVIDIA CORP" } as Told["company"];

describe("a figure in words", () => {
  it("says whose it is, how much, and where it is from", () => {
    expect(inWords({ company, revenue: metricValue({ fiscal_year: 2026, value: "215938000000", unit: "USD" }) })).toEqual([
      "NVIDIA revenue",
      "$215.9 billion",
      "from its FY2026 report",
    ]);
  });

  it("is empty without the figure", () => {
    expect(inWords({ company, revenue: undefined })).toEqual([]);
  });
});
