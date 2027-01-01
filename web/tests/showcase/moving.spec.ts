import { expect, type Page, test } from "@playwright/test";

/** What moves, and that it ends in the right place. */

const metric = (page: Page, name: string) =>
  page.getByRole("navigation", { name: "Metric" }).getByRole("link", { name, exact: true });
const chart = (page: Page) => page.getByRole("group", { name: / as a chart, / }).first();

/** Nothing that a movement needs is left behind. What follows a scroll position (the edges of the sidebar) is no movement. */
async function atRest(page: Page) {
  await expect.poll(() => page.evaluate(() => document.getAnimations().filter(({ playState, timeline }) => playState === "running" && timeline === document.timeline).length)).toBe(0);
  expect(await page.locator("[data-picture], [style*=view-transition-name]").count()).toBe(0);
}

test("another metric is drawn in place, with its own address", async ({ page }) => {
  await page.goto("compare/");
  await metric(page, "Net income").hover();
  await page.evaluate(() => window.scrollBy(0, 40));
  const place = await page.evaluate(() => window.scrollY);
  expect(place).toBeGreaterThan(0);
  await metric(page, "Net income").focus();
  await page.keyboard.press("Enter");
  await expect(chart(page)).toHaveAccessibleName(/^Net income/);
  await expect(page).toHaveURL(/\/compare\/net_income\/$/);
  await expect(page).toHaveTitle("Compare companies: net income | MarketLens");
  await atRest(page);
  expect(await page.evaluate(() => window.scrollY)).toBe(place);
});

test("a metric and companies have an address that can be sent to somebody", async ({ page }) => {
  await page.goto("compare/cash/?tickers=KO,WMT");
  await expect(chart(page)).toHaveAccessibleName(/Coca-Cola, Walmart/);
  await expect(metric(page, "Cash")).toHaveAttribute("aria-current", "true");
  await expect(page.getByRole("list", { name: "Companies compared" }).getByRole("listitem")).toHaveCount(2);

  await page.goto("dashboard/?metric=total_assets&tickers=JPM,BAC,GS");
  await expect(chart(page)).toHaveAccessibleName(/^Total assets of JPMorgan Chase, Bank of America, Goldman Sachs/);
});

test("what an address asks for and the chart cannot show is said", async ({ page }) => {
  await page.goto("dashboard/?tickers=AAPL,UBER&metric=capex");
  await expect(page.getByRole("region", { name: "Comparison" })).toContainText("We don't have Uber. This chart does not have Capex.");
  await metric(page, "Cash").click();
  await expect(page.getByRole("region", { name: "Comparison" })).not.toContainText("We don't have Uber");
});

test("five companies at most, and the page says why", async ({ page }) => {
  await page.goto("dashboard/");
  await expect(page.getByText(/^Five at most/)).toBeVisible();
  await page.getByRole("button", { name: "Remove Apple" }).click();
  await page.getByRole("combobox", { name: "Company" }).fill("coke");
  await page.keyboard.press("Enter");
  await expect(chart(page)).toHaveAccessibleName(/Coca-Cola/);
  await expect(chart(page)).not.toHaveAccessibleName(/Apple/);
  await expect(page).toHaveURL(/tickers=AMZN,GOOGL,MSFT,NVDA,KO/);
});

test("back leads to the same place of the page", async ({ page }) => {
  await page.goto("companies/");
  const row = page.locator("#content th a", { hasText: "Verizon" }).or(page.locator("#content th a", { hasText: "Merck" }));
  await row.last().scrollIntoViewIfNeeded();
  await page.evaluate(() => window.scrollBy(0, 150));
  const place = await page.evaluate(() => window.scrollY);
  expect(place).toBeGreaterThan(100);
  await row.last().click();
  await expect(page).toHaveURL(/\/companies\/[A-Z]+\/$/);
  expect(await page.evaluate(() => window.scrollY)).toBe(0);

  await page.goBack();
  await expect(page).toHaveURL(/\/companies\/$/);
  await expect.poll(() => page.evaluate(() => window.scrollY)).toBe(place);
  await atRest(page);
});

