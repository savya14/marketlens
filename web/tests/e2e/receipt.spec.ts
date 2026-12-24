import { devices, expect, type Page, test } from "@playwright/test";

/** The receipt of a value: with the mouse, with the keyboard and with a finger. */

/** While it closes, a picture of the last one can be there for a moment; it is `inert`. */
const receipt = (page: Page) => page.locator('[aria-label="Where this number comes from"]:not([inert])');
const value = (page: Page, name: string) => page.getByRole("link", { name, exact: true });

test("a mouse on a value shows where it comes from", async ({ page }) => {
  await page.goto("/companies/NVDA");
  await value(page, "130,497").hover();

  await expect(receipt(page)).toContainText("130,497,000,000 USD");
  await expect(receipt(page)).toContainText("Jan 29, 2024 to Jan 26, 2025");
  await expect(receipt(page)).toContainText("us-gaap:Revenues");
  await expect(receipt(page)).toContainText("Reported by the company in this filing.");
  await expect(
    receipt(page).getByRole("link", { name: "Open the filing on sec.gov" }),
  ).toHaveAttribute("href", /^https:\/\/www\.sec\.gov\/.*0001045810-25-000023/);

  // The same panel, for the next value.
  await value(page, "60,922").hover();
  await expect(receipt(page)).toHaveCount(1);
  await expect(receipt(page)).toContainText("60,922,000,000 USD");

  await page.keyboard.press("Escape");
  await expect(receipt(page)).toHaveCount(0);

  // It stays open while the pointer goes into it, and leads to our own page of the filing.
  await value(page, "130,497").hover();
  await receipt(page).getByRole("link", { name: "Read it here" }).click();
  await expect(page).toHaveURL("/filings/0001045810-25-000023");
  await expect(receipt(page)).toHaveCount(0);
});

test("the keyboard reaches a receipt and the links in it", async ({ page }) => {
  await page.goto("/companies/NVDA");
  await value(page, "130,497").focus();
  await expect(receipt(page)).toContainText("130,497,000,000 USD");

  // In the order in which they stand there. The words are explained only for who asks.
  await page.keyboard.press("Tab");
  await expect(receipt(page).getByRole("button", { name: "Copy the number" })).toBeFocused();
  await page.keyboard.press("Tab");
  await expect(receipt(page).getByText("What is this?")).toBeFocused();
  await expect(receipt(page).getByText("Accession number: ")).toBeHidden();
  await page.keyboard.press("Enter");
  await expect(receipt(page).getByText("Accession number: ")).toBeVisible();
  await page.keyboard.press("Tab");
  await expect(
    receipt(page).getByRole("link", { name: "Open the filing on sec.gov" }),
  ).toBeFocused();
  await page.keyboard.press("Tab");
  await expect(receipt(page).getByRole("link", { name: "Read it here" })).toBeFocused();
  await page.keyboard.press("Tab");
  await expect(value(page, "60,922")).toBeFocused();
  await expect(receipt(page)).toContainText("60,922,000,000 USD");

  await page.keyboard.press("Escape");
  await expect(receipt(page)).toHaveCount(0);
  await expect(value(page, "60,922")).toBeFocused();
});

test("Tab goes from a receipt to the next link that can be seen", async ({ page }) => {
  await page.goto("/companies/NVDA");
  // Such links are in the lens of the showcase: the passages that are not chosen.
  await value(page, "130,497").evaluate((link: HTMLElement) => {
    const hidden = link.cloneNode(true) as HTMLElement;
    hidden.style.visibility = "hidden";
    link.after(hidden);
  });
  await value(page, "130,497").focus();
  await expect(receipt(page)).toBeVisible();
  // Four stops in the receipt, and then the next value.
  for (let step = 0; step < 5; step++) await page.keyboard.press("Tab");

  await expect(value(page, "60,922")).toBeFocused();
});

test.describe("with a finger", () => {
  const { viewport, userAgent, hasTouch, isMobile } = devices["iPhone 15"];
  test.use({ viewport, userAgent, hasTouch, isMobile });

  test("the first tap opens a sheet and not sec.gov", async ({ page, context }) => {
    await page.goto("/companies/NVDA");
    await value(page, "130,497").tap();

    const sheet = page.getByRole("dialog", { name: "Where this number comes from" });
    await expect(sheet).toContainText("130,497,000,000 USD");
    expect(context.pages()).toHaveLength(1);
    const button = await sheet.getByRole("link", { name: /^Open the filing/ }).boundingBox();
    expect(button?.height).toBeGreaterThanOrEqual(44);

    await sheet.getByRole("button", { name: "Close" }).tap();
    await expect(sheet).toHaveCount(0);
    await expect(value(page, "130,497")).toBeFocused();
  });
});

