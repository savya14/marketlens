import { devices, expect, type Page, test } from "@playwright/test";

/** What came with the redesign: the search of every page, the filter of the filings, the theme. */

const NVDA_10K = "/filings/0001045810-25-000023";

const finder = (page: Page) => page.getByRole("dialog", { name: "Find a company" });

test("the search opens with a key, and leads to a view of a company", async ({ page }) => {
  await page.goto("/filings");
  const before = page.getByRole("link", { name: "8-K", exact: true });
  await before.focus();
  await page.keyboard.press("/");
  const field = finder(page).getByRole("combobox", { name: "Ticker or name" });
  await expect(field).toBeFocused();

  // Escape closes it, and the focus is back where it was.
  await page.keyboard.press("Escape");
  await expect(finder(page)).toBeHidden();
  await expect(before).toBeFocused();

  // The arrow keys choose the company and the view, while the focus stays in the field.
  await page.keyboard.press("ControlOrMeta+k");
  await page.keyboard.type("nvid");
  await expect(finder(page).getByRole("row")).toHaveCount(1);
  await page.keyboard.press("ArrowRight");
  await expect(field).toBeFocused();
  const chosen = finder(page).locator(`[id="${await field.getAttribute("aria-activedescendant")}"]`);
  await expect(chosen.getByRole("link")).toHaveAccessibleName("NVDA, NVIDIA: Financials");
  await page.keyboard.press("Enter");
  await expect(page).toHaveURL("/companies/NVDA/financials");
  await expect(finder(page)).toBeHidden();
});

test("the search says so when no company fits, and / stays a letter in a field", async ({ page }) => {
  await page.goto("/");
  const field = page.getByRole("searchbox", { name: "Search companies" });
  // Until the values are there, the field is a disabled one, and what is typed goes to the page.
  await expect(field).toBeEnabled();
  await field.pressSequentially("a/b");
  await expect(finder(page)).toBeHidden();

  await page.getByRole("banner").getByRole("button", { name: "Search", exact: true }).click();
  await page.keyboard.type("zzz");
  await expect(finder(page).getByRole("status")).toContainText("Nothing found for “zzz”.");
});

test("what is typed before the scripts have loaded is not lost", async ({ page }) => {
  let release = () => {};
  const held = new Promise<void>((done) => (release = done));
  await page.route(/\.js(\?|$)/, async (route) => {
    await held;
    await route.continue();
  });
  await page.goto("/", { waitUntil: "commit" });
  await page.getByRole("searchbox", { name: "Search companies" }).fill("nvid");
  release();

  await expect(page.getByRole("region", { name: "Companies" }).getByRole("row")).toHaveCount(2);
});

test("a sector of the sidebar leaves only its companies, and has its own address", async ({ page }) => {
  await page.goto("/");
  const sectors = page.getByRole("navigation", { name: "Main" }).getByRole("list", { name: "Sectors" });
  const sector = sectors.getByRole("link", { name: /^Information Technology/ });
  const count = Number(/(\d+) compan/.exec((await sector.textContent()) ?? "")?.[1]);
  expect(count).toBeGreaterThan(0);

  await sector.click();
  await expect(page).toHaveURL("/?sector=information-technology");
  // The list is further down the page since there is a chart above it, so it comes into view.
  await expect(page.getByRole("searchbox", { name: "Search companies" })).toBeInViewport();
  // "true" and no longer "page": the page is the dashboard, and the sector is a filter on it.
  await expect(sector).toHaveAttribute("aria-current", "true");
  const companies = page.getByRole("region", { name: "Companies" });
  await expect(companies.getByRole("row")).toHaveCount(count + 1);
  await page.reload();
  await expect(companies.getByRole("row")).toHaveCount(count + 1);

  // The list has a filter of its own instead of a button that only takes this one back.
  await companies.getByRole("combobox", { name: "Sector" }).selectOption("All sectors");
  await expect(page).not.toHaveURL(/sector=/);
  await expect(companies.getByRole("row")).not.toHaveCount(count + 1);

  // Anything else is no filter.
  await page.goto("/?sector=tulips");
  await expect(companies.getByRole("combobox", { name: "Sector" })).toHaveValue("");
});