test("ten quick clicks end where the last one leads", async ({ page }) => {
  const errors: string[] = [];
  page.on("pageerror", (error) => errors.push(error.message));
  await page.goto("companies/NVDA/");
  const tabs = page.getByRole("navigation", { name: "Company" });
  // At the places on the screen, as a hand does it: nothing waits until something can be clicked.
  const places = [];
  for (const name of ["Financials", "Overview"]) {
    const box = await tabs.getByRole("link", { name }).boundingBox();
    if (!box) throw new Error(`${name} cannot be seen`);
    places.push([box.x + box.width / 2, box.y + box.height / 2] as const);
  }
  for (let click = 0; click < 10; click++) {
    const [x, y] = places[click % 2] ?? [0, 0];
    await page.mouse.click(x, y);
    await page.waitForTimeout(40); // six times as quick as a person
  }
  await expect(page).toHaveURL(/\/companies\/NVDA\/$/);
  await expect(tabs.getByRole("link", { name: "Overview" })).toHaveAttribute("aria-current", "page");
  await expect(page.getByRole("heading", { level: 1 })).toHaveCount(1);
  await atRest(page);

  await page.goto("dashboard/");
  const names = ["Net income", "Cash", "Equity", "Revenue", "Total assets"];
  for (let click = 0; click < 10; click++) await metric(page, names[click % 5] ?? "").click({ noWaitAfter: true });
  await expect(chart(page)).toHaveAccessibleName(/^Total assets/);
  await atRest(page);
  expect(errors).toEqual([]);
});

test("a theme is kept at the click, and two quick clicks lead back", async ({ page }) => {
  await page.emulateMedia({ colorScheme: "light" });
  await page.goto("about/");
  const theme = page.getByRole("button", { name: /dark/i }).first();
  await expect(theme).toBeVisible();
  // In one go, so the fade of the first click has not begun when the second comes.
  const kept = await theme.evaluate((button: HTMLElement) => {
    const read = () => localStorage.getItem("marketlens-theme");
    button.click();
    const first = read();
    button.click();
    return [first, read()];
  });
  expect(kept).toEqual(["dark", null]);
  await expect(page.locator("html")).not.toHaveAttribute("data-theme", /./);
});

test("the film of the other theme is there before the theme changes, and only the one that fits the screen", async ({ page }) => {
  const films = () =>
    page.evaluate(() =>
      performance
        .getEntriesByType("resource")
        .flatMap(({ name }) => /(?:desktop|phone)-(?:light|dark)/.exec(name)?.[0] ?? [])
        .sort(),
    );
  for (const colorScheme of ["light", "dark"] as const) {
    await page.emulateMedia({ colorScheme });
    await page.setViewportSize({ width: 1280, height: 800 });
    await page.goto("");
    await expect.poll(films).toEqual(["desktop-dark", "desktop-light"]);
    await page.setViewportSize({ width: 390, height: 844 });
    await page.reload();
    await expect.poll(films).toEqual(["phone-dark", "phone-light"]);
  }
});

test("the theme changes at once, and the next page begins in it", async ({ page }) => {
  await page.emulateMedia({ colorScheme: "light" });
  await page.goto("companies/NVDA/");
  const ground = () => page.evaluate(() => getComputedStyle(document.body).backgroundColor);
  const light = await ground();
  await page.getByRole("button", { name: /dark/i }).first().click();
  await expect(page.locator("html")).toHaveAttribute("data-theme", "dark");
  const dark = await ground();
  expect(dark).not.toBe(light);
  await page.addInitScript(() => {
    document.addEventListener("DOMContentLoaded", () => {
      Object.assign(window, { themeAtStart: document.documentElement.dataset.theme });
    });
  });
  await page.goto("dashboard/");
  expect(await page.evaluate(() => Reflect.get(window, "themeAtStart"))).toBe("dark");
  expect(await ground()).toBe(dark);
});

