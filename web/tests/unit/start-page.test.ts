import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { tabAfter } from "@/showcase/components/tab-list";
import { beginningOf } from "@/showcase/lib/explorer";
import { INTRO_SCRIPT, playOnce } from "@/showcase/lib/intro";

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

describe("the script of the first screen", () => {
  it("needs nothing from outside, because it runs as text in the page", () => {
    const run = new Function("document", "sessionStorage", `return ${INTRO_SCRIPT}`);
    const page = { currentScript: { parentElement: { dataset: {} } } };
    expect(() => run(page, { getItem: () => "1", setItem: () => {} })).not.toThrow();
  });
});

describe("playOnce", () => {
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

  it("plays on the first visit, and is over after its length", () => {
    open();
    const first = hero();
    playOnce(first, "seen", 1100);
    expect("intro" in first.dataset).toBe(true);
    vi.advanceTimersByTime(1100);
    expect("intro" in first.dataset).toBe(false);
  });

  it("does not play again in the same session", () => {
    open();
    playOnce(hero(), "seen", 1100);
    const second = hero();
    playOnce(second, "seen", 1100);
    expect(second.dataset).toEqual({});
  });

  it("does not play for less motion, for a link into the page, or when storage is closed", () => {
    const seen = (prepare: () => void) => {
      storage.clear();
      prepare();
      const one = hero();
      playOnce(one, "seen", 1100);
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
    ).toEqual({});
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