test("the sidebar stays narrow after a reload", async ({ page }) => {
  await page.goto("/");
  const width = async () => (await page.getByRole("banner").boundingBox())?.width;
  const whole = (await width()) ?? 0;

  await page.getByRole("button", { name: "Make the sidebar narrow" }).click();
  // It glides there.
  const narrow = 49;
  await expect.poll(width).toBe(narrow);
  await page.reload();
  expect(await width()).toBe(narrow);
  await expect(page.getByRole("link", { name: "Filings", exact: true })).toBeVisible(); // still by name

  await page.getByRole("button", { name: "Show the whole sidebar" }).click();
  await expect.poll(width).toBe(whole);
});

test("the filings of one form have their own address", async ({ page }) => {
  await page.goto("/filings");
  const forms = page.getByRole("navigation", { name: "Form" });
  await expect(forms.getByRole("link", { name: "10-K and 10-Q" })).toHaveAttribute("aria-current", "page");

  await forms.getByRole("link", { name: "10-Q", exact: true }).click();
  await expect(page).toHaveURL("/filings?form=10-Q");
  await expect(page.getByRole("link", { name: / 10-Q filed / }).first()).toBeVisible();
  await expect(page.getByRole("link", { name: / 10-K filed / })).toHaveCount(0);

  await page.reload();
  await expect(forms.getByRole("link", { name: "10-Q", exact: true })).toHaveAttribute("aria-current", "page");

  // We have no page for an 8-K, so its only link leads to the SEC.
  await page.goto("/filings?form=8-K");
  await expect(page.locator('main a[href^="/filings/"]')).toHaveCount(0);

  // Anything else is no filter, and never reaches the API.
  await page.goto("/filings?form=S-1");
  await expect(forms.getByRole("link", { name: "10-K and 10-Q" })).toHaveAttribute("aria-current", "page");
});

test("older filings are loaded in the browser", async ({ page }) => {
  await page.goto("/filings");
  const more = page.getByRole("button", { name: "Load older filings" });
  test.skip((await more.count()) === 0, "this database has only one page of filings");
  const reports = page.getByRole("link", { name: / filed .*, on sec\.gov$/ });
  const before = await reports.count();

  await more.click();
  await expect.poll(() => reports.count()).toBeGreaterThan(before);
});

test("the theme stays after a reload, and is there before the first paint", async ({ page }) => {
  await page.emulateMedia({ colorScheme: "light" });
  await page.goto("/");
  await page.getByRole("button", { name: /dark/i }).click();
  await expect(page.locator("html")).toHaveAttribute("data-theme", "dark");
  const ground = () => page.evaluate(() => getComputedStyle(document.body).backgroundColor);
  const dark = await ground();

  // Read while the document is still being parsed.
  await page.addInitScript(() => {
    document.addEventListener("DOMContentLoaded", () => {
      Object.assign(window, { themeAtStart: document.documentElement.dataset.theme });
    });
  });
  await page.reload();
  expect(await page.evaluate(() => Reflect.get(window, "themeAtStart"))).toBe("dark");
  expect(await ground()).toBe(dark);
});

test("the chosen theme holds where there is no such company", async ({ page }) => {
  await page.emulateMedia({ colorScheme: "light" });
  await page.goto("/");
  await page.getByRole("button", { name: /dark/i }).click();
  await page.goto("/companies/XXXX");
  await expect(page.getByRole("heading", { name: "This company is not here" })).toBeVisible();
  await expect(page.locator("html")).toHaveAttribute("data-theme", "dark");
});

test.describe("without JavaScript", () => {
  test.use({ javaScriptEnabled: false });

  test("numbers, their filings and the text of a report can be read", async ({ page }) => {
    await page.goto("/companies/NVDA/financials");
    await expect(page.getByRole("link", { name: "130,497", exact: true })).toHaveAttribute(
      "href",
      /^https:\/\/www\.sec\.gov\/.*0001045810-25-000023/,
    );
    await expect(page.getByRole("button")).toHaveCount(0);

    await page.goto(`${NVDA_10K}?item=1A`);
    await expect(page.getByText(/^The following risk factors should be considered/)).toBeVisible();

    // What needs JavaScript says so, and where to go instead.
    await page.goto("/compare?tickers=NVDA,AAPL");
    await expect(page.getByText("Loading the figures…")).toBeHidden();
    await page.getByRole("link", { name: "see all companies" }).click();
    await expect(page.getByRole("region", { name: "Companies" }).getByRole("row")).not.toHaveCount(0);
  });
});

