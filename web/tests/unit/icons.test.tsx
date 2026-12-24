import { readFileSync } from "node:fs";
import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";

import * as icons from "@/components/icons";
import { SECTOR_DRAWINGS, SectorIcon } from "@/components/sector-icon";

describe("the icons", () => {
  it("are decoration, on one grid and with one width of line", () => {
    const all = Object.entries(icons).filter(([name]) => name.endsWith("Icon") && name !== "Icon");
    expect(all.length).toBeGreaterThan(20);
    for (const [name, each] of all) {
      const Each = each as typeof icons.ArrowIcon;
      const html = renderToStaticMarkup(<Each className="size-5" />);
      expect(html, name).toMatch(/^<svg aria-hidden="true" width="16" height="16" viewBox="1 1 18 18"/);
      expect(html, name).toContain('stroke-width="1.4"');
      expect(html, name).toContain("size-5");
    }
  });

  it("have their soft part under the line, and only if there is one", () => {
    expect(renderToStaticMarkup(<icons.Drawn soft="M1 1z" line="M2 2" dot="M3 3z" />)).toMatch(/icon-soft" d="M1 1z".*d="M2 2".*d="M3 3z" fill="currentColor"/);
    expect(renderToStaticMarkup(<icons.ArrowIcon />)).not.toContain("icon-soft");
  });
});

describe("the icon of a sector", () => {
  const universe = readFileSync(new URL("../../../config/universe.yaml", import.meta.url), "utf8");
  const sectors = new Set([...universe.matchAll(/sector: "?([^",}\n]+)/g)].map(([, name]) => name!.trim()));

  it("exists for each sector of the universe", () => {
    expect(sectors.size).toBe(11);
    expect(Object.keys(SECTOR_DRAWINGS).sort()).toEqual([...sectors].sort());
  });

  it("is a general one for an unknown sector", () => {
    expect(renderToStaticMarkup(<SectorIcon sector="Space" />)).toBe(renderToStaticMarkup(<SectorIcon sector={null} />));
  });
});