test.describe("with less motion", () => {
  test.use({ reducedMotion: "reduce" });

  test("nothing moves, and everything is where it ends", async ({ page }) => {
    await page.goto("./");
    await expect(page.locator(".reader-body")).toBeVisible();
    expect(await page.locator(".hero").evaluate((hero) => hero.getAnimations({ subtree: true }).length)).toBe(0);
    // The reader stands there, and its eyes stay where they are.
    const look = () => page.locator(".reader").evaluate((reader) => getComputedStyle(reader).getPropertyValue("--look-x"));
    const before = await look();
    await page.mouse.move(1200, 20);
    await page.waitForTimeout(100);
    expect(await look()).toBe(before);

    await page.goto("companies/NVDA/");
    await page.evaluate(() => {
      const start = document.startViewTransition?.bind(document);
      Object.assign(window, { transitions: 0 });
      if (start)
        document.startViewTransition = (update) => {
          Object.assign(window, { transitions: Number(Reflect.get(window, "transitions")) + 1 });
          return start(update);
        };
    });
    await page.getByRole("navigation", { name: "Company" }).getByRole("link", { name: "Financials" }).click();
    await expect(page).toHaveURL(/\/financials\/$/);
    const longest = await page.evaluate(() =>
      Math.max(0, ...document.getAnimations().filter(({ timeline }) => timeline === document.timeline).map((each) => Number(each.effect?.getComputedTiming().activeDuration ?? 0))),
    );
    expect(longest).toBeLessThan(1);
  });
});

test("no page asks another site for anything, or writes an error", async ({ page }) => {
  const others: string[] = [];
  const errors: string[] = [];
  page.on("request", (request) => {
    if (new URL(request.url()).origin !== new URL(page.url() === "about:blank" ? request.url() : page.url()).origin)
      others.push(request.url());
  });
  page.on("console", (message) => {
    if (message.type() === "error") errors.push(message.text());
  });
  for (const path of ["./", "dashboard/", "companies/", "companies/BRK-B/", "companies/JPM/financials/quarterly/", "compare/", "metrics/", "about/", "install/", "how-it-is-built/"]) {
    await page.goto(path, { waitUntil: "networkidle" });
  }
  expect(others).toEqual([]);
  expect(errors).toEqual([]);
});

test("all companies can be removed at once, and the keyboard goes on at the metric", async ({ page }) => {
  await page.goto("dashboard/");
  await page.getByRole("button", { name: "Remove all" }).focus();
  await page.keyboard.press("Enter");
  await expect(page.getByRole("button", { name: /^Remove / })).toHaveCount(0);
  await expect(page.getByText("Add a company above, or begin with a sector:")).toBeVisible();
  await expect(page.getByRole("navigation", { name: "Metric" }).locator("[aria-current]")).toBeFocused();
});

/** The mark at the open entry: how long it takes to fill, and whether it stands still. */
const mark = (page: Page) =>
  page.evaluate(() => {
    const [found] = document.getAnimations().filter((each) => (each as CSSAnimation).animationName === "mark-fills");
    return found ? `${found.playState} ${Number(found.effect?.getTiming().duration) / 1000} s` : "none";
  });

test("the refused values go on by themselves, and wait for a reader", async ({ page }) => {
  await page.goto("./");
  const part = page.locator("#refused");
  const entries = part.getByRole("tab");
  await part.scrollIntoViewIfNeeded();
  await part.getByRole("heading", { level: 2 }).hover();
  await expect.poll(() => mark(page)).toBe("running 5 s");
  await expect(entries.nth(0)).toHaveAttribute("aria-selected", "true");

  // It grows from nothing to its full width, and its end opens the next entry.
  const widths = await page.evaluate(() => {
    const fills = document.getAnimations().find((each) => (each as CSSAnimation).animationName === "mark-fills")!;
    const fill = (fills.effect as KeyframeEffect).target!;
    fills.pause();
    const found = [0, 2500, 4999].map((time) => {
      fills.currentTime = time;
      return Math.round(fill.getBoundingClientRect().width);
    });
    fills.finish();
    return found;
  });
  expect(widths).toEqual([0, 13, 26]);
  await expect(entries.nth(1)).toHaveAttribute("aria-selected", "true");
  await expect(part.getByRole("tabpanel")).toHaveCount(1);
  await expect(part.getByRole("tabpanel")).toContainText("Visa");

  // The one under the pointer comes forward, the open one stays, the others step back.
  await entries.nth(2).hover();
  const words = () => part.locator(".refused-words").evaluateAll((all) => all.map((each) => getComputedStyle(each).opacity));
  await expect.poll(words).toEqual(["0.35", "1", "1", "0.35"]);

  await part.getByRole("tabpanel").hover();
  await expect.poll(() => mark(page)).toBe("paused 5 s");
  await entries.nth(3).click();
  await expect(part.getByRole("tabpanel")).toContainText("TJX");
  await expect.poll(() => mark(page)).toBe("running 10 s");
  await part.getByRole("button", { name: "Pause the list" }).click();
  await expect.poll(() => mark(page)).toBe("none");
});

