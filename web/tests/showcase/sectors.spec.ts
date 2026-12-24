import { expect, test } from "@playwright/test";

const SECTORS = [
  "communication-services", "consumer-discretionary", "consumer-staples", "energy", "financials", "health-care",
  "industrials", "information-technology", "materials", "real-estate", "utilities",
];

test("a sector in the sidebar opens its own page, and is marked there", async ({ page }) => {
  await page.goto("dashboard/");
  const main = page.getByRole("navigation", { name: "Main" });
  await main.getByRole("link", { name: /^Communication Services/ }).click();
  await expect(page).toHaveURL(/\/sectors\/communication-services\/$/);
  await expect(page.getByRole("heading", { level: 1 })).toHaveText("Communication Services");
  await expect(main.getByRole("link", { name: /^Communication Services/ })).toHaveAttribute("aria-current", "page");
  await expect(page.getByRole("list", { name: "Revenue, the largest first" }).getByRole("listitem")).toHaveCount(4);

  // From one sector to the next, the chart begins again with the companies of that one.
  await page.getByRole("navigation", { name: "Other sectors" }).getByRole("link", { name: "Energy" }).click();
  await expect(page).toHaveURL(/\/sectors\/energy\/$/);
  await expect(page.getByRole("list", { name: "Companies compared" }).getByRole("listitem")).toHaveText([
    "Chevron", "Marathon Petroleum", "ConocoPhillips",
  ]);
});

test("the name of a sector on a company's page leads to the sector", async ({ page }) => {
  await page.goto("companies/WELL/");
  await page.locator(".page-line").getByRole("link", { name: "Real Estate" }).click();
  await expect(page).toHaveURL(/\/sectors\/real-estate\/$/);
  // One company alone is shown over its years.
  await expect(page.getByRole("heading", { name: "Welltower, year by year" })).toBeVisible();
});

test("the towers and the list mark each other, and another figure has its own order", async ({ page }) => {
  await page.goto("sectors/information-technology/");
  const stage = page.getByRole("region", { name: "Side by side" });
  await stage.scrollIntoViewIfNeeded();
  const row = stage.locator('[data-points="MSFT"]');
  const tower = stage.locator('[data-with="MSFT"]');
  await row.hover({ position: { x: 5, y: 5 } });
  await expect(tower).toHaveAttribute("data-on", "");
  await expect(stage.locator(".drawing-name")).toHaveText(/^Microsoft · \$[\d.]+ billion$/);
  await page.mouse.move(0, 0);
  await expect(row).not.toHaveAttribute("data-on");

  await stage.getByRole("button", { name: "Net income" }).click();
  const rows = stage.getByRole("list", { name: "Net income, the largest first" }).getByRole("listitem");
  await expect(rows.first()).toContainText("Microsoft");
  await expect(rows.last()).toContainText("Intel");
  await expect(rows.last()).toContainText("\u2212$");
  // A value from an earlier year is not compared.
  await expect(stage.locator("[data-with]")).toHaveCount(9);
  await expect(stage).toContainText("Broadcom is not in this order: its newest figure here is from FY2024.");
});

test.describe("without JavaScript, on a phone", () => {
  test.use({ javaScriptEnabled: false, viewport: { width: 375, height: 812 } });

  test("every sector has its companies with their values, and nothing is cut off", async ({ page }) => {
    for (const sector of SECTORS) {
      await page.goto(`sectors/${sector}/`);
      const values = page.locator("[data-points] a[data-receipt]");
      expect(await values.count(), sector).toBeGreaterThan(1);
      for (const value of await values.all()) {
        const box = (await value.boundingBox())!;
        expect(box.x + box.width, sector).toBeLessThanOrEqual(375 - 16);
      }
    }
  });
});