/** In a chart: pointing at a mark, or reaching it with the keyboard, shows only its period and its value. */
const label = (page: Page) => page.locator("[data-mark-label]");

test("a receipt stays when the mark of another company lies on its own", async ({ page }) => {
  await page.goto("/compare?tickers=NVDA,AAPL");
  const mark = page.getByRole("link", { name: /^NVIDIA FY2025: / });
  await mark.evaluate((link) => {
    link.closest("svg")?.append(link.querySelector("rect")?.cloneNode() ?? "");
  });
  await page.evaluate(() => window.scrollTo(0, 120));
  await mark.focus();
  await expect(label(page)).toContainText("$130.5 billion");
  await expect(receipt(page)).toHaveCount(0);
  await page.keyboard.press("Enter");
  await expect(receipt(page)).toContainText("130,497,000,000 USD");

  // When the page scrolls, the panel looks whether its value is still there. Upwards: the mark moves away
  // from the panel above it, which would count as well.
  await page.evaluate(async () => {
    window.scrollBy(0, -60);
    for (let frame = 0; frame < 10; frame++) await new Promise(requestAnimationFrame);
  });
  await expect(receipt(page)).toContainText("130,497,000,000 USD");
});

test("a receipt fits into a window at 400% zoom", async ({ page }) => {
  await page.setViewportSize({ width: 320, height: 256 });
  await page.goto("/companies/NVDA");
  await value(page, "130,497").focus();
  await expect(receipt(page)).toBeVisible();
  for (let step = 0; step < 3; step++) await page.keyboard.press("Tab");

  const link = receipt(page).getByRole("link", { name: "Open the filing on sec.gov" });
  await expect(link).toBeFocused();
  await expect(link).toBeInViewport({ ratio: 1 });
  const box = await receipt(page).boundingBox();
  expect(box?.y).toBeGreaterThanOrEqual(0);
  expect((box?.y ?? 0) + (box?.height ?? 0)).toBeLessThanOrEqual(256);
});

test("a value with the focus is not behind the first column", async ({ page }) => {
  await page.setViewportSize({ width: 375, height: 700 });
  await page.goto("/companies/NVDA");
  // Backwards from the oldest year, for which the table is scrolled to its end.
  for (const name of ["26,914", "26,974", "60,922", "130,497", "215,938"]) {
    await value(page, name).focus();
    const onTop = await value(page, name).evaluate((link) => {
      const { left, top, width, height } = link.getBoundingClientRect();
      return [0.1, 0.5, 0.9].map((part) =>
        link.contains(document.elementFromPoint(left + width * part, top + height / 2)),
      );
    });
    expect(onTop, name).toEqual([true, true, true]);
  }
});

test("the arrow keys go through the years of a chart", async ({ page }) => {
  await page.goto("/companies/NVDA");
  const chart = page.getByRole("group", { name: /^Revenue as a chart/ });
  await chart.getByRole("link", { name: /^Revenue FY2025/ }).focus();
  await expect(label(page)).toContainText("$130.5 billion");
  await page.keyboard.press("Enter");
  await expect(receipt(page)).toContainText("130,497,000,000 USD");
  await page.keyboard.press("Escape");
  await expect(receipt(page)).toHaveCount(0);

  await page.keyboard.press("ArrowLeft");
  await expect(chart.getByRole("link", { name: /^Revenue FY2024/ })).toBeFocused();
  await expect(label(page)).toContainText("$60.9 billion");
  // The same value in the table is lit as well.
  await expect(value(page, "60,922")).toHaveAttribute("data-twin");

  await page.keyboard.press("Home");
  await expect(chart.getByRole("link").first()).toBeFocused();
});

test("a mouse on a chart shows a small label, and a click the receipt, which covers no sentence", async ({ page }) => {
  await page.goto("/companies/NVDA");
  const chart = page.getByRole("group", { name: /^Revenue as a chart/ });
  const mark = chart.getByRole("link", { name: /^Revenue FY2025/ });
  await mark.hover();
  await expect(label(page)).toContainText("$130.5 billion");
  await page.waitForTimeout(400);
  await expect(receipt(page)).toHaveCount(0);

  await mark.click();
  await expect(receipt(page)).toContainText("130,497,000,000 USD");
  expect(page.context().pages()).toHaveLength(1);
  const box = await receipt(page).boundingBox();
  for (const what of [page.getByRole("heading", { level: 1 }), page.getByText(/^NVIDIA reported revenue of/)]) {
    const under = await what.boundingBox();
    const apart =
      !box || !under || box.y >= under.y + under.height || box.y + box.height <= under.y || box.x >= under.x + under.width;
    expect(apart).toBe(true);
  }
});