test("the search on the film is glass in the colour of each theme, and the sidebar has a name only while a page changes", async ({
  page,
}) => {
  const looks = [];
  for (const colorScheme of ["light", "dark"] as const) {
    await page.emulateMedia({ colorScheme });
    await page.goto("./");
    looks.push(
      await page.getByRole("banner").getByRole("button", { name: "Find a company" }).evaluate((field) => {
        const glass = getComputedStyle(field);
        // A named element around it would leave the blur without effect.
        const names = [];
        for (let at = field.parentElement; at && at !== document.documentElement; at = at.parentElement)
          names.push(getComputedStyle(at).viewTransitionName);
        const clear = Number(/([\d.]+)\)$/.exec(glass.backgroundColor)?.[1]);
        return { blur: glass.backdropFilter, paint: glass.backgroundImage, clear, names: [...new Set(names)] };
      }),
    );
  }
  // It blurs the film and hardly paints over it, so its colour is the one of the film.
  for (const { blur, paint, clear, names } of looks) {
    expect(blur).toMatch(/^blur\(18px\)/);
    expect(paint).toBe("none");
    expect(clear).toBeLessThan(0.15);
    expect(names).toEqual(["none"]);
  }

  // From the first page the sidebar comes as a part of its page. Between two pages that have it, it stays.
  await page.getByRole("navigation", { name: "Pages" }).getByRole("link", { name: "Dashboard" }).click();
  await expect(page.getByRole("heading", { level: 1 })).toHaveText("Dashboard");
  await atRest(page);
  await page.evaluate(() => {
    const start = document.startViewTransition.bind(document);
    document.startViewTransition = ((change: ViewTransitionUpdateCallback) => {
      const transition = start(change);
      void transition.ready.then(() => {
        const parts = document.getAnimations().map((each) => (each.effect as KeyframeEffect).pseudoElement ?? "");
        sessionStorage.setItem("bar", String(parts.some((part) => part.includes("(site-side)"))));
      });
      return transition;
    }) as typeof document.startViewTransition;
  });
  await page.getByRole("navigation", { name: "Main" }).getByRole("link", { name: "Metrics" }).click();
  await expect(page).toHaveURL(/\/metrics\/$/);
  await expect.poll(() => page.evaluate(() => sessionStorage.getItem("bar"))).toBe("true");
});

test("a drawing is built when its card is seen", async ({ page }) => {
  await page.goto("./");
  const card = page.locator("#proof .result").first();
  const shown = () =>
    card.locator(".placed").evaluateAll((all) => all.map((piece) => Number(getComputedStyle(piece).opacity)));
  // Nothing of it is there before, but its number is.
  expect(new Set(await shown())).toEqual(new Set([0]));
  await expect(card.getByRole("heading")).toContainText("figures");

  await card.scrollIntoViewIfNeeded();
  await expect.poll(async () => new Set(await shown())).toEqual(new Set([1]));
});

test("every drawing of both pages is finished once it was seen, and only its callouts go on", async ({ page }) => {
  for (const [path, count] of [["./", 9], ["how-it-is-built/", 7]] as const) {
    await page.goto(path);
    const cards = page.locator(".result");
    await expect(cards).toHaveCount(count);
    for (const card of await cards.all()) {
      await card.scrollIntoViewIfNeeded();
      await expect(card).toHaveAttribute("data-seen", "");
    }
    const left = () =>
      cards.evaluateAll((all) => {
        const open = all
          .flatMap((card) => card.getAnimations({ subtree: true }))
          .filter(({ playState }) => playState !== "finished");
        return [...new Set(open.map((each) => (each as CSSAnimation).animationName))].sort();
      });
    // Also those that are out of view again.
    await expect.poll(left).toEqual(["dashes-run", "ring-goes-out"]);
  }
});

