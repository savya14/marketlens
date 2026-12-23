import { describe, expect, it } from "vitest";

import { firstRisk, rowWith } from "../../showcase/lib/passage";

/** Lines of NVIDIA's 10-K for fiscal 2026, as they are stored. */
const DISCUSSION = [
  "Revenue is recognised when control passes.",
  "Fiscal Year 2026 Summary",
  "($ in millions, except per share data)",
  "Revenue $ 215,938 $ 130,497 Up 65%",
  "Gross margin 71.1 % 75.0 % -3.9 pts",
  "Revenue for fiscal year 2026 was $215.9 billion, up 65% from a year ago.",
];

describe("the row that the lens shows", () => {
  it("is found by its label and by the stored value", () => {
    expect(rowWith(DISCUSSION, "Revenue", "215938000000")).toEqual({
      before: DISCUSSION.slice(0, 3),
      line: { start: "Revenue $ ", figure: "215,938", end: " $ 130,497 Up 65%" },
      after: DISCUSSION.slice(4),
    });
  });

  it("is not shown when the figure in it is another one", () => {
    expect(rowWith(DISCUSSION, "Revenue", "130497000000")).toBeNull();
    expect(rowWith(DISCUSSION, "Revenue", "215938000001")).toBeNull();
  });

  it("does not take a row whose label only begins the same way", () => {
    expect(rowWith(["Revenue growth 215,938"], "Revenue", "215938000000")).toBeNull();
  });
});

describe("the first risk", () => {
  it("is the sentence below a title of risks, not the point in the summary", () => {
    const risk = "Failure to meet the evolving needs of our industry may adversely impact our results.";
    const lines = [
      "Risks Related to Our Industry and Markets",
      `•${risk}`,
      "Risk Factors",
      "Risks Related to Our Industry and Markets",
      risk,
      "Our platforms experience rapid changes in technology.",
    ];
    expect(firstRisk(lines)).toEqual({
      before: lines.slice(0, 4),
      line: { start: risk, end: "" },
      after: lines.slice(5),
    });
  });

  it("is nothing when the filing has no such title", () => {
    expect(firstRisk(["Item 1A. Risk Factors", "We may lose money."])).toBeNull();
  });
});
