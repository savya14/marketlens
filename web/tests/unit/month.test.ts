import { describe, expect, it } from "vitest";

import { monthOf } from "@/showcase/lib/month";

describe("monthOf", () => {
  it("puts the days into weeks that begin on Sunday", () => {
    const { name, days, weeks } = monthOf("2026-12-18");

    expect(name).toBe("December 2026");
    expect(days).toHaveLength(31);
    // The first was a Tuesday, the 18th a Friday.
    expect(days[0]).toEqual({ day: 1, column: 2, row: 0 });
    expect(days[17]).toEqual({ day: 18, column: 5, row: 2 });
    expect(weeks).toBe(5);
  });

  it("knows short months, leap years and months of four and of six weeks", () => {
    expect(monthOf("2028-02-10").days).toHaveLength(29);
    expect(monthOf("2026-02-10")).toMatchObject({ weeks: 4 });
    expect(monthOf("2026-05-31")).toMatchObject({ weeks: 6 });
  });
});
