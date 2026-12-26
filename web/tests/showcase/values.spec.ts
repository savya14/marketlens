import { expect, type Page, test } from "@playwright/test";

/** Every value is there at once: without JavaScript, in the first picture, and after a refresh. */

type Shown = { count: number; hidden: string[] };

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

test("the table is plain, and nothing in it is marked or opened before the visitor does it", async ({ page }) => {
  await page.goto("./");
  await expect(page.locator(".explorer tbody [data-receipt]").first()).toBeVisible();
  await page.waitForTimeout(2_500); // Everything that moves by itself is over.
  expect(await page.evaluate(() => document.querySelector(".hero")!.getAnimations({ subtree: true }).length)).toBe(0);
  await expect(page.locator(".hero").getByText("Accession number")).toHaveCount(0);

  await page.locator(".explorer tbody [data-receipt]").first().hover();
  await expect(page.locator('[aria-label="Where this number comes from"]:not([inert])')).toBeVisible();
});

test("before the real picture has arrived, the first screen has its headline and a small version of it", async ({ page }) => {
  await page.route(/\/(?:desktop|phone)-(?:light|dark)[^/]*\.avif/, (route) => route.abort());
  for (const [width, shape] of [[1280, "wide"], [390, "tall"]] as const) {
    for (const colorScheme of ["light", "dark"] as const) {
      await page.setViewportSize({ width, height: 800 });
      await page.emulateMedia({ colorScheme });
      await page.goto("./");
      await expect(page.getByRole("heading", { level: 1, name: "See the filing behind every number." })).toBeVisible();
      const ground = await page.locator(".hero-film").evaluate((film) => getComputedStyle(film).backgroundImage);
      expect(ground).toMatch(new RegExp(`first-${shape}-${colorScheme}[^"]*\\.avif"\\), url\\("data:image/webp`));
      // The page asks for it itself, before the stylesheet can, and only for the one that fits.
      const asked = await page.evaluate(() =>
        performance
          .getEntriesByType("resource")
          .filter(({ name }) => name.includes("/first-"))
          .map((entry) => [/first-\w+-\w+/.exec(entry.name)![0], (entry as PerformanceResourceTiming).initiatorType]),
      );
      expect(asked).toEqual([[`first-${shape}-${colorScheme}`, "link"]]);
    }
  }
});

test("the reader comes up behind the window on every visit, follows the pointer and takes no clicks", async ({ page }) => {
  const body = page.locator(".reader-body");
  const reader = page.locator(".reader");
  for (const open of [() => page.goto("./"), () => page.reload()]) {
    await open();
    await expect.poll(() => body.evaluate((element) => element.getAnimations().length)).toBe(1);
    await expect.poll(() => body.evaluate((element) => element.getAnimations().length)).toBe(0);
  }
  const look = (way: "x" | "y") =>
    reader.evaluate((element, name) => Number(getComputedStyle(element).getPropertyValue(name)), `--look-${way}`);
  const box = (await reader.boundingBox())!;
  const [x, y] = [box.x + box.width / 2, box.y + box.height / 2];
  await page.mouse.move(x + 600, y);
  await expect.poll(() => look("x")).toBeGreaterThan(0.7);
  await page.mouse.move(1, y); // It sits at the left, so there is less room on this side.
  await expect.poll(() => look("x")).toBeLessThan(-0.5);
  await page.mouse.move(x, 5);
  await expect.poll(() => look("y")).toBeLessThan(-0.6);
  expect(await page.evaluate(([left, top]) => document.elementFromPoint(left!, top!)?.closest(".reader") ?? null, [x, y])).toBeNull();
  // It sits above the search for a company, in the middle of it.
  const search = (await page.locator("#explorer-tree").getByRole("searchbox").or(page.locator("#explorer-tree input")).first().boundingBox())!;
  expect(Math.abs(search.x + search.width / 2 - x)).toBeLessThan(4);
  expect(box.y + box.height).toBeLessThanOrEqual(search.y);

  // On a phone and a tablet it has room below the words.
  for (const [width, height] of [[375, 812], [768, 1024]] as const) {
    await page.setViewportSize({ width, height });
    const words = (await page.locator(".hero-words").getByRole("link", { name: "What it installs" }).boundingBox())!;
    expect((await reader.boundingBox())!.y - (words.y + words.height)).toBeGreaterThanOrEqual(8);
  }
});

test("every number is in Figtree", async ({ page }) => {
  for (const path of ["./", "companies/NVDA/", "companies/NVDA/financials/", "dashboard/", "companies/", "compare/"]) {
    await page.goto(path);
    const fonts = await page
      .locator("[data-receipt]")
      .evaluateAll((links) => [...new Set(links.map((link) => getComputedStyle(link).fontFamily.split(",")[0]))]);
    expect(fonts, path).toHaveLength(1);
    expect(fonts[0], path).toMatch(/figtree/i);
  }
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

test("the logos are there without JavaScript, from our own site, and lists load one picture for all of them", async ({ browser }) => {
  const page = await (await browser.newContext({ javaScriptEnabled: false })).newPage();
  const pictures: string[] = [];
  page.on("response", (response) => {
    if (response.request().resourceType() === "image") pictures.push(`${response.status()} ${response.url()}`);
  });
  await page.goto("companies/", { waitUntil: "networkidle" });
  await expect(page.locator("main tbody [data-logo]")).toHaveCount(50);
  expect(pictures.filter((url) => /symbols/.test(url))).toHaveLength(1);
  expect(pictures.filter((url) => /\.svg/.test(url) && !/icon/.test(url))).toEqual([]);
  for (const ticker of ["NVDA", "BRK-B", "LIN"]) {
    await page.goto(`companies/${ticker}/`, { waitUntil: "networkidle" });
    const logo = page.locator("main header [data-logo] img");
    await expect(logo).toBeVisible();
    const box = (await logo.boundingBox())!;
    expect(box.height).toBeGreaterThan(8);
    expect(box.width).toBeLessThanOrEqual(150);
  }
  expect(pictures.filter((line) => !line.startsWith("200 http://localhost"))).toEqual([]);
});
