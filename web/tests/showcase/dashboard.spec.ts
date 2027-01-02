import { readFileSync } from "node:fs";

import { expect, type Page, test } from "@playwright/test";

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

test("no figure of the strip is cut off, however wide the page is", async ({ page }) => {
  await page.goto("dashboard/");
  const values = page.locator("dl.panel dd:first-of-type");
  await expect(values).toHaveCount(5);
  for (const width of [320, 390, 600, 768, 1024, 1100, 1200, 1280, 1330, 1440, 1920]) {
    await page.setViewportSize({ width, height: 800 });
    const room = await values.evaluateAll((all) => all.map((value) => value.clientWidth - value.scrollWidth));
    expect(Math.min(...room), `${width} px`).toBeGreaterThanOrEqual(0);
  }
});

test("the ring says in numbers what it shows, and the parts are the whole", async ({ page }) => {
  await page.goto("dashboard/");
  const part = page.getByRole("region", { name: "Where the figures come from" });
  const number = (text: string) => Number(text.replace(/[^\d]/g, ""));
  const total = number(await part.locator("p").innerText());
  const counts = await part.getByRole("listitem").evaluateAll((all) => all.map((each) => each.textContent!));
  expect(counts.map((text) => number(text.split("·")[0]!)).reduce((sum, count) => sum + count, 0)).toBe(total);
});

test("the newest figures of all companies are saved as a report and as a file for programs", async ({ page }) => {
  await page.goto("dashboard/");
  const save = async (role: "link" | "button", name: string) => {
    const [file] = await Promise.all([page.waitForEvent("download"), page.getByRole(role, { name }).click()]);
    return { name: file.suggestedFilename(), text: readFileSync(await file.path(), "latin1") };
  };
  const json = await save("button", "Download JSON");
  expect(json.name).toBe("marketlens-companies.json");
  const { companies } = JSON.parse(json.text) as { companies: { ticker: string; figures: Record<string, { source_url: string }> }[] };
  const listed = await page.getByRole("region", { name: "Companies" }).locator("tbody [data-name]").count();
  expect(companies).toHaveLength(listed);

  const report = await save("link", "Download report");
  expect(report.name).toBe("marketlens-report.pdf");
  expect(report.text).toMatch(/^%PDF-1\.7/);
  // Every value of the one file is linked to its filing in the other one.
  const linked = new Set([...report.text.matchAll(/\/URI\/URI\((.*?)\)>>/g)].map(([, url]) => url));
  for (const { ticker, figures } of companies) {
    expect([...linked].some((url) => url!.endsWith(`/companies/${ticker}/`)), ticker).toBe(true);
    for (const { source_url } of Object.values(figures)) expect(linked.has(source_url), source_url).toBe(true);
  }
  expect(page.url()).toMatch(/\/dashboard\/$/);
});