test("a row of the financials decides what is drawn", async ({ page }) => {
  await page.goto("/companies/NVDA/financials");
  await expect(page.getByRole("heading", { name: "Revenue", exact: true })).toBeVisible();

  await page.getByRole("link", { name: "Total assets" }).click();
  await expect(page).toHaveURL("/companies/NVDA/financials?metric=total_assets");
  await expect(page.getByRole("heading", { name: "Total assets", exact: true })).toBeVisible();
  await expect(page.getByRole("group", { name: /^Total assets as a chart/ })).toBeVisible();
});

test("the Tab key goes from a search to the next control, and not into its list", async ({ page }) => {
  await page.goto("/compare?tickers=NVDA");
  // The chart is the next thing that takes the focus, and it arrives a moment after the field.
  await expect(page.getByRole("figure").getByRole("link", { name: /^NVIDIA FY/ }).first()).toBeVisible();
  const field = page.getByRole("combobox", { name: "Company" });
  await field.focus();
  await expect(page.getByRole("listbox", { name: "Company" })).toBeVisible();
  await page.keyboard.press("Tab");
  await expect(page.getByRole("listbox", { name: "Company" })).toBeHidden();
  await expect(page.locator("a:focus, button:focus")).toHaveCount(1);

  await page.keyboard.press("ControlOrMeta+k");
  const palette = page.getByRole("dialog");
  await expect(palette.getByRole("row")).not.toHaveCount(0);
  await page.keyboard.press("Tab");
  await expect(palette.getByRole("button", { name: "Close" })).toBeFocused();
  await page.keyboard.press("Tab");
  await expect(palette.getByRole("grid")).not.toBeFocused();
});

test("words are found in the loaded part of a section, and then in all of it", async ({ page }) => {
  await page.goto(`${NVDA_10K}?item=1A`);
  const field = page.getByRole("searchbox", { name: "Find in this section" });
  await field.fill("supply");
  const count = page.getByRole("search").getByRole("status");
  await expect(count).toHaveText(/^1 of \d+$/);
  await expect(page.getByText("Searched: the first 20,000 of 110,756 characters.")).toBeVisible();
  const part = Number((await count.textContent())?.split(" ").at(-1));

  await page.keyboard.press("Enter");
  await expect(count).toHaveText(`2 of ${part}`);
  await page.keyboard.press("Shift+Enter");
  await expect(count).toHaveText(`1 of ${part}`);

  await page.getByRole("button", { name: "Load the rest" }).click();
  await expect(page.getByText("End of the section: 110,756 of 110,756 characters.")).toBeVisible();
  await expect(page.getByText(/^Searched:/)).toHaveCount(0);
  await expect
    .poll(async () => Number((await count.textContent())?.split(" ").at(-1)))
    .toBeGreaterThan(part);
});

test.describe("on a phone", () => {
  const { viewport, userAgent, hasTouch, isMobile } = devices["iPhone 15"];
  test.use({ viewport, userAgent, hasTouch, isMobile });

  test("the places are in a drawer", async ({ page }) => {
    await page.goto("/");
    await page.getByRole("button", { name: "Menu" }).tap();
    const drawer = page.getByRole("dialog", { name: "Menu" });
    await drawer.getByRole("link", { name: "Filings" }).tap();

    await expect(page).toHaveURL("/filings");
    await expect(drawer).toBeHidden();
  });

  test("the sections of a filing are a sheet", async ({ page }) => {
    await page.goto(NVDA_10K);
    await page.getByRole("button", { name: /^Sections, now Item 1/ }).tap();
    const sheet = page.getByRole("dialog", { name: "Sections" });
    await sheet.getByRole("link", { name: "Item 1A", exact: true }).tap();

    await expect(page).toHaveURL(`${NVDA_10K}?item=1A`);
    await expect(sheet).toBeHidden();
    await expect(page.getByRole("heading", { name: "Item 1A: Risk factors" })).toBeVisible();
  });
});
