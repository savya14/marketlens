import { describe, expect, it } from "vitest";

import { riskGroup } from "../../showcase/lib/passage";

const FIRST = "Failure to meet the needs of our markets could harm our results.";
const SECOND = "Long lead times could lead to mismatches between supply and demand.";

describe("riskGroup", () => {
  it("takes the second group that explains a risk, and not the list at the beginning", () => {
    const lines = [
      "Item 1A. Risk Factors",
      "Risks Related to Our Markets", // in the summary: a point of a list follows
      "• Failure to meet the needs of our markets",
      "Risks Related to Our Markets",
      FIRST,
      "Risks Related to Demand and Supply",
      SECOND,
      "We have long lead times.",
    ];
    expect(riskGroup(lines, 2)).toEqual(["Risks Related to Demand and Supply", SECOND]);
  });

  it("begins with the only group, or at the start", () => {
    expect(riskGroup(["A title", "Risks Related to Our Markets", FIRST], 5)).toEqual([
      "Risks Related to Our Markets",
      FIRST,
    ]);
    expect(riskGroup(["We may lose money."], 5)).toEqual(["We may lose money."]);
  });
});
