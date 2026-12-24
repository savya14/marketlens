import { expect, type Page, test } from "@playwright/test";

/** Every value is there at once: without JavaScript, in the first picture, and after a refresh. */

type Shown = { count: number; hidden: string[]; intro: boolean };

declare global {
  interface Window {
    firstPaint?: Shown;
  }
}

/** Looks at the values inside the window when the browser has painted for the first time. */
async function lookAtFirstPaint(page: Page) {
  await page.addInitScript(() => {
    const look = () => {
      const links = [...document.querySelectorAll<HTMLElement>("main [data-receipt], .hero [data-receipt]")].filter((link) => {
        const { top, bottom, width } = link.getBoundingClientRect();
        return width > 0 && bottom > 0 && top < innerHeight;
      });
      const seen = (link: Element) => {
        let opacity = 1;
        for (let at: Element | null = link; at; at = at.parentElement) opacity *= Number(getComputedStyle(at).opacity);
        return opacity > 0.99 && getComputedStyle(link).visibility === "visible";
      };
      window.firstPaint = {
        count: links.length,
        hidden: links.filter((link) => !seen(link)).map((link) => link.textContent ?? ""),
        intro: document.querySelector("[data-intro]") !== null,
      };
    };
    new PerformanceObserver((_, observer) => {
      observer.disconnect();
      look();
    }).observe({ type: "paint", buffered: true });
  });
}

const firstPaint = async (page: Page) => {
  await page.waitForFunction(() => window.firstPaint !== undefined);
  return (await page.evaluate(() => window.firstPaint)) as Shown;
};

for (const [name, path] of [
  ["start page", "./"],
  ["company page", "companies/NVDA/"],
  ["dashboard", "dashboard/"],
] as const) {
  test(`${name}: every value is in the first picture, also after a refresh`, async ({ page }) => {
    await lookAtFirstPaint(page);
    await page.goto(path);
    for (const visit of ["first visit", "refresh"]) {
      const { count, hidden } = await firstPaint(page);
      expect(count, visit).toBeGreaterThan(0);
      expect(hidden, visit).toEqual([]);
      await page.reload();
    }
  });
}

test("the opening of the start page plays once in a session, and ends with the first click", async ({ page }) => {
  await page.goto("./");
  await expect(page.locator("[data-intro]")).toHaveCount(1);
  // The table is complete while it plays.
  await expect(page.locator(".explorer tbody [data-receipt]").first()).toBeVisible();
  await page.mouse.move(2, 200);
  await page.mouse.down();
  await expect(page.locator("[data-intro]")).toHaveCount(0);
  await page.mouse.up();

  await lookAtFirstPaint(page);
  await page.reload();
  expect((await firstPaint(page)).intro).toBe(false);
  // Its last state: the lens on the value, and the receipt open.
  await expect(page.locator(".explorer-lens")).toBeVisible();
  await expect(page.getByRole("group", { name: "The receipt of this number" })).toBeVisible();
  expect(await page.locator(".explorer").evaluate((window) => window.getAnimations({ subtree: true }).length)).toBe(0);
});

test("the opening is over within three seconds", async ({ page }) => {
  await page.goto("./");
  const running = page.locator("[data-intro]");
  await expect(running).toHaveCount(1);
  await expect(running).toHaveCount(0, { timeout: 3_000 });
});

test("every number is in Figtree, and the number in the lens is the one of the table", async ({ page }) => {
  for (const path of ["./", "companies/NVDA/", "companies/NVDA/financials/", "dashboard/", "companies/", "compare/"]) {
    await page.goto(path);
    const fonts = await page
      .locator("[data-receipt]")
      .evaluateAll((links) => [...new Set(links.map((link) => getComputedStyle(link).fontFamily.split(",")[0]))]);
    expect(fonts, path).toHaveLength(1);
    expect(fonts[0], path).toMatch(/figtree/i);
  }

  await page.goto("./");
  const styles = await page.evaluate(() =>
    [".explorer-lens", ".explorer tbody [data-receipt]"].map((selector) => {
      const element = document.querySelector(selector);
      const leaf = [...(element?.querySelectorAll("*") ?? [])].findLast((child) => child.textContent?.trim()) ?? element;
      const { fontFamily, fontWeight, fontVariantNumeric } = getComputedStyle(leaf as Element);
      return { fontFamily, fontWeight, fontVariantNumeric, text: leaf?.textContent?.trim() };
    }),
  );
  expect(styles[0]).toEqual(styles[1]);
});

test.describe("without JavaScript", () => {
  test.use({ javaScriptEnabled: false });

  test("the values, their filings and the list of companies can be read", async ({ page }) => {
    await page.goto("companies/NVDA/financials/");
    const revenue = page.getByRole("row", { name: /^Revenue / }).getByRole("link").nth(1);
    await expect(revenue).toBeVisible();
    await expect(page.locator('main a[href^="https://www.sec.gov/"]').first()).toBeVisible();

    await page.goto("companies/");
    await expect(page.locator("#content th [data-name]").first()).toBeVisible();
    expect(await page.locator("#content th [data-name]").count()).toBeGreaterThanOrEqual(5);

    await page.goto("dashboard/");
    await expect(page.getByRole("region", { name: "Companies" }).getByRole("row", { name: /NVIDIA/ })).toBeVisible();
    // What needs a script is not offered.
    await expect(page.getByRole("searchbox")).toHaveCount(0);
    await expect(page.getByRole("combobox")).toHaveCount(0);
  });
});

test("a receipt covers neither its value and its label, nor the name of the company, nor a sentence", async ({ page }) => {
  // In a small window it covers something wherever it goes: then the labels of other values.
  await page.setViewportSize({ width: 1280, height: 720 });
  await page.goto("companies/NVDA/");
  const values = page.getByRole("main").locator("a[data-receipt]");
  const receipt = page.locator('[aria-label="Where this number comes from"]:not([inert])');
  for (const at of [0, 1, 2, 3, 4, 10]) {
    await values.nth(at).hover({ force: true });
    await expect(receipt).toBeVisible();
    // It grows out of its value; what counts is where it stays.
    await receipt.evaluate((panel) => Promise.all(panel.getAnimations().map(({ finished }) => finished)));
    const covered = await values.nth(at).evaluate((value) => {
      const panel = document.querySelector('[aria-label="Where this number comes from"]:not([inert])')!.getBoundingClientRect();
      const kept = [value, value.closest("figcaption"), document.querySelector("h1"), document.querySelector("p[data-keep]")];
      return kept.flatMap((each) => {
        if (each === null) return [];
        const range = document.createRange();
        range.selectNodeContents(each);
        const isOver = [...range.getClientRects()].some(
          ({ left, right, top, bottom }) =>
            Math.min(right, panel.right) - Math.max(left, panel.left) > 1 &&
            Math.min(bottom, panel.bottom) - Math.max(top, panel.top) > 1,
        );
        return isOver ? [each.textContent] : [];
      });
    });
    expect(covered, `value ${at}`).toEqual([]);
    await page.mouse.move(2, 2);
    await expect(receipt).toHaveCount(0);
  }
});
