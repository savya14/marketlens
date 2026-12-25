import { describe, expect, it } from "vitest";

import { cutShort } from "@/lib/items";
import { receiptOf } from "@/lib/receipt";
import { TOTALS } from "@/showcase/lib/measured";
import { REFUSED } from "@/showcase/lib/refused";

import { metricValue } from "./values";

/** "−1,269" as a whole number of cents, so that nothing is rounded. */
const cents = (value: string) => Math.round(Number(value.replaceAll(",", "").replace("−", "-")) * 100);

describe("the values that are not shown", () => {
  const caseOf = (id: string) => REFUSED.find((each) => each.id === id)!;

  it("are counted by rule, and add up to all of them", () => {
    expect(REFUSED.reduce((sum, { count }) => sum + count, 0)).toBe(TOTALS.leftOut);
    expect(caseOf("apart").count + caseOf("zero").count).toBe(TOTALS.refusedQuarters);
    expect(caseOf("meaning").count).toBe(TOTALS.lostToTags);
  });

  it("are what the figures above them give", () => {
    for (const id of ["apart", "zero"]) {
      const { rows, refused } = caseOf(id);
      expect(cents(rows[0]!.value) - cents(rows[1]!.value)).toBe(cents(refused.value));
      expect(cents(refused.value)).toBeLessThan(0);
    }
    const { rows, refused } = caseOf("below");
    expect(rows.reduce((sum, { value }) => sum + cents(value), 0)).toBeGreaterThan(cents(refused.value));
  });

  it("name the filing of every figure that was filed", () => {
    for (const { rows, refused } of REFUSED) {
      for (const { label, from } of [...rows, refused]) {
        if (label.startsWith("=")) expect(from).toBeUndefined();
        else expect(from?.href).toMatch(/^https:\/\/www\.sec\.gov\/Archives\/edgar\/data\/\d+\/(\d{18})\/[\d-]{20}-index\.htm$/);
      }
    }
  });
});

describe("a known gap is said where it matters", () => {
  const deere = { ticker: "DE", form_type: "10-K", fiscal_year: 2025 };

  it("at the section of Deere that ends early, and at no other", () => {
    expect(cutShort(deere, "7")).toMatch(/ends early/);
    expect(cutShort(deere, "1A")).toBeUndefined();
    expect(cutShort({ ...deere, fiscal_year: 2021 }, "7")).toBeUndefined();
    expect(cutShort({ ...deere, form_type: "10-Q" }, "7")).toBeUndefined();
    expect(cutShort({ ...deere, ticker: "CAT" }, "7")).toBeUndefined();
  });

  it("in the receipt of the dividend that is too low, and in no other", () => {
    const dividend = metricValue({
      fiscal_year: 2021,
      value: "0.32",
      source_accession: "0001403161-21-000060",
      source_concept: "us-gaap:CommonStockDividendsPerShareDeclared",
    });
    const words = (changes = {}) =>
      receiptOf({ label: "Dividends per share", value: { ...dividend, ...changes } }).notes.map(({ word }) => word);
    expect(words()).toEqual(["Reported", "Too low"]);
    expect(words({ fiscal_year: 2020 })).toEqual(["Reported"]);
    expect(words({ source_concept: "us-gaap:Revenues" })).toEqual(["Reported"]);
  });
});
