import { describe, expect, it } from "vitest";

import { findAll, matchFrom, MOST_MATCHES } from "@/lib/find";
import { linesOf } from "@/lib/lines";

// Lines as they are stored, from Item 7 of NVIDIA's report for fiscal 2026 and Item 1A of Coca-Cola's.
const SENTENCE =
  "NVIDIA pioneered accelerated computing to help solve the most challenging computational problems. ";

describe("the lines of a filing", () => {
  it("sees a heading in a short line with a sentence after it", () => {
    expect(linesOf(["Overview ", "Our Company and Our Businesses ", SENTENCE])).toEqual([
      "title",
      "title",
      "text",
    ]);
  });

  it("sees none in the labels of a table, whose rows are no sentences", () => {
    const table = ["Change ", "Revenue $ 215,938 $ 130,497 Up 65% ", "Gross margin 71.1 % 75.0 % "];

    expect(linesOf(["Revenue by Reportable Segments ", ...table])).toEqual(Array(4).fill("text"));
  });

  it("sees none in a line that goes on, or that has a figure or a full stop", () => {
    for (const line of ["The following table shows:", "Fiscal Year 2026", "This may harm us."]) {
      expect(linesOf([line, SENTENCE])[0]).toBe("text");
    }
  });

  it("knows bullets, and what stands at the edge of a printed page", () => {
    expect(linesOf(["•We invested $17.5 billion. ", "36 ", "Table of Contents ", SENTENCE])).toEqual([
      "bullet",
      "aside",
      "aside",
      "text",
    ]);
  });
});

describe("finding words in a section", () => {
  const paragraphs = [
    "Management’s Discussion and Analysis",
    "Our “AI factories” use energy — and\u00a0energy is short.",
  ];

  it("finds what a keyboard writes, with straight quotes, plain spaces and small letters", () => {
    expect(findAll(paragraphs, "management's")).toEqual([{ paragraph: 0, start: 0, end: 12 }]);
    expect(findAll(paragraphs, '"ai fac')).toEqual([{ paragraph: 1, start: 4, end: 11 }]);
    expect(findAll(paragraphs, "energy - and energy")).toHaveLength(1);
  });

  it("gives the places in the text itself, in order", () => {
    const found = findAll(paragraphs, "energy").map(({ paragraph, start, end }) =>
      paragraphs[paragraph]?.slice(start, end),
    );

    expect(found).toEqual(["energy", "energy"]);
  });

  it("keeps the places right after a letter that is longer when it is small", () => {
    expect(findAll(["İstanbul and Risk"], "Risk")).toEqual([{ paragraph: 0, start: 13, end: 17 }]);
  });

  it("waits for a second letter, and stops at a number that nobody steps through", () => {
    expect(findAll(paragraphs, " e ")).toEqual([]);
    expect(findAll(["ab".repeat(5_000)], "ab")).toHaveLength(MOST_MATCHES);
  });

  it("begins at the paragraph on the screen, or at the first match when none is after it", () => {
    const matches = findAll(["risk", "no", "risk", "no"], "risk");

    expect(matchFrom(matches, 0)).toBe(0);
    expect(matchFrom(matches, 1)).toBe(1);
    expect(matchFrom(matches, 3)).toBe(0);
  });
});
