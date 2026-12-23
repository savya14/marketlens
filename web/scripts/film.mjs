/**
 * Makes the microfilm of the showcase (docs/specs/web-design.md 15): hundreds of tiny pages with the real
 * text of the five companies' annual reports, laid out in the browser and photographed. The images are
 * committed, so this runs only when the film should look different:
 *
 *     API_BASE_URL=http://localhost:8000 node scripts/film.mjs
 *
 * It writes showcase/film/*.avif and film.css (the size of the film, and where the lines of the lens lie
 * on it), and the share image, showcase/app/opengraph-image.jpg.
 */
import { readFile, writeFile } from "node:fs/promises";

import { chromium } from "@playwright/test";
import sharp from "sharp";

const API = process.env.API_BASE_URL ?? "http://localhost:8000";
const FILM = new URL("../showcase/film/", import.meta.url);

/** The lines that the lens shows. Their places are measured in the finished layout. */
const PLACES = {
  risks: /^Failure to meet the evolving needs/,
  revenue: /^Revenue \$ [\d,]+ \$ [\d,]+ (Up|Down)/,
  cash: /^Cash and cash equivalents \$ [\d,]+ \$/,
};

/**
 * What is photographed, in CSS pixels: `at` is where the line about revenue lies, `page` the width of a
 * page, `light` how far the light reaches, and `quality` what keeps the file under its limit.
 */
const SHOTS = {
  desktop: { width: 1920, height: 1180, at: [1312, 420], page: 106, light: [820, 560], scale: 2, quality: 58 },
  phone: { width: 560, height: 1360, at: [280, 780], page: 88, light: [420, 420], scale: 2, quality: 60 },
  strip: { width: 1920, height: 120, at: [900, -110], page: 106, light: [1500, 900], scale: 1.5, quality: 60 },
};

/** What a link to the site looks like in a chat. The lens is one wide opening with the row in very large type. */
const SHARE = { width: 1200, height: 630, at: [600, 460], page: 128, light: [980, 560] };

/** One printed page of 8.5 by 11 inches, as it is laid out before it becomes tiny. */
const PAPER = { width: 816, height: 1056, lines: 49, characters: 98 };

// ---------------------------------------------------------------- the text

async function get(path) {
  for (;;) {
    const answer = await fetch(API + path);
    if (answer.ok) return answer.json();
    if (answer.status !== 429) throw new Error(`${path}: ${answer.status}`);
    const seconds = Number(answer.headers.get("retry-after") ?? 1);
    await new Promise((done) => setTimeout(done, 1000 * seconds));
  }
}

/** The paragraphs of a section, cut where the API says that a line starts. */
async function paragraphsOf(accession, item) {
  const lines = [];
  for (let offset = 0; offset !== null; ) {
    const part = await get(
      `/v1/filings/${accession}/sections/${item}?offset=${offset}&length=100000`,
    );
    const characters = Array.from(part.text);
    const starts = [...new Set([0, ...part.paragraph_starts])];
    starts.forEach((start, at) => {
      lines.push(characters.slice(start, starts[at + 1]).join("").trim());
    });
    offset = part.next_offset;
  }
  return lines.filter((line) => line !== "" && !/^(\d{1,3}|table of contents)$/i.test(line));
}

