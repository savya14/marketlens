import { describe, expect, it } from "vitest";

import { askedCompany } from "@/lib/asked";

describe("askedCompany", () => {
  it.each([
    ["/marketlens/companies/UBER/", "UBER"],
    ["/marketlens/companies/uber", "uber"],
    ["/companies/UBER/financials", "UBER"],
    ["/marketlens/companies/Home%20Depot/", "Home Depot"],
  ])("reads the company in %s", (path, company) => {
    expect(askedCompany(path)).toBe(company);
  });

  it.each(["/marketlens/", "/marketlens/companies/", "/marketlens/filings/0000002488-26-000018/", ""])(
    "finds no company in %s",
    (path) => {
      expect(askedCompany(path)).toBeUndefined();
    },
  );

  it("keeps an address that is no text as it is", () => {
    expect(askedCompany("/companies/%E0%A4%A/")).toBe("%E0%A4%A");
  });
});