test("a piece comes out of its place while it is pointed at, says what it is, and goes back", async ({ page }) => {
  await page.goto("./");
  const drawing = page.locator("#proof .drawing").first();
  await drawing.scrollIntoViewIfNeeded();
  await expect(drawing.locator(".placed").last()).toHaveCSS("opacity", "1");
  const piece = drawing.locator("[data-name]").nth(1);
  const name = drawing.locator(".drawing-name");
  const box = (await piece.locator(".hit").boundingBox())!;
  await expect(name).toHaveCSS("opacity", "0");

  await page.mouse.move(box.x + box.width * 0.3, box.y + box.height * 0.75);
  await expect(name).toHaveText("Figures 60,001 to 120,000");
  await expect(name).toHaveCSS("opacity", "1");
  // Along the edge of the tower: to the right and half as far down.
  await expect(piece.locator(".moves")).toHaveCSS("translate", "13.9px 8px");
  await expect(drawing.locator("[data-on]")).toHaveCount(1);

  await page.mouse.move(2, 2);
  await expect(name).toHaveCSS("opacity", "0");
  await expect(piece.locator(".moves")).toHaveCSS("translate", "none");
});

test("a touched piece stays out until something else is touched, together with what belongs to it", async ({ browser }) => {
  const context = await browser.newContext({ hasTouch: true, viewport: { width: 375, height: 812 } });
  const page = await context.newPage();
  await page.goto("./");
  const drawing = page.locator("#proof .drawing").first();
  await drawing.scrollIntoViewIfNeeded();
  await expect(drawing.locator(".placed").last()).toHaveCSS("opacity", "1");
  // The blue sheet, the bundle that it lies in, and its callout.
  const sheet = (await drawing.locator("[data-with] > .hit").nth(1).boundingBox())!;
  await page.touchscreen.tap(sheet.x + sheet.width / 2, sheet.y + sheet.height / 2);
  await expect(drawing.locator("[data-on]")).toHaveCount(3);
  await expect(drawing.locator(".drawing-name")).toHaveText("One of 721,276 figures");
  await page.locator("#proof-title").tap();
  await expect(drawing.locator("[data-on]")).toHaveCount(0);
  await context.close();
});

test("each drawer runs out under the pointer", async ({ page }) => {
  await page.goto("./");
  const cards = page.locator("#proof .result");
  await cards.nth(2).scrollIntoViewIfNeeded();
  const drawer = cards.nth(2).locator("[data-name]").filter({ has: page.locator(".drawer") }).first();
  await expect(drawer.locator(".drawer")).toHaveCSS("opacity", "0");
  await drawer.locator(".hit").hover();
  await expect(drawer.locator(".drawer")).toHaveCSS("opacity", "1");
  await expect(drawer.locator(".drawer")).toHaveCSS("translate", "none");
});

