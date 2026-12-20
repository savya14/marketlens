import { describe, expect, it } from "vitest";

import { inFormOrder, itemName, itemNumber, whyNoText } from "@/lib/items";
import { paragraphsOf, type TextWindow } from "@/lib/paragraphs";

describe("items", () => {
  it("names the Items of both forms", () => {
    expect(itemNumber("1A")).toBe("Item 1A");
    expect(itemNumber("II.1A")).toBe("Part II, Item 1A");
    expect(itemName("II.1A")).toBe("Risk factors");
  });

  it("puts them in the order of the form", () => {
    expect(inFormOrder(["7A", "1A", "8", "1", "7"])).toEqual(["1", "1A", "7", "7A", "8"]);
    expect(inFormOrder(["II.1A", "I.2"])).toEqual(["I.2", "II.1A"]);
  });

  it("says why there is no text", () => {
    expect(whyNoText("7A", { status: "pointer" })).toContain("another part of this document");
    expect(whyNoText("7", { status: "by_reference" })).toContain("another document");
    expect(whyNoText("7A", { status: "combined", combined_into: "7" })).toBe(
      "Item 7A is part of Item 7 in this filing.",
    );
    expect(whyNoText("1", { status: "not_found" })).toContain("was not found");
  });
});

/** The windows of a text whose lines start at `starts`, cut every `length` characters. */
function windowsOf(text: string, starts: number[], length: number): TextWindow[] {
  const characters = Array.from(text); // the API counts characters, not UTF-16 units
  const windows: TextWindow[] = [];
  for (let offset = 0; offset < characters.length; offset += length) {
    windows.push({
      text: characters.slice(offset, offset + length).join(""),
      paragraph_starts: starts
        .filter((start) => start >= offset && start < offset + length)
        .map((start) => start - offset),
    });
  }
  return windows;
}

describe("paragraphsOf", () => {
  const text = "One line. 😀 two. Three is longer.";
  const starts = [0, 10, 17];
  const whole = ["One line. ", "😀 two. ", "Three is longer."];

  it.each([1, 3, 10, 12, 17, 100])("is the same for windows of %i characters", (length) => {
    expect(paragraphsOf(windowsOf(text, starts, length))).toEqual(whole);
  });

  it("shows the text as one paragraph when the starts are not known", () => {
    const windows = [
      { text: "One li", paragraph_starts: null },
      { text: "ne.", paragraph_starts: null },
    ];

    expect(paragraphsOf(windows)).toEqual(["One line."]);
  });

  it("has nothing for an empty window", () => {
    expect(paragraphsOf([{ text: "", paragraph_starts: null }])).toEqual([]);
  });
});
