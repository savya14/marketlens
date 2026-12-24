import { expect, type Page, test } from "@playwright/test";

/** What of the chosen row can be seen: its name, and whether something lies over its upper or lower end. */
const chosen = (page: Page) =>
  page.evaluate(() => {
    const id = document.activeElement?.getAttribute("aria-activedescendant");
    const found = id ? document.getElementById(id) : null;
    const row = found?.closest("[role=row], [role=option]");
    if (!row) return "nothing is chosen";
    const { left, top, bottom } = row.getBoundingClientRect();
    const covered = [top + 1, bottom - 1].some((y) => !row.contains(document.elementFromPoint(left + 40, y)));
    return covered ? `covered: ${row.textContent}` : "seen";
  });

for (const [name, path, open] of [
  ["the search of the header", "./", async (page: Page) => page.keyboard.press("ControlOrMeta+k")],
  ["the search in a page", "companies/nothing/", async (page: Page) => page.getByRole("main").getByRole("combobox").click()],
] as const) {
  test(`${name}: the chosen company is never behind the title of its sector`, async ({ page }) => {
    await page.goto(path);
    await open(page);
    const rows = page.locator("[role=grid] [role=row], [role=listbox] [role=option]").filter({ visible: true });
    await expect.poll(() => rows.count()).toBeGreaterThanOrEqual(5);
    const count = await rows.count();
    // The pointer rests on the list, as a hand does that has just opened it; it must not take the choice back.
    await rows.nth(3).hover();

    for (const key of ["ArrowDown", "ArrowUp"])
      for (let step = 0; step < count + 2; step++) {
        await page.keyboard.press(key);
        expect(await chosen(page), `${key} ${step + 1}`).toBe("seen");
      }
  });
}

test("nothing of a sector that is scrolled away is left below the field of the search", async ({ page }) => {
  await page.goto("companies/");
  await page.keyboard.press("ControlOrMeta+k");
  const titles = page.locator("dialog [role=rowgroup] > p");
  await expect(titles.first()).toBeVisible();
  // At no place of the list do two titles stand closer to each other than a row is high.
  const closest = await page.locator("dialog [role=grid]").evaluate(async (grid) => {
    const list = grid.parentElement!;
    let least = Infinity;
    for (let at = 0; at < list.scrollHeight; at += 7) {
      list.scrollTop = at;
      const tops = [...grid.querySelectorAll("[role=rowgroup] > p")].map((title) => title.getBoundingClientRect().top);
      least = Math.min(least, ...tops.slice(1).map((top, each) => top - tops[each]!));
    }
    return least;
  });
  expect(closest).toBeGreaterThan(48);
  await page.keyboard.press("Escape");
  await expect(page.getByRole("dialog", { name: "Find a company" })).toHaveCount(0);
});