test("the mark of the track follows the pointer and the arrow keys, says what was there by then, and returns", async ({ page }) => {
  await page.goto("./");
  const card = page.locator("#proof .result").nth(1);
  const label = card.locator("text.strong");
  const pages = card.locator("text.strong + text");
  await card.scrollIntoViewIfNeeded();
  await expect(card.locator(".placed").last()).toHaveCSS("opacity", "1");
  await expect(label).toHaveText("22 ms");
  /** The middle of the track after so many milliseconds, on the screen. */
  const placeOf = (time: number) =>
    card.locator(".runway").evaluate((track, time) => {
      const y = 280 - (time / 200) * 280;
      const { x, y: down } = new DOMPoint(((23 - y) * Math.sqrt(3)) / 2, (23 + y) / 2).matrixTransform((track as SVGGElement).getScreenCTM()!);
      return [x, down] as const;
    }, time);
  const inside = async () => {
    const callout = (await card.locator(".runway rect").last().boundingBox())!;
    const around = (await card.boundingBox())!;
    return callout.y > around.y && callout.x > around.x && callout.x + callout.width < around.x + around.width;
  };
  for (const [time, says] of [[0, "under 50 of 100"], [8, "50 of 100 pages"], [41, "99 of 100 pages"], [120, "at least 99 of 100"], [200, "the target"]] as const) {
    await page.mouse.move(...(await placeOf(time)));
    await expect(label).toHaveText(`${time} ms`);
    await expect(pages).toHaveText(says);
    expect(await inside(), `the callout at ${time} ms`).toBe(true);
  }
  await page.mouse.move(2, 2);
  await expect(label).toHaveText("22 ms");

  const slider = card.getByRole("slider");
  await slider.focus();
  await page.keyboard.press("ArrowRight");
  await expect(label).toHaveText("23 ms");
  await expect(slider).toHaveAttribute("aria-valuetext", "23 ms: at least 95 of 100");
  await slider.blur();
  await expect(label).toHaveText("22 ms");
});

test("nothing lies over the window of the first screen, down to its end", async ({ page }) => {
  await page.goto("./");
  await expect(page.locator(".hero-fade")).toHaveCount(1);
  const over = await page.evaluate(() => {
    // Also what lets the pointer through is asked for.
    document.querySelector<HTMLElement>(".hero-fade")!.style.pointerEvents = "auto";
    const box = document.querySelector(".explorer")!.getBoundingClientRect();
    window.scrollTo({ top: box.bottom + window.scrollY - innerHeight, behavior: "instant" });
    const { left, width, bottom } = document.querySelector(".explorer")!.getBoundingClientRect();
    return [0.1, 0.5, 0.9].map((part) => document.elementFromPoint(left + width * part, bottom - 8)?.closest(".explorer, .hero-fade")?.className);
  });
  expect(over.every((name) => name?.includes("explorer"))).toBe(true);
});

for (const colorScheme of ["light", "dark"] as const) {
  test(`the film and the window are gone where the first screen ends, without a line: ${colorScheme}`, async ({ page }) => {
    await page.emulateMedia({ colorScheme });
    await page.goto("./");
    await expect(page.locator(".hero-film[data-both]")).toHaveCount(1);
    const end = await page.evaluate(() => {
      const top = document.querySelector(".hero")!.getBoundingClientRect().bottom + window.scrollY - innerHeight / 2;
      window.scrollTo({ top: Math.round(top), behavior: "instant" });
      return Math.round(document.querySelector(".hero")!.getBoundingClientRect().bottom);
    });
    // The last rows of the first screen and the first ones after it, over the whole width.
    const clip = { x: 0, y: end - 6, width: page.viewportSize()!.width, height: 12 };
    const picture = (await page.screenshot({ clip })).toString("base64");
    const colours = await page.evaluate(async (data) => {
      const bytes = Uint8Array.from(atob(data), (sign) => sign.charCodeAt(0));
      const image = await createImageBitmap(new Blob([bytes], { type: "image/png" }));
      const canvas = new OffscreenCanvas(image.width, image.height).getContext("2d")!;
      canvas.drawImage(image, 0, 0);
      const seen = canvas.getImageData(0, 0, image.width, image.height).data;
      const all = new Set<string>();
      for (let at = 0; at < seen.length; at += 4) all.add(`rgb(${seen[at]}, ${seen[at + 1]}, ${seen[at + 2]})`);
      return { all: [...all], page: getComputedStyle(document.body).backgroundColor };
    }, picture);
    expect(colours.all).toEqual([colours.page]);
  });
}

/** Writes down for each change of a page what goes, what comes, and when. */
const watchChanges = (page: Page) =>
  page.addInitScript(() => {
    const start = document.startViewTransition.bind(document);
    const changes: unknown[] = [];
    Object.assign(window, { changes });
    document.startViewTransition = ((change: ViewTransitionUpdateCallback) => {
      const transition = start(change);
      void transition.ready.then(() =>
        changes.push(
          document.getAnimations().flatMap((each) => {
            const { pseudoElement } = each.effect as KeyframeEffect;
            const { delay, duration } = each.effect!.getTiming();
            const name = (each as CSSAnimation).animationName;
            return pseudoElement ? [{ part: pseudoElement, name, delay, duration: Number(duration) }] : [];
          }),
        ),
      );
      return transition;
    }) as typeof document.startViewTransition;
  });
