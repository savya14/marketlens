import { describe, expect, it } from "vitest";

import { asksForSearch, setSlash, slashIsOn } from "@/lib/shortcuts";

const press = (key: string, more: Partial<KeyboardEvent> = {}) =>
  ({
    key,
    metaKey: false,
    ctrlKey: false,
    altKey: false,
    defaultPrevented: false,
    target: null,
    ...more,
  }) as KeyboardEvent;

describe("the keys that open the search", () => {
  it("are Cmd K, Ctrl K and /", () => {
    expect(asksForSearch(press("k", { metaKey: true }), true)).toBe(true);
    expect(asksForSearch(press("K", { ctrlKey: true }), true)).toBe(true);
    expect(asksForSearch(press("/"), true)).toBe(true);
    expect(asksForSearch(press("k"), true)).toBe(false);
    expect(asksForSearch(press("/", { ctrlKey: true }), true)).toBe(false);
  });

  it("leave a key alone that somebody else has used, or that writes a sign with Alt", () => {
    expect(asksForSearch(press("k", { metaKey: true, defaultPrevented: true }), true)).toBe(false);
    expect(asksForSearch(press("/", { altKey: true }), true)).toBe(false);
  });

  it("leave / to a field that is being written in", () => {
    const field = { matches: () => true } as unknown as EventTarget;

    expect(asksForSearch(press("/", { target: field }), true)).toBe(false);
    expect(asksForSearch(press("k", { metaKey: true, target: field }), true)).toBe(true);
  });

  it("can do without /, which is easy to press by mistake", () => {
    expect(asksForSearch(press("/"), false)).toBe(false);
    expect(asksForSearch(press("k", { metaKey: true }), false)).toBe(true);
  });

  it("work where there is no storage", () => {
    expect(slashIsOn()).toBe(true); // Node has none, like a page whose storage is closed
    expect(() => setSlash(false)).not.toThrow();
  });
});
