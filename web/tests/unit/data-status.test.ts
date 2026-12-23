import { describe, expect, it } from "vitest";

import { describeStatus } from "@/components/data-status";
import type { Schemas } from "@/lib/api/client";

/** Newer ICU versions put a narrow no-break space before AM and PM. */
function said(status: Partial<Schemas["DataStatus"]>): string {
  const whole = { newest_filing: "2026-12-18", last_update: null, state: "idle" as const, ...status };
  return describeStatus(whole, "Asia/Kolkata").replaceAll("\u202f", " ");
}

const last_update = "2026-12-23T08:35:00Z";

describe("the line about the age of the data", () => {
  it("says so when the data is as it was installed", () => {
    expect(said({})).toBe("Filings up to Dec 18, 2026. Not updated since it was installed.");
  });

  it("gives the last update on the clock of the reader", () => {
    expect(said({ last_update })).toBe(
      "Filings up to Dec 18, 2026. Last update: Dec 23, 2026, 2:05 PM.",
    );
  });

  it("says that an update is running, the first one too", () => {
    expect(said({ state: "updating" })).toBe("Filings up to Dec 18, 2026. Updating now…");
    expect(said({ last_update, state: "updating" })).toMatch(/2:05 PM\. Updating now…$/);
  });

  it("says that an update failed, and never that all is well", () => {
    expect(said({ state: "failed" })).toBe(
      "Filings up to Dec 18, 2026. The last update did not finish. It is tried again within the hour.",
    );
  });

  it("has words for a database without filings", () => {
    expect(said({ newest_filing: null })).toMatch(/^No filings yet\./);
  });
});