type Part = { part: string; name: string; delay: number; duration: number };
const changesOf = (page: Page) => page.evaluate(() => Reflect.get(window, "changes") as Part[][]);

test("each page goes before the next one comes, also between two frames", async ({ page }) => {
  await watchChanges(page);
  await page.goto("./");
  const places = page.getByRole("navigation", { name: "Main" });
  const footer = page.getByRole("contentinfo");
  // From far below the window of the first page, which is then no part of the change.
  await footer.scrollIntoViewIfNeeded();
  const ways = [
    ["Dashboard", () => footer.getByRole("link", { name: "Dashboard" }).first().click()],
    ["Companies", () => places.getByRole("list", { name: "Start here" }).getByRole("link", { name: "Companies" }).click()],
    ["MarketLens shows", () => places.getByRole("link", { name: "About" }).click()],
  ] as const;
  for (const [at, [title, go]] of ways.entries()) {
    await go();
    await expect(page.getByRole("heading", { level: 1 })).toContainText(title);
    await expect.poll(async () => (await changesOf(page)).length, title).toBe(at + 1);
    const content = (await changesOf(page))[at]!.filter(({ part }) => !/\((root|site-|bar-|foot-|page-)/.test(part));
    const goes = content.find(({ name }) => name === "leave");
    const comes = content.find(({ name }) => name === "arrive");
    expect(goes, `${title}: the old page`).toBeDefined();
    expect(comes?.delay, `${title}: the new page`).toBeGreaterThanOrEqual(goes!.duration);
    await atRest(page);
  }
});

/** The visible part of the page that grows or shrinks, on the screen, at the start (0) or the end (1) of the way. */
const sheetAt = (page: Page, part: 0 | 1) =>
  page.evaluate((part) => {
    const grows = document.getAnimations().find((each) => /^(grow|shrink)$/.test((each as CSSAnimation).animationName));
    if (!grows) return null;
    for (const each of document.getAnimations()) each.pause();
    grows.currentTime = part * Number(grows.effect!.getTiming().duration);
    const { pseudoElement } = grows.effect as KeyframeEffect;
    const { clipPath, width, height } = getComputedStyle(document.documentElement, pseudoElement);
    // inset(top right bottom left …), with percentages of the page in some of them
    const [top = 0, right = 0, bottom = 0, left = 0] = clipPath
      .slice(6).split(" round")[0]!.match(/calc\([^)]*\)|\S+/g)!
      .map((side, at) => [...side.matchAll(/(-?) ?([\d.]+)(px|%)/g)].reduce((sum, [, minus, size, unit]) =>
        sum + (minus ? -1 : 1) * Number(size) * (unit === "%" ? parseFloat(at % 2 ? width : height) / 100 : 1), 0));
    const scrolled = parseFloat(getComputedStyle(document.documentElement, "::view-transition").getPropertyValue("--page-top"));
    return { top: top - scrolled, left, right: parseFloat(width) - right, bottom: parseFloat(height) - bottom - scrolled };
  }, part);