test("a sector has a report of its own", async ({ page }) => {
  await page.goto("dashboard/");
  await page.getByRole("navigation", { name: "Main" }).getByRole("link", { name: /^Communication Services/ }).click();
  await expect(page).toHaveURL(/\/sectors\//);
  const slug = /sectors\/([^/]+)/.exec(page.url())![1];
  const [file] = await Promise.all([page.waitForEvent("download"), page.getByRole("link", { name: "Download report" }).click()]);
  expect(file.suggestedFilename()).toBe(`marketlens-report-${slug}.pdf`);
});

const drawn = (page: import("@playwright/test").Page, at: number) =>
  page.locator("canvas").nth(at).evaluate((canvas: HTMLCanvasElement) => {
    const { data } = canvas.getContext("2d")!.getImageData(0, 0, canvas.width, canvas.height);
    let sum = 0;
    for (let each = 3; each < data.length; each += 4) sum += data[each]!;
    return sum;
  });

test("the bars rise and the ring fills once, and then they answer the pointer", async ({ page }) => {
  await page.addInitScript(() => {
    const seen: number[] = [];
    Object.assign(window, { seen });
    const look = () => {
      const canvas = document.querySelector("canvas");
      if (canvas?.width) {
        const { data } = canvas.getContext("2d")!.getImageData(0, 0, canvas.width, canvas.height);
        seen.push(data.reduce((sum, value, at) => (at % 4 === 3 && value > 0 ? sum + 1 : sum), 0));
      }
      if (seen.length < 80) requestAnimationFrame(look);
    };
    requestAnimationFrame(look);
  });
  await page.goto("dashboard/");
  await page.waitForFunction(() => (window as unknown as { seen: number[] }).seen.length === 80);
  const seen = await page.evaluate(() => (window as unknown as { seen: number[] }).seen);
  expect(seen).toEqual([...seen].sort((a, b) => a - b));
  expect(new Set(seen).size).toBeGreaterThan(10);
  expect(seen.at(-1)).toBe(seen.at(-2));

  const chart = page.getByRole("region", { name: "Largest by revenue" });
  const still = await drawn(page, 0);
  await chart.locator("[data-mark]").nth(1).hover();
  await expect.poll(() => drawn(page, 0)).toBeLessThan(still * 0.9);
  const label = page.locator("[data-mark-label]");
  await expect(label).toContainText(/FY\d{4}.*Revenue.*billion/);
  const [bar, tip] = [await chart.locator("[data-spot]").nth(1).boundingBox(), await label.boundingBox()];
  expect(tip!.y + tip!.height).toBeLessThanOrEqual(bar!.y);

  const ring = page.getByRole("region", { name: "Where the figures come from" });
  const whole = await drawn(page, 1);
  const box = (await ring.locator("canvas").boundingBox())!;
  await page.mouse.move(box.x + box.width * 0.9, box.y + box.height / 2);
  await expect(ring.locator("[data-ring-label]")).toHaveText(/^Figures\s*Reported\s*[\d,]+$/);
  const [note, number] = [(await ring.locator("[data-ring-label]").boundingBox())!, (await ring.locator("p").boundingBox())!];
  expect(note.x).toBeGreaterThan(number.x + number.width);
  await expect.poll(() => drawn(page, 1)).toBeGreaterThan(whole * 1.1);
  await page.mouse.move(box.x + box.width / 2, box.y + box.height / 2);
  await expect(ring.locator("[data-ring-label]")).toHaveCount(0);
  await expect.poll(() => drawn(page, 1)).toBe(whole);
  await expect.poll(() => drawn(page, 0)).toBe(still);
});

test("the charts take the colours of another theme at once", async ({ page }) => {
  await page.goto("dashboard/");
  const colour = () =>
    page.locator("canvas").first().evaluate((canvas: HTMLCanvasElement) => {
      const { data } = canvas.getContext("2d")!.getImageData(0, canvas.height - 1, canvas.width, 1);
      const at = data.findIndex((value, each) => each % 4 === 3 && value > 250);
      return at < 0 ? "" : [...data.slice(at - 3, at)].join();
    });
  await expect.poll(colour).not.toBe("");
  const before = await colour();
  await page.getByRole("banner").getByRole("button", { name: /theme/ }).click();
  await expect.poll(colour).not.toBe(before);
});

test.describe("without JavaScript", () => {
  test.use({ javaScriptEnabled: false });
  test("the bars and the ring are in the page", async ({ page }) => {
    await page.goto("dashboard/");
    for (const name of ["Largest by revenue", "Where the figures come from"])
      await expect(page.getByRole("region", { name }).locator("svg.dotted-still").first()).toBeVisible();
  });
});

test("the narrow sidebar shows every icon whole, and gets there without a jump", async ({ page }) => {
  await page.setViewportSize({ width: 1440, height: 781 });
  await page.goto("dashboard/");
  const side = page.getByRole("banner");
  const film = (name: string) => {
    const button = side.getByRole("button", { name });
    return button.evaluate(async (element) => {
      const header = element.closest("header")!;
      const icons = [...header.querySelectorAll("nav a svg")];
      const frames: { width: number; lefts: number[] }[] = [];
      const start = performance.now();
      (element as HTMLElement).click();
      while (performance.now() - start < 450) {
        await new Promise(requestAnimationFrame);
        frames.push({
          width: header.getBoundingClientRect().right, // it is pushed out of the window, and keeps its width on the way
          lefts: icons.map((icon) => Math.round(icon.getBoundingClientRect().left)),
        });
      }
      return frames;
    });
  };
  for (const [name, end] of [["Make the sidebar narrow", 49], ["Show the whole sidebar", 256]] as const) {
    const frames = await film(name);
    const widths = frames.map(({ width }) => width);
    const steps = widths.slice(1).map((width, at) => Math.abs(width - widths[at]!));
    expect(widths.at(-1)).toBe(end);
    expect(widths.filter((width) => width > 60 && width < 245).length).toBeGreaterThanOrEqual(3);
    expect(Math.max(...steps)).toBeLessThan(120);
    // The arrow in the icon of the switch points to where the next click moves the edge.
    await expect(side.locator(".side-switch .icon-way")).toHaveCSS("scale", end === 49 ? "-1 1" : "none");
    // No icon leaves its column on the way.
    expect(new Set(frames.flatMap(({ lefts }) => lefts)).size).toBe(1);
  }

  await film("Make the sidebar narrow");
  const cut = await side.getByRole("navigation").evaluate((list) => {
    const { top, bottom } = list.getBoundingClientRect();
    return [...list.querySelectorAll("a")].filter((link) => {
      const box = link.getBoundingClientRect();
      return box.top < top || box.bottom > bottom;
    }).length;
  });
  expect(cut).toBe(0);
  await side.getByRole("link", { name: "Metrics" }).hover();
  await expect(page.locator("[data-side-name]")).toHaveText("Metrics");
  await page.mouse.move(700, 400);
  await expect(page.locator("[data-side-name]")).toHaveCount(0);
});

test("the edge of the sidebar wipes over its words, which do not go before it", async ({ page }) => {
  await page.setViewportSize({ width: 1440, height: 900 });
  await page.goto("dashboard/");
  const side = page.getByRole("banner");
  const seen = await side.getByRole("button", { name: "Make the sidebar narrow" }).evaluate((button) => {
    const header = button.closest("header")!;
    (button as HTMLElement).click();
    const moves = header.getAnimations({ subtree: true }).filter(({ timeline }) => timeline === document.timeline);
    for (const move of moves) move.pause();
    return [0, 80, 320].map((time) => {
      for (const move of moves) move.currentTime = time;
      return { width: header.getBoundingClientRect().right, word: Number(getComputedStyle(header.querySelector(".side-row .side-word")!).opacity) };
    });
  });
  expect(seen[0]).toEqual({ width: 256, word: 1 });
  expect(seen[1]!.width).toBeLessThan(230);
  expect(seen[1]!.word).toBeGreaterThan(0.5);
  expect(seen[2]).toEqual({ width: 49, word: 0 });
});

/** Moves the edge of the sidebar by hand, so that a slow computer finds the same, and looks at the page each time. */
const besideTheEdge = (page: Page, name: string) =>
  page.getByRole("button", { name }).evaluate(async (button) => {
    const header = button.closest("header")!;
    const content = document.getElementById("content")!;
    // What can be seen: the panels, and all words. The boxes around them have their new size at once.
    const own = (part: Element) => [...part.childNodes].find((each) => each instanceof Text && each.data.trim() !== "");
    const parts = [...content.querySelectorAll("*")].filter((part) => part.matches(".panel") || own(part));
    const boxOf = (part: Element) => {
      const text = own(part);
      if (!text) return part.getBoundingClientRect();
      const range = document.createRange();
      range.selectNode(text);
      return range.getBoundingClientRect();
    };
    const numbers = content.querySelector("dl") ?? content; // the first numbers of the dashboard, and what is below them
    const next = numbers.nextElementSibling?.querySelector(".panel");
    const boxes = (all: Element[]) => all.map(boxOf);
    const look = () => {
      const { bottom, height } = numbers.getBoundingClientRect();
      return { bottom, height, gap: (next?.getBoundingClientRect().top ?? bottom) - bottom };
    };
    let before = boxes(parts);
    let start = 0;
    let jump = 0;
    const seen = [look()];
    (button as HTMLElement).click();
    const moves = [...header.getAnimations(), ...content.getAnimations({ subtree: true })];
    for (const move of moves) move.pause();
    for (let time = 0; time < 320; time += 20) {
      for (const move of moves) move.currentTime = time;
      await new Promise(requestAnimationFrame);
      const now = boxes(parts);
      now.forEach(({ top }, at) => {
        if (Math.min(top, before[at]!.top) < window.innerHeight) jump = Math.max(jump, Math.abs(top - before[at]!.top));
      });
      if (time === 0) start = jump;
      before = now;
      seen.push(look());
    }
    for (const move of moves) move.finish();
    seen.push(look());
    const steps = seen.slice(1).map(({ bottom }, at) => Math.abs(bottom - seen[at]!.bottom));
    const gaps = seen.map(({ gap }) => gap);
    return {
      start,
      jump,
      line: Math.abs(seen.at(-1)!.height - seen[0]!.height),
      step: Math.max(...steps),
      gap: [Math.min(...gaps), Math.max(...gaps)],
    };
  });

test("the page beside the sidebar moves as one piece: no gap in it opens or closes", async ({ page }) => {
  await page.setViewportSize({ width: 1440, height: 900 });
  await page.goto("dashboard/"); // the words below its first numbers take one line or two
  for (const name of ["Make the sidebar narrow", "Show the whole sidebar"]) {
    const { start, jump, line, step, gap } = await besideTheEdge(page, name);
    expect(line).toBeGreaterThan(15); // or this page does not show what is tested
    expect(start).toBeLessThan(1.5); // it starts where it was seen
    expect(step).toBeLessThan(5);
    expect(jump).toBeLessThan(5);
    expect(gap[0]).toBeCloseTo(24, 0);
    expect(gap[1]).toBeCloseTo(24, 0);
  }
});

test("cards that get another number of columns glide to their places", async ({ page }) => {
  await page.setViewportSize({ width: 1280, height: 1500 });
  await page.goto("sectors/health-care/");
  const { start, jump } = await besideTheEdge(page, "Make the sidebar narrow");
  expect(start).toBeLessThan(1.5);
  expect(jump).toBeLessThan(40); // and not the height of a card
  await expect(page.getByRole("banner")).toHaveCSS("width", "49px");
});

test("the sidebar and the page move on the graphics chip alone, and everything ends together", async ({ page }) => {
  await page.setViewportSize({ width: 1440, height: 900 });
  for (const path of ["dashboard/", "companies/", "companies/NVDA/financials/"]) {
    await page.goto(path);
    for (const name of ["Make the sidebar narrow", "Show the whole sidebar"]) {
      const { count, properties, ends } = await page.getByRole("button", { name }).evaluate(async (button) => {
        (button as HTMLElement).click();
        const moves = document.getAnimations().filter((each) => each.timeline === document.timeline && !(each instanceof CSSTransition));
        const effects = moves.map(({ effect }) => effect as KeyframeEffect);
        const told = ["offset", "computedOffset", "easing", "composite"];
        const found = {
          count: moves.length,
          properties: [...new Set(effects.flatMap((each) => each.getKeyframes().flatMap(Object.keys)))].filter((each) => !told.includes(each)).sort(),
          ends: [...new Set(effects.map((each) => each.getComputedTiming().endTime))],
        };
        await Promise.all(moves.map(({ finished }) => finished));
        return found;
      });
      expect(count).toBeGreaterThan(20);
      // Anything else would lay out or paint the page again in every frame.
      expect(properties).toEqual(["opacity", "transform"]);
      expect(ends).toEqual([320]);
    }
  }
});

test("a second click on the way turns the sidebar back from where it is seen", async ({ page }) => {
  await page.setViewportSize({ width: 1440, height: 900 });
  await page.goto("dashboard/");
  const { before, after } = await page.getByRole("button", { name: "Make the sidebar narrow" }).evaluate((button) => {
    const look = () =>
      [document.querySelector("header")!, ...document.querySelectorAll("#content section, #content h2")]
        .map((each) => each.getBoundingClientRect())
        .filter(({ top }) => top < window.innerHeight)
        .flatMap(({ left, top }) => [left, top]);
    const hold = (time: number) => {
      for (const move of document.getAnimations().filter(({ timeline }) => timeline === document.timeline)) {
        move.pause();
        move.currentTime = time;
      }
    };
    const edge = () => document.querySelector("header")!.getBoundingClientRect().right;
    (button as HTMLElement).click();
    hold(70);
    const before = [edge(), ...look()];
    (button as HTMLElement).click();
    hold(0);
    return { before, after: [edge(), ...look()] };
  });
  expect(before[0]).toBeGreaterThan(60);
  expect(before[0]).toBeLessThan(245);
  expect(after.length).toBe(before.length);
  expect(Math.max(...after.map((each, at) => Math.abs(each - before[at]!)))).toBeLessThan(2);
});

test("with reduced motion nothing moves beside the sidebar", async ({ page }) => {
  await page.emulateMedia({ reducedMotion: "reduce" });
  await page.setViewportSize({ width: 1440, height: 900 });
  await page.goto("dashboard/");
  const moving = await page.getByRole("button", { name: "Make the sidebar narrow" }).evaluate((button) => {
    (button as HTMLElement).click();
    return document.getElementById("content")!.getAnimations({ subtree: true }).length;
  });
  expect(moving).toBe(0);
  await expect(page.getByRole("banner")).toHaveCSS("width", "49px");
});

test("a narrow sidebar in a low window fades where it goes on", async ({ page }) => {
  await page.setViewportSize({ width: 1280, height: 560 });
  await page.goto("dashboard/");
  await page.getByRole("button", { name: "Make the sidebar narrow" }).click();
  const list = page.getByRole("banner").getByRole("navigation");
  const fades = () => list.evaluate((each) => ["--above", "--below"].map((name) => parseFloat(getComputedStyle(each).getPropertyValue(name))));
  await expect.poll(fades).toEqual([0, 24]);
  await list.evaluate((each) => each.scrollTo(0, each.scrollHeight));
  await expect.poll(fades).toEqual([24, 0]);
});

for (const [width, path] of [[1440, "dashboard/"], [1440, "sectors/health-care/"], [768, "compare/"], [375, "compare/"], [320, "sectors/information-technology/"]] as const)
  test(`every line leads to its name without a gap, and nothing runs behind the names: ${path} at ${width} px`, async ({ page }) => {
    await page.setViewportSize({ width, height: 900 });
    await page.goto(path);
    const plot = page.locator(".comparison-plot > svg").first();
    await plot.scrollIntoViewIfNeeded();
    const found = await plot.evaluate((svg: SVGSVGElement) => {
      const box = (element: Element) => element.getBoundingClientRect();
      const middle = (element: Element) => box(element).top + box(element).height / 2;
      const names = [...svg.querySelectorAll("text[data-name-of]")].filter((name) => box(name).width > 0);
      const gridEnds = Math.max(...[...svg.querySelectorAll("line")].filter((line) => line.getAttribute("x1") === null).map((line) => box(line).right));
      return names.map((name) => {
        const ticker = (name as SVGElement).dataset.nameOf!;
        const last = [...svg.querySelectorAll(`[data-line="${ticker}"] circle`)].at(-1)!;
        const way = box(name.parentElement!.querySelector("path")!);
        const early = [...name.closest("g")!.parentElement!.querySelectorAll("line[stroke-opacity]")].map(box)[0];
        const point = box(last).left + box(last).width / 2;
        return {
          ticker,
          startsAtPoint: Math.abs((early ?? way).left - point) < 2,
          meets: early === undefined || Math.abs(early.right - way.left) < 2,
          toName: box(name).left - way.right,
          besideName: Math.min(Math.abs(way.top - middle(name)), Math.abs(way.bottom - middle(name))) < 2.5,
          overGrid: gridEnds > box(name).left,
          outside: box(name).right > document.documentElement.clientWidth,
          top: box(name).top,
          bottom: box(name).bottom,
        };
      });
    });
    expect(found.length).toBeGreaterThanOrEqual(2);
    for (const { ticker, toName, startsAtPoint, meets, besideName, overGrid, outside } of found) {
      expect({ ticker, startsAtPoint, meets, besideName, overGrid, outside }).toEqual({ ticker, startsAtPoint: true, meets: true, besideName: true, overGrid: false, outside: false });
      expect(toName).toBeGreaterThan(2);
      expect(toName).toBeLessThan(8);
    }
    const inOrder = found.sort((a, b) => a.top - b.top);
    for (const [at, name] of inOrder.slice(1).entries()) expect(name.top).toBeGreaterThanOrEqual(inOrder[at]!.bottom - 1.5);
  });
