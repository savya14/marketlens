import { readFileSync } from "node:fs";
import { join } from "node:path";
import { afterEach, describe, expect, it, vi } from "vitest";

import { MARK } from "@/components/mark";
import { currentAt } from "@/components/nav-links";
import { choiceAfterSwitch, shownTheme, storedTheme } from "@/lib/theme";
import { cn } from "@/lib/utils";

const read = (file: string) => readFileSync(join(import.meta.dirname, "../..", file), "utf8");

/** The two values of every colour in app/globals.css, by name. */
const colours = new Map(
  [...read("app/globals.css").matchAll(/--([\w-]+): light-dark\((#\w{6}), (#\w{6})\);/g)].map(
    ([, name, light, dark]) => [name ?? "", { light: light ?? "", dark: dark ?? "" }],
  ),
);

/** The contrast of two colours as WCAG 2.2 defines it. */
function contrast(a: string, b: string): number {
  const [low, high] = [a, b]
    .map((hex) => {
      const [red, green, blue] = [1, 3, 5].map((at) => {
        const part = Number.parseInt(hex.slice(at, at + 2), 16) / 255;
        return part <= 0.04045 ? part / 12.92 : ((part + 0.055) / 1.055) ** 2.4;
      }) as [number, number, number];
      return 0.2126 * red + 0.7152 * green + 0.0722 * blue;
    })
    .sort((x, y) => x - y) as [number, number];
  return (high + 0.05) / (low + 0.05);
}

describe("the colours", () => {
  const between = (a: string, b: string, theme: "light" | "dark") =>
    contrast(colours.get(a)![theme], colours.get(b)![theme]);

  it.each(["light", "dark"] as const)("can be read in the %s theme", (theme) => {
    for (const text of ["ink", "ink-2", "ink-3", "film", "note", "negative"]) {
      for (const ground of ["bg", "band", "card", "well"]) {
        expect(between(text, ground, theme), `${text} on ${ground}`).toBeGreaterThanOrEqual(4.5);
      }
    }
    for (const text of ["ink", "ink-2", "film"]) {
      expect(between(text, "film-soft", theme), `${text} on film-soft`).toBeGreaterThanOrEqual(4.5);
    }
    for (const text of ["ink", "ink-2", "note"]) {
      expect(between(text, "well-deep", theme), `${text} on well-deep`).toBeGreaterThanOrEqual(4.5);
    }
    expect(between("note", "note-soft", theme)).toBeGreaterThanOrEqual(4.5);
    expect(between("on-film", "film", theme)).toBeGreaterThanOrEqual(4.5);
    // The edge of a control, and the bars of a chart: WCAG 1.4.11.
    expect(between("control", "bg", theme)).toBeGreaterThanOrEqual(3);
    expect(between("control", "band", theme)).toBeGreaterThanOrEqual(3);
    expect(between("control", "card", theme)).toBeGreaterThanOrEqual(3);
    expect(between("mute", "bg", theme)).toBeGreaterThanOrEqual(3);
    for (const line of [1, 2, 3, 4, 5]) {
      for (const ground of ["bg", "card"] as const) {
        expect(between(`series-${line}`, ground, theme), `series-${line} on ${ground}`).toBeGreaterThanOrEqual(3);
      }
    }
  });
});

describe("the film", () => {
  /** The colours that are the same in both themes. */
  const fixed = (name: string) =>
    new RegExp(`--${name}: (#\\w{6});`).exec(read("app/globals.css"))?.[1] ?? "";

  // This is the film without its pages. The lines on them are brighter: small words have a shade (hero.css).
  it.each(["light", "dark"] as const)("can carry its text in the %s theme", (theme) => {
    for (const text of ["on-film-deep", "on-film-quiet"]) {
      for (const ground of ["film-deep", "film-lit"]) {
        const value = contrast(fixed(text), colours.get(ground)![theme]);
        expect(value, `${text} on ${ground}`).toBeGreaterThanOrEqual(4.5);
      }
    }
  });
});

describe("the paper under the lens", () => {
  it("has the light colours in both themes", () => {
    const [, paper = ""] =
      /@utility ground-paper \{([^}]+)\}/.exec(read("showcase/app/showcase.css")) ?? [];
    const set = [...paper.matchAll(/--([\w-]+): (#\w{6});/g)];
    expect(set.length).toBeGreaterThan(8);
    for (const [, name = "", value] of set) {
      expect(value, name).toBe(colours.get(name === "focus" ? "film" : name)?.light);
    }
  });
});

describe("the theme", () => {
  const root = (theme?: string) => ({ dataset: { theme } }) as unknown as HTMLElement;

  it("is the system's until the visitor chooses", () => {
    expect(shownTheme(root(), true)).toBe("dark");
    expect(shownTheme(root(), false)).toBe("light");
    expect(shownTheme(root("light"), true)).toBe("light");
    expect(shownTheme(root("nonsense"), false)).toBe("light");
  });

  afterEach(() => vi.unstubAllGlobals());

  it("is read from the storage, if that is open and has one", () => {
    const store = (getItem: () => string | null) => vi.stubGlobal("localStorage", { getItem });
    store(() => "dark");
    expect(storedTheme()).toBe("dark");
    store(() => null);
    expect(storedTheme()).toBeNull();
    store(() => "nonsense");
    expect(storedTheme()).toBeNull();
    store(() => {
      throw new Error("The operation is insecure.");
    });
    expect(storedTheme()).toBeNull();
  });

  it("keeps a choice against the system, and forgets one that agrees with it", () => {
    expect(choiceAfterSwitch("light", false)).toBe("dark");
    expect(choiceAfterSwitch("dark", false)).toBeNull();
    expect(choiceAfterSwitch("dark", true)).toBe("light");
    expect(choiceAfterSwitch("light", true)).toBeNull();
  });
});

describe("the mark", () => {
  it("is seen on the pages of both themes", () => {
    for (const theme of ["light", "dark"] as const) {
      for (const ground of ["bg", "band"]) {
        expect(contrast(colours.get("mark")![theme], colours.get(ground)![theme]), `${theme} on ${ground}`).toBeGreaterThan(4.5);
      }
    }
    expect(contrast(colours.get("mark")!.dark, colours.get("mark")!.light)).toBeGreaterThan(4.5); // white on its tile
  });

  it("is the same drawing in the header and in the tabs of both sites", () => {
    const icon = read("app/icon.svg");

    for (const path of Object.values(MARK)) expect(icon).toContain(`d="${path}"`);
    expect(read("showcase/app/icon.svg")).toBe(icon);
    // One blue everywhere: the mark on a light page, its tile on a dark one, and the tab.
    const { light, dark } = colours.get("mark")!;
    expect(icon.match(/#[0-9a-f]{6}/g)).toEqual([light, dark]);
    expect(read("app/globals.css")).toContain(`--mark-tile: ${light};`);
  });
});

describe("the places in the bar", () => {
  const companies = { href: "/", within: ["/companies"] };

  it("mark the page itself, and the place that a page is inside of", () => {
    expect(currentAt(companies, "/")).toBe("page");
    expect(currentAt(companies, "/companies/NVDA/financials")).toBe("true");
    expect(currentAt(companies, "/compare")).toBeUndefined();
    expect(currentAt({ href: "/filings", within: [] }, "/filings/0001045810-25-000023")).toBe("true");
    expect(currentAt({ href: "/filings", within: [] }, "/filings-of-someone")).toBeUndefined();
  });
});

describe("cn", () => {
  it("knows our names, so a size does not replace a colour", () => {
    expect(cn("text-ink", "text-caption")).toBe("text-ink text-caption");
    expect(cn("text-sm", "text-caption")).toBe("text-caption");
    expect(cn("rounded-control", "rounded-panel")).toBe("rounded-panel");
    expect(cn("max-w-app", "max-w-text")).toBe("max-w-text");
  });
});
