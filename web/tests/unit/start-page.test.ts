import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { tabAfter } from "@/showcase/components/tab-list";
import { beginningOf } from "@/showcase/lib/explorer";
import { INTRO_SCRIPT, LENS_SCRIPT, placeLens, play } from "@/showcase/lib/intro";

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

describe("the scripts of the first screen", () => {
  it("need nothing from outside, because they run as text in the page", () => {
    for (const script of [INTRO_SCRIPT, LENS_SCRIPT]) {
      const run = new Function("document", "sessionStorage", `return ${script}`);
      vi.stubGlobal("location", { hash: "#install" });
      const page = { currentScript: { parentElement: { querySelector: () => null, dataset: {} } } };
      expect(() => run(page, { getItem: () => "1", setItem: () => {} })).not.toThrow();
    }
    vi.unstubAllGlobals();
  });
});

describe("play", () => {
  const lengths = { first: 2700, again: 2100 };
  const storage = new Map<string, string>();
  const hero = () => ({ dataset: {} }) as unknown as HTMLElement;
  const open = (still = false, hash = "") => {
    vi.stubGlobal("sessionStorage", {
      getItem: (key: string) => storage.get(key) ?? null,
      setItem: (key: string, value: string) => storage.set(key, value),
    });
    vi.stubGlobal("location", { hash });
    vi.stubGlobal("matchMedia", () => ({ matches: still }));
    vi.stubGlobal("addEventListener", vi.fn());
    vi.stubGlobal("removeEventListener", vi.fn());
  };

  beforeEach(() => {
    vi.useFakeTimers();
    storage.clear();
  });
  afterEach(() => {
    vi.useRealTimers();
    vi.unstubAllGlobals();
  });

  it("plays on every visit, and only the first one of a session has the headline", () => {
    open();
    for (const visit of ["first", "again", "again"] as const) {
      const one = hero();
      play(one, "seen", lengths);
      expect(one.dataset).toEqual({ intro: visit });
      vi.advanceTimersByTime(lengths[visit] - 1);
      expect(one.dataset).toEqual({ intro: visit });
      vi.advanceTimersByTime(1);
      expect(one.dataset).toEqual({});
    }
  });

  it("does not play for less motion or for a link into the page, and leaves out the headline when storage is closed", () => {
    const seen = (prepare: () => void) => {
      storage.clear();
      prepare();
      const one = hero();
      play(one, "seen", lengths);
      return one.dataset;
    };
    expect(seen(() => open(true))).toEqual({});
    expect(seen(() => open(false, "#install"))).toEqual({});
    expect(
      seen(() => {
        open();
        vi.stubGlobal("sessionStorage", {
          getItem: () => {
            throw new Error("The operation is insecure.");
          },
        });
      }),
    ).toEqual({ intro: "again" });
  });
});

describe("placeLens", () => {
  /** A window with one value in it, and what the stylesheet is told. */
  function place(at: { left: number; top: number }, width: number) {
    const told: Record<string, string> = {};
    const box = (left: number, top: number, wide: number, high: number) => () => ({ left, top, width: wide, height: high });
    const root = { getBoundingClientRect: box(100, 50, width, 700), dataset: {}, style: { setProperty: (name: string, value: string) => (told[name] = value) } };
    const panel = { getBoundingClientRect: box(100, 98, width, 650) };
    const link = { getBoundingClientRect: box(100 + at.left, 50 + at.top, 60, 20), closest: () => panel };
    placeLens({ ...root, querySelector: () => link } as unknown as HTMLElement);
    return told;
  }

  it("puts the lens on the middle of the value and the receipt beside it, over the whole header", () => {
    expect(place({ left: 440, top: 113 }, 1180)).toEqual({
      "--lens-x": "400px",
      "--lens-y": "100px",
      "--window": "1180px",
      "--receipt-x": "558px",
      "--receipt-y": "53px",
    });
  });

  it("puts the receipt under the lens where there is no room, and never closer to the edge than 12 px", () => {
    expect(place({ left: 440, top: 113 }, 930)).toMatchObject({ "--receipt-x": "400px", "--receipt-y": "147px" });
    expect(place({ left: 440, top: 113 }, 720)).toMatchObject({ "--receipt-x": "340px" });
    expect(place({ left: 190, top: 113 }, 335)).toMatchObject({ "--receipt-x": "12px" });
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
