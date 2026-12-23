import { describe, expect, it } from "vitest";

import { tabAfter } from "@/showcase/components/tab-list";
import { beginningOf, receiptBy } from "@/showcase/lib/explorer";

describe("beginningOf", () => {
  it("leaves out the title, which the window shows itself, and empty lines", () => {
    expect(beginningOf(["ITEM 1A. RISK FACTORS", "  ", "First. ", "Second."], "Item 1A")).toEqual([
      "First.",
      "Second.",
    ]);
  });

  it("keeps the first line when it is no title", () => {
    expect(beginningOf(["Our business", "Text."], "Item 1")).toEqual(["Our business", "Text."]);
  });

  it("cuts the last line at a word and says so", () => {
    const words = "The quick brown fox jumps over the lazy dog, and then once again, for the reader.";

    const [first, last] = beginningOf(["Twenty characters...", words], "Item 7", 80);

    expect(first).toBe("Twenty characters...");
    expect(last).toBe("The quick brown fox jumps over the lazy dog, and then once …");
  });

  it("ends before a line of which only a word or two would fit", () => {
    expect(beginningOf(["Twenty characters...", "And one more line."], "Item 7", 30)).toEqual([
      "Twenty characters...",
    ]);
  });
});

describe("receiptBy", () => {
  const lens = { x: 400, y: 100, width: 140, height: 46 };

  it("lies beside the lens, over the whole header, where there is room", () => {
    expect(receiptBy(lens, { width: 1180, top: 48 })).toEqual({ x: 558, y: 53 });
  });

  it("lies under the lens where there is none, and never closer to the edge than 12 px", () => {
    expect(receiptBy(lens, { width: 930, top: 48 })).toEqual({ x: 400, y: 147 });
    expect(receiptBy(lens, { width: 720, top: 48 })).toEqual({ x: 340, y: 147 });
  });

  it("is as wide as the window of a phone lets it be", () => {
    expect(receiptBy({ ...lens, x: 150 }, { width: 335, top: 48 })).toEqual({ x: 12, y: 147 });
  });
});

describe("tabAfter", () => {
  it("goes round in both directions", () => {
    expect(tabAfter("ArrowRight", 0, 3)).toBe(1);
    expect(tabAfter("ArrowRight", 2, 3)).toBe(0);
    expect(tabAfter("ArrowUp", 0, 3)).toBe(2);
  });

  it("jumps to the ends, and leaves other keys alone", () => {
    expect(tabAfter("Home", 2, 3)).toBe(0);
    expect(tabAfter("End", 0, 3)).toBe(2);
    expect(tabAfter("Enter", 0, 3)).toBeUndefined();
  });
});
