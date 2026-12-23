import { describe, expect, it } from "vitest";

import { yearsOf } from "../../showcase/lib/years";

describe("a period on the calendar", () => {
  it("lies in the years that it touches", () => {
    // NVIDIA's fiscal 2026: 26 days of 2025 are before it, and 25 days of 2026 belong to it.
    expect(yearsOf("2025-01-27", "2026-01-25")).toEqual({
      years: [2025, 2026],
      from: 3.6,
      to: 53.4,
      most: 2025,
    });
  });

  it("fills a calendar year to its last day", () => {
    expect(yearsOf("2024-01-01", "2024-12-31")).toEqual({
      years: [2024],
      from: 0,
      to: 100,
      most: 2024,
    });
  });

  it("is a point for a balance", () => {
    const { years, from, to } = yearsOf("2026-01-25", "2026-01-25");
    expect(years).toEqual([2026]);
    expect(to - from).toBeLessThan(0.5);
  });
});
