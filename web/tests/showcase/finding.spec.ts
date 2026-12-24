import { devices, expect, test } from "@playwright/test";

/** Finding a company: from the start page, in the lists, and one that is not there. */

test("the list opens on focus, and Enter leads to the company", async ({ page }) => {
  await page.goto("companies/nothing/");
  const field = page.getByRole("main").getByRole("combobox");
  await field.focus();
  const list = page.getByRole("main").getByRole("listbox");
  await expect(list).toBeVisible();
  expect(await list.getByRole("option").count()).toBeGreaterThanOrEqual(5);
  await expect(list.getByRole("group", { name: "Energy" })).toBeAttached();

  await field.fill("google");
  await expect(list.getByRole("option")).toHaveText([/^Alphabet · Google/]);
  await page.keyboard.press("Escape");
  await expect(list).toBeHidden();
  await field.fill("gogle");
  await page.keyboard.press("Enter");
  await expect(page).toHaveURL(/\/companies\/GOOGL\/$/);
  await expect(page.getByRole("heading", { level: 1 })).toContainText("Alphabet");
});

test("a company that we do not have is answered by name, also at its own address", async ({ page }) => {
  await page.goto("companies/nothing/");
  await page.getByRole("main").getByRole("combobox").fill("uber");
  const answer = /^We don't have Uber yet\. MarketLens covers \d+ US companies\.$/;
  await expect(page.getByRole("main").getByText(answer).filter({ visible: true }).first()).toBeVisible();

  const response = await page.goto("companies/UBER/");
  expect(response?.status()).toBe(404);
  await expect(page.getByText(answer)).toBeVisible();
  await expect(page.getByText("In the same sector:")).toBeVisible();
  await page.getByRole("main").getByRole("link", { name: /^See all \d+$/ }).click();
  await expect(page).toHaveURL(/\/companies\/$/);
});

test("an address with a company of ours that does not exist leads to that company", async ({ page }) => {
  for (const [path, name] of [["companies/AAPL/foo/", "Apple"], ["companies/WELL/news/", "Welltower"], ["companies/google/", "Alphabet"]] as const) {
    expect((await page.goto(path))?.status()).toBe(404);
    await expect(page.getByRole("main")).toContainText(`Did you mean: ${name}`);
  }
  await page.getByRole("main").getByRole("link", { name: "Alphabet" }).click();
  await expect(page).toHaveURL(/\/companies\/GOOGL\/$/);
});

