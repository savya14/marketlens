import { expect, test } from "@playwright/test";

/**
 * The pages through Caddy. They pass on the test data of CI (tests/api_seed.py) and on a full local
 * database: both have NVIDIA's 10-K for fiscal 2025 with its long risk factors.
 */
const NVDA_10K = "0001045810-25-000023";

test("search leads to a company, and its key figures to all of them", async ({ page }) => {
  await page.goto("/");
  // A list since the second redesign: beside the companies there is no room for columns.
  await expect(
    page.getByRole("region", { name: "Latest filings" }).getByRole("listitem").first(),
  ).toBeVisible();

  const companies = page.getByRole("region", { name: "Companies" });
  await companies.getByRole("searchbox", { name: "Search companies" }).fill("nvid");
  await expect(companies.getByRole("row")).toHaveCount(2);
  await companies.getByRole("link", { name: "NVIDIA" }).click();

  await expect(page).toHaveURL("/companies/NVDA");
  await expect(page.getByRole("heading", { level: 1 })).toContainText("NVIDIA");
  const key = page.getByRole("region", { name: "Key financials" });
  await expect(key.getByRole("rowheader")).toHaveCount(6);
  await expect(key.getByRole("link", { name: "130,497" })).toHaveAttribute(
    "href",
    /^https:\/\/www\.sec\.gov\//,
  );

  // The same six by quarter, on the same page.
  await key.getByRole("button", { name: "Quarters" }).click();
  await expect(key.getByRole("columnheader", { name: /^Q\d FY/ }).first()).toBeVisible();
  await key.getByRole("button", { name: "Years" }).click();

  await key.getByRole("link", { name: "All 18 metrics" }).click();
  await expect(page.getByRole("rowheader")).toHaveCount(18);
  await page.getByRole("navigation", { name: "Period" }).getByRole("link", { name: "Quarters" }).click();
  await expect(page).toHaveURL("/companies/NVDA/financials?period=quarterly");
  await expect(page.getByRole("columnheader", { name: /^Q4 FY/ }).first()).toBeVisible();
});

test("a comparison is made in the browser and kept in the address", async ({ page }) => {
  await page.goto("/compare?tickers=NVDA");
  await expect(page.getByRole("rowheader", { name: /NVIDIA/ })).toBeVisible();

  // A search with a list since the redesign: Enter takes the first company that fits.
  await page.getByRole("combobox", { name: "Company" }).fill("apple");
  await expect(page.getByRole("option", { name: "AAPL" })).toBeVisible();
  await page.keyboard.press("Enter");
  // A button chooses one of the six key metrics, in place.
  await page.getByRole("navigation", { name: "Metric" }).getByRole("link", { name: "Net income" }).click();

  await expect(page).toHaveURL("/compare?tickers=NVDA,AAPL&metric=net_income");
  await expect(page.getByRole("rowheader")).toHaveCount(2);
  await expect(page.getByRole("group", { name: /^Net income.* as a chart/ })).toBeVisible();

  await page.reload();
  await expect(page.getByRole("rowheader")).toHaveCount(2);
  await page.getByRole("button", { name: "Remove NVIDIA" }).click();
  await expect(page.getByRole("rowheader")).toHaveCount(1);
});

test("a visitor over the limit is told how long to wait, and can try again", async ({ page }) => {
  let refused = true;
  // The chart asks for each company by itself since the dashboard, so that a second one does not load the first again.
  await page.route("**/v1/companies/NVDA/financials?*", async (route) => {
    if (!refused) return route.continue();
    await route.fulfill({ status: 429, headers: { "Retry-After": "7" }, json: { detail: "x" } });
  });

  await page.goto("/compare?tickers=NVDA");
  await expect(page.getByText("Try again in 7 s")).toBeVisible();
  refused = false;
  await page.getByRole("button", { name: "Try again" }).click();

  await expect(page.getByRole("rowheader")).toHaveCount(1);
});

test("a long section is read one window after another", async ({ page }) => {
  await page.goto(`/filings/${NVDA_10K}`);
  await page.getByRole("link", { name: "Item 1A", exact: true }).click();
  await expect(page.getByRole("heading", { name: "Item 1A: Risk factors" })).toBeVisible();
  await expect(page.getByText("Shown so far: 20,000 of 110,756 characters.")).toBeVisible();
  const paragraphs = page.getByRole("article").getByRole("paragraph");
  const before = await paragraphs.count();
  expect(before).toBeGreaterThan(10); // not one block of text

  await page.getByRole("button", { name: "Load more" }).click();
  await expect(page.getByText("Shown so far: 70,000 of 110,756 characters.")).toBeVisible();
  expect(await paragraphs.count()).toBeGreaterThan(before);

  await page.getByRole("button", { name: "Load more" }).click();
  await expect(page.getByText("End of the section: 110,756 of 110,756 characters.")).toBeVisible();
  await expect(page.getByRole("button", { name: "Load more" })).toHaveCount(0);
});

test("what does not exist is a 404 with a way back", async ({ page }) => {
  for (const path of [
    "/companies/ZZZZ",
    "/companies/ZZZZ/financials",
    "/filings/not-a-number",
    "/filings/0000000000-00-000000",
    `/filings/${NVDA_10K}?item=99`,
    "/nothing",
  ]) {
    const response = await page.goto(path);
    expect(response?.status(), path).toBe(404);
    await expect(page.getByRole("heading", { level: 1 })).toHaveText(
      path.startsWith("/companies/") ? "This company is not here" : "This page does not exist",
    );
    await expect(page.getByRole("link", { name: /^See all/ }).first()).toBeVisible();
  }
});

test("a well-known company that we do not have is answered by name", async ({ page }) => {
  await page.goto("/companies/UBER");
  await expect(page.getByText(/^We don't have Uber yet\. MarketLens covers \d+ US companies\.$/)).toBeVisible();

  // The search of the page leads to one that we have.
  await page.getByRole("main").getByRole("combobox", { name: "Find a company" }).fill("gogle");
  await page.keyboard.press("Enter");
  await expect(page).toHaveURL("/companies/GOOGL");
});

test("every page says how old its data is, and follows an update to its end", async ({ page }) => {
  await page.goto("/compare");
  await expect(page.getByRole("contentinfo")).toContainText(/Filings up to \w{3} \d{1,2}, \d{4}\./);

  const answer = { newest_filing: "2026-12-18", last_update: null, state: "updating" };
  await page.route("**/v1/status", (route) => route.fulfill({ json: answer }));
  await page.clock.install();
  await page.reload();
  await expect(page.getByRole("contentinfo")).toContainText("Updating now…");

  Object.assign(answer, { last_update: "2026-12-23T08:35:00Z", state: "idle" });
  await page.clock.runFor(10_000);
  await expect(page.getByRole("contentinfo")).toContainText("Last update: Dec 23, 2026,");
  await expect(page.getByRole("contentinfo")).not.toContainText("Updating now…");
});