test("the window of the first page grows until it is the next page, and becomes the window again", async ({ page }) => {
  await page.addInitScript(() => {
    // Each change stops at its first moment, so that it can be measured.
    const start = document.startViewTransition.bind(document);
    document.startViewTransition = ((change: ViewTransitionUpdateCallback) => {
      const transition = start(change);
      void transition.ready.then(() => document.getAnimations().forEach((each) => each.pause()));
      return transition;
    }) as typeof document.startViewTransition;
  });
  const goOn = () => page.evaluate(() => {
      // What is endless on a page cannot be finished: it only goes on.
      for (const each of document.getAnimations()) {
        if (each.effect!.getComputedTiming().endTime === Infinity) each.play();
        else each.finish();
      }
    });
  await page.goto("./");
  const box = (await page.locator("[data-window]").boundingBox())!;
  const { width, height } = page.viewportSize()!;
  const isWindow = (sheet: Awaited<ReturnType<typeof sheetAt>>) => {
    expect(sheet!.top).toBeCloseTo(box.y, 0);
    expect(sheet!.left).toBeCloseTo(box.x, 0);
    expect(sheet!.right).toBeCloseTo(box.x + box.width, 0);
    expect(sheet!.bottom).toBeCloseTo(Math.min(box.y + box.height, height), 0);
  };
  const isScreen = (sheet: Awaited<ReturnType<typeof sheetAt>>) =>
    expect(Object.values(sheet!).map(Math.round)).toEqual([0, 0, width, height]);

  await page.getByRole("navigation", { name: "Pages" }).getByRole("link", { name: "Dashboard" }).click({ noWaitAfter: true });
  await expect.poll(() => sheetAt(page, 0)).not.toBeNull();
  isWindow(await sheetAt(page, 0));
  isScreen(await sheetAt(page, 1));
  // Nothing flies over it: no second mark and no button.
  const parts = await page.evaluate(() => document.getAnimations().map(({ effect }) => (effect as KeyframeEffect).pseudoElement ?? ""));
  expect(parts.filter((part) => /\((site-|bar-|foot-|page-)/.test(part))).toEqual([]);
  // The graphs wait until their page is there.
  const painted = () =>
    page.locator("canvas").first().evaluate((canvas: HTMLCanvasElement) => {
      const { data } = canvas.getContext("2d")!.getImageData(0, 0, canvas.width, canvas.height);
      return data.filter((value, at) => at % 4 === 3 && value > 0).length;
    });
  const early = await painted();
  await page.waitForTimeout(300);
  expect(await painted()).toBe(early);
  await goOn();
  await expect.poll(painted).toBeGreaterThan(early + 100);
  await expect(page.locator("html")).not.toHaveAttribute("data-grows");

  await page.evaluate(() => window.scrollTo(0, 600));
  await page.goBack({ waitUntil: "commit" });
  await expect.poll(() => sheetAt(page, 0)).not.toBeNull();
  isScreen(await sheetAt(page, 0));
  isWindow(await sheetAt(page, 1));
  await goOn();
  await expect(page.getByRole("heading", { level: 1 })).toContainText("See the filing");
  await expect(page.locator("html")).not.toHaveAttribute("data-grows");
});

test("a far place on the page comes like another page, and Back leads up again", async ({ page }) => {
  await watchChanges(page);
  await page.goto("./");
  await page.locator(".hero-words").getByRole("link", { name: "What it installs" }).click();
  await expect(page).toHaveURL(/\/#install$/);
  await expect(page.locator("#install")).toBeInViewport();
  await expect.poll(async () => (await changesOf(page)).length).toBe(1);
  await atRest(page);
  expect(Math.abs(await page.locator("#install").evaluate((part) => part.getBoundingClientRect().top))).toBeLessThan(40);

  await page.goBack();
  await expect.poll(() => page.evaluate(() => window.scrollY)).toBe(0);
  await expect.poll(async () => (await changesOf(page)).length).toBe(2);
  await atRest(page);
});

test("in a report only the text changes from section to section", async ({ page }) => {
  await watchChanges(page);
  await page.goto("companies/NVDA/");
  await page.locator("#content a[href*='/filings/']").first().click();
  const sections = page.getByRole("navigation", { name: "Sections" });
  await expect(sections).toBeVisible();
  await atRest(page);
  const before = (await changesOf(page)).length;
  await sections.getByRole("link").first().click();
  await expect.poll(async () => (await changesOf(page)).length).toBe(before + 1);
  const parts = (await changesOf(page))[before]!;
  for (const part of ["title", "sections", "details"]) {
    const names = parts.filter((each) => each.part.includes(`(${part}-`)).map(({ name }) => name);
    expect(names.length, part).toBeGreaterThan(0);
    expect(names, part).not.toContain("leave");
    expect(names, part).not.toContain("arrive");
  }
  await atRest(page);
});
