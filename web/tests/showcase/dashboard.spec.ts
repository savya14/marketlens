import { readFileSync } from "node:fs";

import { expect, test } from "@playwright/test";

test("the brand, the search and the theme are in the sidebar, which stays from page to page", async ({ page }) => {
  await page.goto("dashboard/");
  const side = page.getByRole("banner");
  const box = (await side.boundingBox())!;
  expect([box.x, box.y, box.width, box.height]).toEqual([0, 0, 256, page.viewportSize()!.height]);
  for (const name of [/^Search$/, /theme|dark|light/i]) await expect(side.getByRole("button", { name }).first()).toBeVisible();
  await side.evaluate((element) => element.setAttribute("data-same", ""));
  const places = page.getByRole("navigation", { name: "Main" });
  for (const [name, title] of [["Compare", "Compare"], ["Metrics", ""], ["How it is built", ""], ["About", "MarketLens shows"]] as const) {
    await places.getByRole("link", { name }).click();
    await expect(places.getByRole("link", { name })).toHaveAttribute("aria-current", "page");
    await expect(page.getByRole("heading", { level: 1 })).toContainText(title);
    await expect(side).toHaveAttribute("data-same", "");
  }
  await side.getByRole("link", { name: "marketlens" }).click();
  await expect(page.getByRole("heading", { level: 1 })).toContainText("See the filing");
  await expect(page.getByRole("navigation", { name: "Main" })).toHaveCount(0);
});

test("the bars are as high as their values, and each has its receipt by mouse and by keyboard", async ({ page }) => {
  await page.goto("dashboard/");
  const chart = page.getByRole("region", { name: "Largest by revenue" }).getByRole("group");
  const bars = chart.locator("[data-mark]");
  const count = await bars.count();
  expect(count).toBeGreaterThanOrEqual(5);
  await expect.poll(() => chart.locator("svg").evaluateAll((all) => all.flatMap((each) => each.getAnimations()).length)).toBe(0);
  const heights = await chart.locator("[data-spot]").evaluateAll((all) => all.map((bar) => bar.getBoundingClientRect().height));
  expect(heights).toEqual([...heights].sort((a, b) => b - a));

  await bars.first().focus();
  await page.keyboard.press("ArrowRight");
  await expect(bars.nth(1)).toBeFocused();
  await page.keyboard.press("End");
  await expect(bars.nth(count - 1)).toBeFocused();
  await bars.nth(1).click();
  await expect(page.getByRole("link", { name: /filing/i }).and(page.locator('[href^="https://www.sec.gov/"]')).last()).toBeVisible();
});

test("the ring says in numbers what it shows, and the parts are the whole", async ({ page }) => {
  await page.goto("dashboard/");
  const part = page.getByRole("region", { name: "Where the figures come from" });
  const number = (text: string) => Number(text.replace(/[^\d]/g, ""));
  const total = number(await part.locator("p").innerText());
  const counts = await part.getByRole("listitem").evaluateAll((all) => all.map((each) => each.textContent!));
  expect(counts.map((text) => number(text.split("·")[0]!)).reduce((sum, count) => sum + count, 0)).toBe(total);
});

test("the newest figures of all companies are saved as two files", async ({ page }) => {
  await page.goto("dashboard/");
  const save = async (name: string) => {
    const [file] = await Promise.all([page.waitForEvent("download"), page.getByRole("button", { name }).click()]);
    return { name: file.suggestedFilename(), text: readFileSync(await file.path(), "utf8") };
  };
  const csv = await save("Download CSV");
  expect(csv.name).toBe("marketlens-companies.csv");
  expect(csv.text).toMatch(/^NVIDIA,NVDA,Revenue,FY\d{4},.*https:\/\/www\.sec\.gov\//m);
  const json = await save("Download JSON");
  expect(json.name).toBe("marketlens-companies.json");
  const { companies } = JSON.parse(json.text);
  const listed = await page.getByRole("region", { name: "Companies" }).locator("tbody [data-name]").count();
  expect(companies).toHaveLength(listed);
});
