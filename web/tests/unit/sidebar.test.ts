import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { currentAt } from "@/components/nav-links";
import { setSidebar, sidebarIsNarrow } from "@/lib/sidebar";

describe("the place in the menu", () => {
  const dashboard = { href: "/dashboard", within: ["/compare"] };

  it.each([
    ["/dashboard/", "page"],
    ["/compare/", "true"],
    ["/compare/cash/", "true"],
    ["/companies/", undefined],
  ])("on %s", (path, current) => {
    expect(currentAt(dashboard, path)).toBe(current);
  });
});

describe("the width of the sidebar", () => {
  afterEach(() => vi.unstubAllGlobals());

  it("is kept in the browser until it is the usual one again", () => {
    const kept = new Map<string, string>();
    vi.stubGlobal("localStorage", {
      getItem: (key: string) => kept.get(key) ?? null,
      setItem: (key: string, value: string) => kept.set(key, value),
      removeItem: (key: string) => kept.delete(key),
    });
    const root = { dataset: {} } as HTMLElement;
    expect(sidebarIsNarrow()).toBe(false);

    setSidebar(root, true);
    expect(root.dataset.sidebar).toBe("narrow");
    expect(sidebarIsNarrow()).toBe(true);

    setSidebar(root, false);
    expect(root.dataset).toEqual({});
    expect(kept.size).toBe(0);
  });

  it("changes also where nothing can be kept", () => {
    const closed = () => {
      throw new Error("The operation is insecure.");
    };
    vi.stubGlobal("localStorage", { getItem: closed, setItem: closed, removeItem: closed });
    const root = { dataset: {} } as HTMLElement;

    setSidebar(root, true);

    expect(root.dataset.sidebar).toBe("narrow");
    expect(sidebarIsNarrow()).toBe(false);
  });
});

describe("the list of companies in the browser", () => {
  beforeEach(() => vi.resetModules()); // it is one for the whole page
  afterEach(() => vi.unstubAllGlobals());

  it("is asked for once, however many parts need it", async () => {
    const fetched = vi.fn(async () => Response.json({ companies: [] }));
    vi.stubGlobal("fetch", fetched);
    const { loadCompanies } = await import("@/lib/companies");

    await Promise.all([loadCompanies(), loadCompanies()]);
    await loadCompanies();

    expect(fetched).toHaveBeenCalledTimes(1);
  });

  it("is asked for again after a failure", async () => {
    const fetched = vi.fn(async () => Response.json({ detail: "x" }, { status: 503 }));
    vi.stubGlobal("fetch", fetched);
    const { loadCompanies } = await import("@/lib/companies");

    await loadCompanies();
    await loadCompanies();

    expect(fetched).toHaveBeenCalledTimes(2);
  });
});