test("the list of companies is searched and filtered in its address, and the typed text stays behind the #", async ({
  page,
}) => {
  await page.goto("companies/?sector=energy");
  const names = page.locator("#content th [data-name]");
  await expect(names).toHaveText([/Chevron/, /ConocoPhillips/, /Marathon Petroleum/]);
  await page.getByRole("searchbox", { name: "Search companies" }).fill("chev");
  await expect(names).toHaveCount(1);
  await expect(page).toHaveURL(/\/companies\/\?sector=energy#q=chev$/);
  await page.reload();
  await expect(names).toHaveText([/Chevron/]);
});

test("the dashboard sorts and filters its table, and a click on a row opens the company", async ({ page }) => {
  await page.goto("dashboard/");
  const table = page.getByRole("region", { name: "Companies" });
  const first = table.locator("tbody tr").first();
  const cash = table.getByRole("columnheader", { name: "Cash", exact: true });
  await expect(table.getByRole("columnheader", { name: "Revenue", exact: true })).toHaveAttribute("aria-sort", "descending");

  await cash.getByRole("button").click();
  await expect(cash).toHaveAttribute("aria-sort", "descending");
  await expect(first).toContainText("JPMorgan Chase");
  await cash.getByRole("button").click();
  await expect(cash).toHaveAttribute("aria-sort", "ascending");
  await expect(first).not.toContainText("JPMorgan Chase");

  await table.getByRole("combobox", { name: "Sector" }).selectOption({ label: "Utilities (2)" });
  await expect(page).toHaveURL(/\?sector=utilities$/);
  await expect(table.locator("tbody tr")).toHaveCount(2);

  await first.locator("td").first().click();
  await expect(page).toHaveURL(/\/companies\/(NEE|SO)\/$/);
});

test("the figures of a company are saved as a file, by quarter too", async ({ page }) => {
  await page.goto("companies/TSLA/financials/quarterly/");
  const [download] = await Promise.all([
    page.waitForEvent("download"),
    page.getByRole("button", { name: /CSV/ }).click(),
  ]);
  expect(download.suggestedFilename()).toBe("marketlens-TSLA-quarterly.csv");
  const stream = await download.createReadStream();
  let text = "";
  for await (const part of stream) text += part;
  expect(text.split("\r\n")[0]?.replace("\uFEFF", "")).toBe(
    "Metric,Period,Start,End,Exact value,Unit,How it was obtained,Accession number,Source",
  );
  expect(text).toMatch(/https:\/\/www\.sec\.gov\//);
});

test.describe("on a phone", () => {
  const { viewport, userAgent, hasTouch, isMobile } = devices["iPhone 15"];
  test.use({ viewport, userAgent, hasTouch, isMobile });

  test("the search is a sheet with the field on top, and a tap opens a receipt and not sec.gov", async ({
    page,
    context,
  }) => {
    await page.goto("./");
    await page.getByRole("banner").getByRole("button", { name: "Find a company" }).filter({ visible: true }).tap();
    const sheet = page.getByRole("dialog", { name: "Find a company" });
    const field = sheet.getByRole("combobox");
    await expect(field).toBeFocused();
    expect((await field.boundingBox())?.y).toBeLessThan(40);
    await field.fill("coke");
    await sheet.getByRole("link", { name: /Coca-Cola/ }).first().tap();
    await expect(page).toHaveURL(/\/companies\/KO\/$/);

    await page.locator("main table [data-receipt]").first().tap();
    const receipt = page.getByRole("dialog", { name: "Where this number comes from" });
    await expect(receipt.getByRole("link", { name: /^Open the filing/ })).toBeVisible();
    expect(context.pages()).toHaveLength(1);
    await receipt.getByRole("button", { name: "Close" }).tap();
    await expect(receipt).toHaveCount(0);
  });
});

test("no table is cut off on a phone, and its rows reach the side of its frame", async ({ page }) => {
  // A cell over more columns than are visible adds an empty one, and all other rows end before it.
  await page.setViewportSize({ width: 375, height: 812 });
  for (const path of ["dashboard/", "companies/", "companies/BRK-B/financials/", "metrics/"]) {
    await page.goto(path);
    const early = await page.locator("table").evaluateAll((tables) =>
      tables.flatMap((table) => {
        const { right, width } = table.getBoundingClientRect();
        return [...(table as HTMLTableElement).rows].flatMap(({ cells }) => {
          const seen = [...cells].map((cell) => cell.getBoundingClientRect()).filter((cell) => cell.width > 1);
          const end = Math.max(...seen.map((cell) => cell.right));
          return width > 1 && seen.length > 0 && Math.abs(right - end) > 2 ? [cells[0]?.textContent] : [];
        });
      }),
    );
    expect(early, path).toEqual([]);
    const hidden = await page.locator("[data-slot=table-container]").evaluateAll((frames) =>
      frames.map(({ scrollHeight, clientHeight }) => scrollHeight - clientHeight).filter((rest) => rest > 1),
    );
    expect(hidden, `${path}: rows that only a scroll inside of the table shows`).toEqual([]);
  }
});

test("a company that is clicked right after typing opens, and Back shows what was typed", async ({ page }) => {
  await page.goto("companies/");
  await page.getByRole("searchbox", { name: "Search companies" }).fill("nvid");
  await page.locator("#content th a", { hasText: "NVIDIA" }).first().click();
  await expect(page).toHaveURL(/\/companies\/NVDA\/$/);

  await page.goBack();
  await expect(page).toHaveURL(/#q=nvid$/);
  await expect(page.getByRole("searchbox", { name: "Search companies" })).toHaveValue("nvid");
});

test("the first screen has the command that installs the app, and one click copies all of it", async ({ page, context }) => {
  await context.grantPermissions(["clipboard-read", "clipboard-write"]);
  await page.goto("./");
  const words = page.locator(".hero-words");
  // One search is enough, and it is in the header.
  await expect(words.getByRole("combobox")).toHaveCount(0);
  await words.getByRole("button", { name: "Copy the command" }).click();
  await expect(words.getByRole("status")).toHaveText("Copied");
  const copied = await page.evaluate(() => navigator.clipboard.readText());
  expect(copied).toMatch(/^curl -fsSL https:\/\/github\.com\/savya14\/marketlens\/releases\/.+ bash$/);
  expect(copied).toBe(await page.locator("#install pre").textContent());
});

test("Install in the sidebar opens its own page beside it, and every command there can be copied", async ({ page, context }) => {
  await context.grantPermissions(["clipboard-read", "clipboard-write"]);
  await page.goto("dashboard/");
  const places = page.getByRole("navigation", { name: "Main" });
  await places.getByRole("link", { name: "Install" }).click();
  await expect(page).toHaveURL(/\/install\/$/);
  await expect(page.getByRole("heading", { level: 1 })).toHaveText("Install MarketLens");
  await expect(places.getByRole("link", { name: "Install" })).toHaveAttribute("aria-current", "page");
  const content = page.locator("main");
  const copied = () => page.evaluate(() => navigator.clipboard.readText());
  const install = await content.locator("pre").first().textContent();
  for (const name of ["Copy the command", "Copy the install command"]) {
    await content.getByRole("button", { name, exact: true }).click();
    await expect.poll(copied).toBe(install);
    await page.evaluate(() => navigator.clipboard.writeText(""));
  }
  // Each of the others stands beside its command.
  const others = content.locator("pre + button");
  await expect(others).toHaveCount(4);
  for (const button of await others.all()) {
    await button.click();
    await expect.poll(copied).toBe(await button.locator("xpath=preceding-sibling::pre").textContent());
  }
});