const FIGURES =
  /^(.*?[^\d$(.,\s])((?:\s+(?:\$\s*)?\(?-?[\d,.]+\)?(?:\s*%)?|\s+—)+)(\s+(?:Up|Down)\s+\d+\s*%)?$/;
const SIGNS = { "&": "&amp;", "<": "&lt;", ">": "&gt;" };
const escaped = (text) => text.replace(/[&<>]/g, (sign) => SIGNS[sign]);

/** The lines of the lens are NVIDIA's; other companies have lines that begin with the same words. */
const LENS_ON = "NVDA";

/** A paragraph as it stands on paper: a heading, a point of a list, a row of figures, or plain text. */
function setInType(line, ticker) {
  const place = ticker === LENS_ON && Object.keys(PLACES).find((name) => PLACES[name].test(line));
  const mark = place ? ` data-place="${place}"` : "";
  const figures = line.length < 130 && FIGURES.exec(line);
  if (figures) {
    const cells = figures[2].trim().split(/(?<=[\d)%—])\s+(?=[$(\d—-])/);
    if (figures[3]) cells.push(figures[3]);
    const columns = cells.map((cell) => `<b>${escaped(cell)}</b>`).join("");
    return {
      html: `<div class="row"${mark}><span>${escaped(figures[1])}</span>${columns}</div>`,
      lines: 1.15,
    };
  }
  const isPoint = line.startsWith("•");
  const isHeading = !isPoint && line.length < 100 && !/[;:,]$/.test(line);
  const kind = isPoint ? "point" : isHeading ? "heading" : "text";
  return {
    html: `<div class="${kind}"${mark}>${escaped(line)}</div>`,
    lines: Math.ceil(line.length / PAPER.characters) + 0.55,
  };
}

function pagesOf(lines, ticker) {
  const pages = [[]];
  let room = PAPER.lines;
  for (const line of lines) {
    const set = setInType(line, ticker);
    if (room < Math.min(set.lines, 6)) {
      pages.push([]);
      room = PAPER.lines;
    }
    pages.at(-1).push(set.html);
    room -= set.lines;
  }
  return pages.map((page) => page.join(""));
}

async function reportOf(ticker) {
  const { filings } = await get(`/v1/companies/${ticker}/filings?form=10-K&limit=1`);
  const filing = await get(`/v1/filings/${filings[0].accession_no}`);
  const [sections, lines] = [{}, {}];
  for (const { item_code } of filing.sections) {
    lines[item_code] = await paragraphsOf(filing.accession_no, item_code);
    sections[item_code] = pagesOf(lines[item_code], ticker);
  }
  return { filing, sections, lines };
}

// ---------------------------------------------------------------- the film

const COLUMNS = 6;

/** A sheet of film: a strip with the name of the filing, as on real microfiche, over rows of its pages. */
function sheetOf({ filing, sections }, rows) {
  const name = [
    `<b>${escaped(filing.company_name)}</b>`,
    filing.form_type,
    `FY${filing.fiscal_year}`,
    filing.accession_no,
  ];
  const pages = rows.flat().map(([item, page]) => sections[item]?.[page] ?? "");
  return `<section><header>${name.map((part) => `<span>${part}</span>`).join("")}</header>
    <div class="pages">${pages.map((page) => `<article>${page}</article>`).join("")}</div></section>`;
}

/** A row of pages of one section, from page `first` on. */
const run = (item, first) => Array.from({ length: COLUMNS }, (_, at) => [item, first + at]);

/**
 * Four sheets across and three down, so that turned as they are they reach every edge. NVIDIA's has the
 * three places of the lens in one column, one row below the other: the first risk factor, the summary of
 * the year, and the cash at its end.
 */
function sheetsOf({ AAPL, AMZN, GOOGL, MSFT, NVDA }) {
  const pageOf = (item, name) =>
    NVDA.sections[item].findIndex((page) => page.includes(`data-place="${name}"`));
  /** The row whose third page is the one with the place. What is before the section comes from Item 1. */
  const around = (item, name) =>
    run(item, pageOf(item, name) - 2).map(([, page]) => (page < 0 ? ["1", 12 + page] : [item, page]));
  const rows = (item, first) => Array.from({ length: 6 }, (_, at) => run(item, first + at * COLUMNS));
  return [
    sheetOf(AMZN, rows("8", 0)),
    sheetOf(GOOGL, rows("8", 14)),
    sheetOf(MSFT, rows("8", 8)),
    sheetOf(AAPL, rows("1A", 0)),
    sheetOf(MSFT, [run("1A", 6), run("7", 6), run("1", 0), run("8", 24), run("8", 30), run("1A", 12)]),
    sheetOf(GOOGL, [run("1A", 0), run("7", 0), run("7", 6), run("8", 2), run("8", 8), run("8", 14)]),
    sheetOf(NVDA, [
      run("1", 0),
      around("1A", "risks"),
      around("7", "revenue"),
      around("7", "cash"),
      run("1A", 6),
      run("1A", 12),
    ]),
    sheetOf(AAPL, [run("8", 0), run("8", 6), run("7", 0), run("1A", 0), run("8", 12), run("1A", 6)]),
    sheetOf(AMZN, rows("1A", 0)),
    sheetOf(MSFT, [run("7", 0), run("8", 0), run("1A", 0), run("8", 6), run("8", 12), run("8", 18)]),
    sheetOf(AMZN, [run("7", 0), run("8", 0), run("8", 6), run("1A", 0), run("8", 12), run("8", 18)]),
    sheetOf(GOOGL, [run("8", 20), run("8", 26), run("8", 32), run("1A", 6), run("8", 38), run("8", 44)]),
  ].join("");
}

async function tokens() {
  const css = await readFile(new URL("../app/globals.css", import.meta.url), "utf8");
  return (name, theme) => {
    const pair = new RegExp(`--${name}: light-dark\\((#\\w+), (#\\w+)\\)`).exec(css);
    if (!pair) throw new Error(`no colour --${name} in globals.css`);
    return pair[theme === "light" ? 1 : 2];
  };
}

/** Not "Serif": that is what CSS calls the machine's own serif, in small or capital letters. */
async function face(name, file, weights) {
  const data = await readFile(new URL(`../lib/fonts/${file}`, import.meta.url));
  return `@font-face { font-family: ${name}; font-weight: ${weights}; src: url(data:font/woff2;base64,${data.toString("base64")}); }`;
}

/** The light comes from behind the film and is strongest at the line; far from it the film is dim and soft. */
function filmHtml({ sheets, faces, colour, theme, shot }) {
  const { width, height, light } = shot;
  const dark = theme === "dark";
  const type = dark ? "rgb(126 144 255" : "rgb(186 198 255";
  return `<style>
    ${faces}
    * { box-sizing: border-box; margin: 0; }
    body { width: ${width}px; height: ${height}px; overflow: hidden; background: ${colour("film-deep", theme)}; }
    .lamp, .layer { position: absolute; inset: 0; }
    .lamp { background: radial-gradient(${light[0]}px ${light[1]}px at var(--x) var(--y), ${colour("film-lit", theme)}, ${colour("film-lit", theme)} 12%, transparent); }
    .sheets { position: absolute; left: 0; top: 0; transform-origin: 0 0; display: grid; grid-template-columns: repeat(4, max-content); gap: 120px 130px; font: 13.5px/18px LensSerif; color: ${type} / 1); }
    .far { filter: blur(1.2px); opacity: 0.2; }
    .near { opacity: ${dark ? 0.62 : 0.66}; mask-image: radial-gradient(${light[0] * 0.92}px ${light[1] * 0.92}px at var(--x) var(--y), #000 30%, transparent); }
    header { display: flex; gap: 90px; padding: 0 0 34px; font: 400 74px/90px LensSans; letter-spacing: 0.01em; white-space: nowrap; }
    header b { font-weight: 650; }
    .pages { display: grid; grid-template-columns: repeat(${COLUMNS}, ${PAPER.width}px); gap: 38px; }
    article { height: ${PAPER.height}px; padding: 80px 78px; overflow: hidden; text-align: justify; background: ${type} / ${dark ? 0.13 : 0.12}); }
    .heading { margin: 10px 0 6px; font-weight: 700; text-align: left; }
    .text { margin-bottom: 9px; }
    .point { margin-bottom: 7px; padding-left: 22px; }
    .row { display: flex; gap: 12px; padding: 1px 0; border-bottom: 1px solid ${type} / 0.35); }
    .row span { flex: 1; }
    .row b { width: 84px; text-align: right; font-weight: 400; }
  </style>
  <div class="lamp"></div>
  <div class="layer far"><div class="sheets">${sheets}</div></div>
  <div class="layer near"><div class="sheets">${sheets}</div></div>`;
}

/** The film with the name, the headline and the lens on it: the row about revenue between its neighbours. */
function shareHtml({ film, colour, report: { filing, lines } }) {
  const section = lines["7"];
  const at = section.findIndex((line) => PLACES.revenue.test(line));
  const [before, row, after] = [-1, 0, 1].map((step) => escaped(section[at + step]));
  const ink = (name) => colour(name, "light");
  return `${film}<style>
    .share { position: absolute; inset: 0; padding: 52px 64px; font-family: LensSans; color: #fff; }
    .name { display: flex; align-items: center; gap: 16px; font-size: 32px; line-height: 44px; font-weight: 600; letter-spacing: -0.02em; }
    .name svg { width: 44px; height: 44px; }
    h1 { margin-top: 26px; font-size: 98px; line-height: 0.95; font-weight: 600; letter-spacing: -0.035em; }
    .lens { position: absolute; left: 64px; right: 64px; bottom: 48px; height: 222px; border-radius: 18px; overflow: hidden; background: ${ink("bg")}; box-shadow: 0 0 0 11px rgb(255 255 255 / 0.2), 0 36px 70px -16px rgb(4 7 30 / 0.65); }
    .lines { position: absolute; inset: 0 40px 52px; display: grid; align-content: center; font: 50px/78px LensSerif; white-space: nowrap; color: ${ink("ink-3")}; }
    .lines p + p:not(:last-child) { color: ${ink("ink")}; font-weight: 550; }
    mark { margin: 0 0.06em; padding: 0.02em 0.12em; border-radius: 5px; color: ${ink("film")}; background: ${ink("film-soft")}; box-shadow: 0 0 0 3px ${ink("film")}; font-weight: 650; }
    .source { position: absolute; inset: auto 0 0; height: 52px; padding: 0 40px; border-top: 2px solid ${ink("line")}; background: ${ink("bg")}; font-size: 24px; line-height: 50px; color: ${ink("ink-2")}; }
  </style>
  <div class="share">
    <div class="name"><svg viewBox="0 0 16 16"><path fill="#fff" d="M4 0h8a4 4 0 0 1 4 4v8a4 4 0 0 1-4 4H4a4 4 0 0 1-4-4V4a4 4 0 0 1 4-4Z"/><path fill="${ink("film-lit")}" d="M3 7h10v2H3z"/><path fill="${ink("film-lit")}" opacity=".5" d="M0 4h10v1H0zM6 11h10v1H6z"/></svg>MarketLens</div>
    <h1>See the filing behind<br>every number.</h1>
    <div class="lens">
      <div class="lines"><p>${before}</p><p>${row.replace(/[\d,]+/, "<mark>$&</mark>")}</p><p>${after}</p></div>
      <div class="source">Word for word from ${escaped(filing.company_name)}, ${filing.form_type} for fiscal ${filing.fiscal_year}</div>
    </div>
  </div>`;
}

/** Lay the sheets so that the line about revenue is at `at`, and say where the three lines are then. */
function layOut({ at, page, paper, turn }) {
  document.documentElement.style.setProperty("--x", `${at[0]}px`);
  document.documentElement.style.setProperty("--y", `${at[1]}px`);
  const [far, near] = document.querySelectorAll(".sheets");
  const place = (x, y) => {
    for (const layer of [far, near]) {
      layer.style.transform = `translate(${x}px, ${y}px) rotate(${turn}deg) scale(${page / paper})`;
    }
  };
  const middleOf = (name) => {
    const box = near.querySelector(`[data-place="${name}"]`).getBoundingClientRect();
    return [box.x + box.width / 2, box.y + box.height / 2];
  };
  place(0, 0);
  const [x, y] = middleOf("revenue");
  place(at[0] - x, at[1] - y);
  return Object.fromEntries(
    ["cash", "risks"].map((name) => {
      const [lineX, lineY] = middleOf(name);
      return [name, [lineX - at[0], lineY - at[1]]];
    }),
  );
}

/**
 * What the page needs to lay the film under the lens, all in widths of a tiny page. One arrangement of the
 * sheets serves all sizes, so the distances between the three lines are the same for each.
 */
function filmCss(lines) {
  const pages = (pixels, { page }) => Math.round((pixels / page) * 1000) / 1000;
  const measures = (name) => {
    const { width, height, at } = SHOTS[name];
    const [w, h, x, y] = [width, height, ...at].map((pixels) => pages(pixels, SHOTS[name]));
    return `--film-w: ${w};\n    --film-h: ${h};\n    --film-x: ${x};\n    --film-y: ${y};`;
  };
  const distances = Object.entries(lines)
    .map(([name, [x, y]]) => `--${name}-x: ${pages(x, SHOTS.desktop)};\n    --${name}-y: ${pages(y, SHOTS.desktop)};`)
    .join("\n    ");
  const image = (name) => `background-image: url("./${name}-light.avif");\n\n    @variant dark {\n      background-image: url("./${name}-dark.avif");\n    }`;
  return `/* Made by scripts/film.mjs. The unit is the width of a tiny page. */
@layer components {
  .lens-stage {
    ${distances}
  }

  .film {
    ${measures("phone")}
    ${image("phone")}
  }

  @media (width >= 64rem) {
    .film {
    ${measures("desktop")}
    ${image("desktop")}
    }
  }

  .film-strip {
    ${image("strip")}
  }
}
`;
}

const TURN = -7;

const colour = await tokens();
const faces = `${await face("LensSerif", "source-serif-4-latin.woff2", "200 900")} ${await face("LensSans", "instrument-sans-latin.woff2", "400 700")}`;
const reports = Object.fromEntries(
  await Promise.all(
    ["AAPL", "AMZN", "GOOGL", "MSFT", "NVDA"].map(async (ticker) => [ticker, await reportOf(ticker)]),
  ),
);
const sheets = sheetsOf(reports);

const browser = await chromium.launch();
let lines = {};
await Promise.all(
  Object.entries(SHOTS).flatMap(([name, shot]) =>
    ["light", "dark"].map(async (theme) => {
      const page = await browser.newPage({
        viewport: { width: shot.width, height: shot.height },
        deviceScaleFactor: shot.scale,
      });
      await page.setContent(filmHtml({ sheets, faces, colour, theme, shot }));
      await page.evaluate(() => document.fonts.ready);
      const found = await page.evaluate(layOut, {
        at: shot.at,
        page: shot.page,
        paper: PAPER.width,
        turn: TURN,
      });
      if (name === "desktop") lines = found;
      const photo = await page.screenshot();
      await page.close();
      const file = await sharp(photo).avif({ quality: shot.quality, effort: 7 }).toBuffer();
      await writeFile(new URL(`${name}-${theme}.avif`, FILM), file);
      console.log(`${name}-${theme}.avif`, `${Math.round(file.length / 1024)} KB`);
    }),
  ),
);
{
  const { width, height, at, page: paged } = SHARE;
  const page = await browser.newPage({ viewport: { width, height } });
  const film = filmHtml({ sheets, faces, colour, theme: "light", shot: SHARE });
  await page.setContent(shareHtml({ film, colour, report: reports.NVDA }));
  await page.evaluate(() => document.fonts.ready);
  await page.evaluate(layOut, { at, page: paged, paper: PAPER.width, turn: TURN });
  // JPEG: not every chat shows a newer format.
  const file = await sharp(await page.screenshot()).jpeg({ quality: 84, mozjpeg: true }).toBuffer();
  await writeFile(new URL("../app/opengraph-image.jpg", FILM), file);
  console.log("opengraph-image.jpg", `${Math.round(file.length / 1024)} KB`);
}
await browser.close();
await writeFile(new URL("film.css", FILM), filmCss(lines));
