/**
 * Makes the microfilm of the hero and the share image (docs/specs/web-design.md 11): hundreds of tiny pages
 * with the real text of the five companies' annual reports. The pages are laid out flat in a browser, and a
 * small camera in this file takes a picture of them: from the side, sharp in one band only, with a lamp
 * behind the film. The images are committed, so this runs only when the film should look different:
 *
 *     API_BASE_URL=http://localhost:8000 node scripts/film.mjs
 *
 * It writes showcase/film/*.avif and showcase/app/opengraph-image.jpg. With `light`, `dark` or `share` at the end it writes
 * only that part.
 */
import { readFile, writeFile } from "node:fs/promises";

import { chromium } from "@playwright/test";
import sharp from "sharp";

const API = process.env.API_BASE_URL ?? "http://localhost:8000";
const WEB = new URL("../", import.meta.url);

/**
 * The pictures. `screen` is the size of the window in CSS pixels that the picture is made for, `scale` its
 * pixels for each of them, and `page` the width of a tiny page in the middle. `quiet` is where the words of
 * the hero stand, in parts of the picture: from the left, the top, to the right, the bottom. No bright page
 * lies there, and the light is lower. `note` is the middle of the small words under the command and how far they reach.
 */
const SHOTS = {
  desktop: {
    screen: [1600, 1000],
    scale: 1.6,
    page: 144,
    at: [3000, 2620],
    quiet: [0.18, 0, 0.82, 0.62],
    note: [0.5, 0.525, 0.17, 0.05],
    quality: { light: 74, dark: 60 },
  },
  phone: {
    screen: [420, 900],
    scale: 2,
    page: 112,
    at: [2520, 2760],
    quiet: [0, 0, 1, 0.58],
    note: [0.5, 0.5, 0.45, 0.05],
    quality: { light: 72, dark: 60 },
  },
};
const SHARE = { screen: [1200, 630], scale: 1, page: 150, at: [3000, 2500], quiet: [0, 0, 1, 0.9] };

/** How the camera stands: tilted away from the film, and both turned a little. In degrees. */
const CAMERA = { tilt: 46, turn: -15, roll: -7, length: 1.05, aperture: 24 };
/** Where the lamp is and how far it reaches, in parts of the picture. */
const LAMP = { x: 0.64, y: 0.42, across: 0.56, down: 0.62 };

/** One printed page of 8.5 by 11 inches, as it is laid out before it becomes tiny. */
const PAPER = { width: 816, height: 1056, lines: 49, characters: 98 };
/** The plate: sheets of film beside and below each other, each a strip with its name over rows of pages. */
const PLATE = { across: 4, down: 3, columns: 7, rows: 5, space: 40, gap: 130, strip: 150, scale: 0.32 };
const SHEETS = "GOOGL AAPL MSFT AMZN MSFT NVDA AAPL GOOGL AMZN MSFT NVDA AAPL".split(" ");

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

/** A paragraph as it stands on paper: a heading, a point of a list, a row of figures, or plain text. */
function setInType(line) {
  const figures = line.length < 130 && FIGURES.exec(line);
  if (figures) {
    const cells = figures[2].trim().split(/(?<=[\d)%—])\s+(?=[$(\d—-])/);
    if (figures[3]) cells.push(figures[3]);
    const columns = cells.map((cell) => `<b>${escaped(cell)}</b>`).join("");
    return { html: `<div class="row"><span>${escaped(figures[1])}</span>${columns}</div>`, lines: 1.15 };
  }
  const isPoint = line.startsWith("•");
  const isHeading = !isPoint && line.length < 100 && !/[;:,]$/.test(line);
  const kind = isPoint ? "point" : isHeading ? "heading" : "text";
  return {
    html: `<div class="${kind}">${escaped(line)}</div>`,
    lines: Math.ceil(line.length / PAPER.characters) + 0.55,
  };
}

function pagesOf(lines) {
  const pages = [[]];
  let room = PAPER.lines;
  for (const line of lines) {
    const set = setInType(line);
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
  const [lines, pages] = [{}, []];
  for (const { item_code } of filing.sections) {
    lines[item_code] = await paragraphsOf(filing.accession_no, item_code);
    pages.push(...pagesOf(lines[item_code]));
  }
  return { filing, lines, pages };
}

// ---------------------------------------------------------------- the camera

const radians = (degrees) => (degrees * Math.PI) / 180;
const wrapped = (at, length) => ((at % length) + length) % length;
const between = (low, value, high) => Math.min(Math.max(value, low), high);
const PER_SHEET = PLATE.columns * PLATE.rows;
const SHEET = {
  width: PLATE.columns * PAPER.width + (PLATE.columns - 1) * PLATE.space + PLATE.gap,
  height: PLATE.strip + PLATE.rows * PAPER.height + (PLATE.rows - 1) * PLATE.space + PLATE.gap,
};
/** In pixels of the plate's picture. */
const plate = {
  width: Math.round(PLATE.across * SHEET.width * PLATE.scale),
  height: Math.round(PLATE.down * SHEET.height * PLATE.scale),
};

/** The same numbers at every run, so that the picture is the same too. */
function dice(seed) {
  let state = seed;
  return () => {
    state = (Math.imul(state, 1664525) + 1013904223) >>> 0;
    return state / 4294967296;
  };
}

/**
 * A camera over the film. The film lies flat, the camera looks at its point `at` and is tilted, so the upper
 * part of the picture is farther away. `onFilm` says which point of the film a pixel shows, how large the
 * pixel is there, and how far out of focus it is; `inPicture` is the way back.
 */
function cameraOf({ screen, scale, page, at }) {
  const [width, height] = screen.map((side) => Math.round(side * scale));
  const [tiltX, tiltY] = [Math.cos(radians(CAMERA.tilt)), Math.sin(radians(CAMERA.tilt))];
  const [turnX, turnY] = [Math.cos(radians(CAMERA.turn)), Math.sin(radians(CAMERA.turn))];
  const [rollX, rollY] = [Math.cos(radians(CAMERA.roll)), Math.sin(radians(CAMERA.roll))];
  const lens = CAMERA.length * Math.max(height, width * 0.6);
  const away = (lens * PAPER.width * PLATE.scale) / (page * scale);
  const aperture = (CAMERA.aperture * height) / 1080;
  return {
    width,
    height,
    onFilm(px, py) {
      const [across, down] = [px - width / 2, py - height / 2];
      const [u, v] = [across * rollX - down * rollY, across * rollY + down * rollX];
      const slope = lens * tiltX + v * tiltY;
      if (slope < lens * 0.04) return null; // beyond the horizon
      const y = (v * away) / slope;
      const depth = away - y * tiltY;
      const x = (u * depth) / lens;
      return {
        x: at[0] + x * turnX + y * turnY,
        y: at[1] - x * turnY + y * turnX,
        across: depth / lens,
        down: (away * lens * tiltX) / (slope * slope),
        soft: (Math.abs(depth - away) / depth) * aperture,
      };
    },
    inPicture(filmX, filmY) {
      const [a, b] = [filmX - at[0], filmY - at[1]];
      const [x, y] = [a * turnX - b * turnY, a * turnY + b * turnX];
      const depth = away - y * tiltY;
      if (depth < away * 0.1) return null;
      const [u, v] = [(lens * x) / depth, (lens * y * tiltX) / depth];
      return [
        (width / 2 + u * rollX + v * rollY) / width,
        (height / 2 - u * rollY + v * rollX) / height,
      ];
    },
  };
}

/** Whether one of nine points of a page lies where the words stand. The plate repeats to all sides. */
function isIn([fromX, fromY, toX, toY], camera, place) {
  const sheet = Math.floor(place / PER_SHEET);
  const column = place % PLATE.columns;
  const row = Math.floor((place % PER_SHEET) / PLATE.columns);
  const left =
    (sheet % PLATE.across) * SHEET.width + PLATE.gap / 2 + column * (PAPER.width + PLATE.space);
  const top =
    Math.floor(sheet / PLATE.across) * SHEET.height +
    PLATE.gap / 2 +
    PLATE.strip +
    row * (PAPER.height + PLATE.space);
  const copies = [-1, 0, 1].flatMap((x) => [-1, 0, 1].map((y) => [x * plate.width, y * plate.height]));
  const points = [0, 0.5, 1].flatMap((x) => [0, 0.5, 1].map((y) => [x * PAPER.width, y * PAPER.height]));
  return copies.some(([copyX, copyY]) =>
    points.some(([x, y]) => {
      const seen = camera.inPicture(
        (left + x) * PLATE.scale + copyX,
        (top + y) * PLATE.scale + copyY,
      );
      return seen && seen[0] > fromX && seen[0] < toX && seen[1] > fromY && seen[1] < toY;
    }),
  );
}

// ---------------------------------------------------------------- the plate

/** Not "Serif": that is what CSS calls the machine's own serif, in small or capital letters. */
async function face(name, file, weights) {
  const data = await readFile(new URL(`lib/fonts/${file}`, WEB));
  return `@font-face { font-family: ${name}; font-weight: ${weights}; src: url(data:font/woff2;base64,${data.toString("base64")}); }`;
}
const FACES = (
  await Promise.all([
    face("FilmSerif", "source-serif-4-latin.woff2", "200 900"),
    face("FilmSans", "figtree-latin.woff2", "300 900"),
    face("FilmHead", "cal-sans-latin.woff2", "400"),
  ])
).join(" ");

/**
 * What lets the light through. By day the pages are brighter than the ground, and a few are paper with black letters. The
 * night has the negative, as most microfilm is: on every page only the letters shine.
 */
const PAGES = {
  light: `
    article { background: rgb(255 255 255 / 0.1); }
    .faint { background: rgb(255 255 255 / 0.05); color: rgb(255 255 255 / 0.6); }
    .pale { background: rgb(255 255 255 / 0.3); }
    .bright { background: rgb(255 255 255 / 0.8); color: #000; }`,
  dark: `
    article { background: rgb(255 255 255 / 0.045); }
    .faint { background: rgb(255 255 255 / 0.02); color: rgb(255 255 255 / 0.5); }
    .pale { background: rgb(255 255 255 / 0.11); font-weight: 560; }
    .bright { background: rgb(255 255 255 / 0.2); font-weight: 640; }`,
};

/** The plate, white on black: how much light each point of the film lets through. */
function plateHtml(reports, kinds, theme) {
  const used = {};
  let place = 0;
  const sheets = SHEETS.map((ticker) => {
    const { filing, pages } = reports[ticker];
    const first = used[ticker] ?? 0;
    used[ticker] = first + PER_SHEET;
    const articles = Array.from({ length: PER_SHEET }, (_, at) => {
      const text = pages[(first + at) % pages.length];
      return `<article class="${kinds[place++]}">${text}</article>`;
    });
    return `<section>
      <header><b>${escaped(filing.company_name)}</b><span>${filing.form_type}</span>
        <span>FY${filing.fiscal_year}</span><span>${filing.accession_no}</span></header>
      <div class="pages">${articles.join("")}</div></section>`;
  });
  return `<style>
    ${FACES}
    * { box-sizing: border-box; margin: 0; }
    body { width: ${plate.width / 2}px; height: ${plate.height / 2}px; overflow: hidden; background: #000; }
    .plate { position: absolute; left: 0; top: 0; display: grid; grid-template-columns: repeat(${PLATE.across}, max-content); gap: ${PLATE.gap}px; padding: ${PLATE.gap / 2}px; transform-origin: 0 0; transform: scale(${PLATE.scale / 2}); font: 450 14.5px/18.4px FilmSerif; color: #fff; }
    header { display: flex; gap: 110px; height: ${PLATE.strip}px; overflow: hidden; font: 400 100px/118px FilmSans; white-space: nowrap; }
    header b { font-weight: 750; }
    .pages { display: grid; grid-template-columns: repeat(${PLATE.columns}, ${PAPER.width}px); gap: ${PLATE.space}px; }
    article { height: ${PAPER.height}px; padding: 80px 78px; overflow: hidden; text-align: justify; }${PAGES[theme]}
    .heading { margin: 10px 0 6px; font-weight: 700; text-align: left; }
    .text { margin-bottom: 9px; }
    .point { margin-bottom: 7px; padding-left: 22px; }
    .row { display: flex; gap: 12px; padding: 1px 0; border-bottom: 1px solid rgb(127 127 127 / 0.5); }
    .row span { flex: 1; }
    .row b { width: 84px; text-align: right; font-weight: 450; }
  </style><div class="plate">${sheets.join("")}</div>`;
}

/** The plate as numbers from 0 to 1, and smaller and smaller copies of it for what is far or soft. */
async function levelsOf(photo) {
  const { data, info } = await sharp(photo, { limitInputPixels: false })
    .greyscale()
    .raw()
    .toBuffer({ resolveWithObject: true });
  const values = new Float32Array(info.width * info.height);
  for (let at = 0; at < values.length; at++) values[at] = data[at * info.channels] / 255;
  const levels = [{ width: info.width, height: info.height, values }];
  while (levels.at(-1).width > 40) {
    const last = levels.at(-1);
    const [width, height] = [last.width >> 1, last.height >> 1];
    const half = new Float32Array(width * height);
    for (let y = 0; y < height; y++) {
      for (let x = 0; x < width; x++) {
        const at = 2 * (y * last.width + x);
        half[y * width + x] =
          (last.values[at] +
            last.values[at + 1] +
            last.values[at + last.width] +
            last.values[at + last.width + 1]) /
          4;
      }
    }
    levels.push({ width, height, values: half });
  }
  return levels;
}

function readAt({ width, height, values }, x, y) {
  const [left, top] = [Math.floor(x), Math.floor(y)];
  const [partX, partY] = [x - left, y - top];
  const [x0, x1] = [wrapped(left, width), wrapped(left + 1, width)];
  const [y0, y1] = [wrapped(top, height) * width, wrapped(top + 1, height) * width];
  const upper = values[y0 + x0] * (1 - partX) + values[y0 + x1] * partX;
  const lower = values[y1 + x0] * (1 - partX) + values[y1 + x1] * partX;
  return upper * (1 - partY) + lower * partY;
}

/** The film at a point, as an average over about `size` pixels of the plate. */
function filmAt(levels, x, y, size) {
  const level = between(0, Math.log2(size), levels.length - 1.001);
  const [lower, part] = [Math.floor(level), level % 1];
  const at = (each) => {
    const scale = levels[each].width / levels[0].width;
    return readAt(levels[each], x * scale - 0.5, y * scale - 0.5);
  };
  return at(lower) * (1 - part) + (part > 0 ? at(lower + 1) * part : 0);
}

/** Places in the round opening of a lens: what is out of focus becomes a soft disc and not a smear. */
const OPENING = Array.from({ length: 12 }, (_, at) => {
  const [radius, angle] = [Math.sqrt((at + 0.5) / 12), at * 2.39996];
  return [radius * Math.cos(angle), radius * Math.sin(angle)];
});

/** The picture without its light: for each pixel, how much the film lets through. */
function photograph(levels, camera) {
  const [turnX, turnY] = [Math.cos(radians(CAMERA.turn)), Math.sin(radians(CAMERA.turn))];
  const picture = new Float32Array(camera.width * camera.height);
  for (let py = 0; py < camera.height; py++) {
    for (let px = 0; px < camera.width; px++) {
      const spot = camera.onFilm(px, py);
      if (spot === null) continue;
      const size = Math.max(0.55, spot.soft * 0.55) * Math.sqrt(spot.across * spot.down);
      const reach = Math.max(0.35, spot.soft);
      let sum = 0;
      for (const [right, below] of OPENING) {
        const [dx, dy] = [right * reach * spot.across, below * reach * spot.down];
        const [x, y] = [spot.x + dx * turnX + dy * turnY, spot.y - dx * turnY + dy * turnX];
        sum += filmAt(levels, x, y, size);
      }
      picture[py * camera.width + px] = sum / OPENING.length;
    }
  }
  return picture;
}

// ---------------------------------------------------------------- the light

/** How bright the lamp is behind a point: strongest at its place, and a little uneven like a real one. */
function lampAt(x, y) {
  const near = Math.exp(-(((x - LAMP.x) / LAMP.across) ** 2 + ((y - LAMP.y) / LAMP.down) ** 2));
  const uneven =
    Math.sin(6.283 * (1.7 * x + 0.9 * y) + 0.3) +
    Math.sin(6.283 * (0.6 * x + 2.3 * y) + 1.9) +
    Math.sin(6.283 * (3.1 * x + 1.4 * y) + 4.2);
  return between(0, near + 0.045 * uneven, 1);
}

/** Lower light where the words stand. */
function calmAt(x, y, [fromX, fromY, toX, toY], less = 0.5) {
  const far =
    ((x - (fromX + toX) / 2) / ((toX - fromX) * 0.56)) ** 2 +
    ((y - (fromY + toY) * 0.56) / ((toY - fromY) * 0.5)) ** 2;
  return 1 - less * Math.exp(-far * far);
}

const partsOf = (hex) => [1, 3, 5].map((at) => parseInt(hex.slice(at, at + 2), 16));
const mix = (from, to, part) => from + (to - from) * part;
const eased = (value, from, to) => {
  const part = between(0, (value - from) / (to - from), 1);
  return part * part * (3 - 2 * part);
};

async function softened(values, { width, height }, sigma) {
  const bytes = Buffer.alloc(values.length);
  for (let at = 0; at < values.length; at++) bytes[at] = between(0, values[at] * 255, 255);
  const { data, info } = await sharp(bytes, { raw: { width, height, channels: 1 } })
    .blur(sigma)
    .raw()
    .toBuffer({ resolveWithObject: true });
  return (at) => data[at * info.channels] / 255;
}

/** By day: blue film on a light table. */
async function byDay(picture, camera, { quiet, scale }, colour) {
  const { width, height } = camera;
  const [deep, lit] = [colour("film-deep", "light"), colour("film-lit", "light")].map(partsOf);
  const [type, hot] = ["#bccaff", "#f4f6ff"].map(partsOf);
  const glow = await softened(picture, camera, 15 * scale);
  const random = dice(11);
  const rgb = Buffer.alloc(width * height * 3);
  for (let py = 0; py < height; py++) {
    for (let px = 0; px < width; px++) {
      const at = py * width + px;
      const [x, y] = [px / width, py / height];
      const lamp = lampAt(x, y);
      const through =
        (picture[at] * 1.15 + glow(at) * 0.2) * (0.16 + 0.98 * lamp) * calmAt(x, y, quiet);
      const light = Math.min(1, through);
      // Fine grain: the sum of a few dice is about normal.
      const thrown = random() + random() + random() + random() + random() + random() - 3;
      const grain = thrown * 3.6 * (0.6 + light);
      const over = eased(light, 0.45, 0.95);
      for (let part = 0; part < 3; part++) {
        const film = deep[part] * (0.66 + 0.34 * lamp) + (lit[part] - deep[part]) * lamp ** 1.25;
        const bright = mix(type[part], hot[part], over);
        rgb[at * 3 + part] = between(0, mix(film, bright, light) + grain, 255);
      }
    }
  }
  return rgb;
}

/** By night the negative: dark pages in the same places, and their letters glow. */
async function byNight(picture, camera, { quiet, note, scale }, colour) {
  const { width, height } = camera;
  const [deep, lit] = [colour("film-deep", "dark"), colour("film-lit", "dark")].map(partsOf);
  const [dim, type, hot] = ["#2f45d6", "#7f93ff", "#eef1ff"].map(partsOf);
  const near = await softened(picture, camera, 4 * scale);
  const wide = await softened(picture, camera, 18 * scale);
  const random = dice(7);
  const rgb = Buffer.alloc(width * height * 3);
  for (let py = 0; py < height; py++) {
    for (let px = 0; px < width; px++) {
      const at = py * width + px;
      const [x, y] = [px / width, py / height];
      const lamp = lampAt(x, y);
      const small = Math.exp(-(((x - note[0]) / note[2]) ** 4) - ((y - note[1]) / note[3]) ** 4);
      const calm = calmAt(x, y, quiet, 0.55) * (1 - 0.6 * small);
      // The curve keeps the page dark between its letters.
      const letters = (Math.max(0, picture[at] - 0.03) * 2.1) ** 1.7;
      const light = between(0, (letters + near(at) * 0.1) * (0.4 + 0.75 * lamp) * calm, 1);
      const haze = wide(at) * (0.3 + 0.7 * lamp) * calm;
      const grain = (random() + random() + random() - 1.5) * 3;
      for (let part = 0; part < 3; part++) {
        const film = mix(deep[part], lit[part], lamp ** 1.3 * 0.62 * calm) + dim[part] * haze * 0.12;
        const ink =
          light < 0.4 ? mix(dim[part], type[part], light / 0.4) : mix(type[part], hot[part], (light - 0.4) / 0.6);
        rgb[at * 3 + part] = between(0, mix(film, ink, light ** 0.9) + grain, 255);
      }
    }
  }
  return rgb;
}

// ---------------------------------------------------------------- the pictures

async function tokens() {
  const css = await readFile(new URL("app/globals.css", WEB), "utf8");
  return (name, theme) => {
    const pair = new RegExp(`--${name}: light-dark\\((#\\w+), (#\\w+)\\)`).exec(css);
    if (!pair) throw new Error(`no colour --${name} in globals.css`);
    return pair[theme === "light" ? 1 : 2];
  };
}

/** Lays the plate out for this picture and photographs it. */
async function take(shot, theme, reports, browser) {
  const camera = cameraOf(shot);
  const random = dice(5);
  const kinds = Array.from({ length: SHEETS.length * PER_SHEET }, (_, place) => {
    const thrown = random();
    if (thrown > 0.9) return "faint";
    if (thrown > 0.2 || isIn(shot.quiet, camera, place)) return "";
    return thrown < 0.1 ? "bright" : "pale";
  });
  const page = await browser.newPage({
    viewport: { width: Math.ceil(plate.width / 2), height: Math.ceil(plate.height / 2) },
    deviceScaleFactor: 2,
  });
  await page.setContent(plateHtml(reports, kinds, theme));
  await page.evaluate(() => document.fonts.ready);
  const levels = await levelsOf(await page.screenshot());
  await page.close();
  return { camera, picture: photograph(levels, camera) };
}

const imageOf = (rgb, { width, height }) => sharp(rgb, { raw: { width, height, channels: 3 } });

/** What a link to the site looks like in a chat: the film, the headline, and the lens with one row. */
function shareHtml({ film, mark, colour, report: { filing, lines } }) {
  const section = lines["7"];
  const at = section.findIndex((line) => /^Revenue \$ [\d,]+ \$ [\d,]+ (Up|Down)/.test(line));
  const [before, row, after] = [-1, 0, 1].map((step) => escaped(section[at + step]));
  const ink = (name) => colour(name, "light");
  return `<style>
    ${FACES}
    * { box-sizing: border-box; margin: 0; }
    body { width: 1200px; height: 630px; overflow: hidden; padding: 50px 64px; background: url(data:image/png;base64,${film.toString("base64")}); font-family: FilmSans; color: #fff; }
    .name { display: flex; align-items: center; gap: 15px; font: 34px/44px FilmHead; }
    .name svg { width: 38px; height: 38px; }
    h1 { margin-top: 24px; font: 106px/0.93 FilmHead; letter-spacing: -0.01em; text-shadow: 0 2px 4px rgb(8 12 60 / 0.25), 0 10px 40px rgb(8 12 60 / 0.35); }
    .lens { position: absolute; left: 64px; right: 64px; bottom: 46px; height: 222px; border-radius: 18px; overflow: hidden; background: ${ink("bg")}; box-shadow: 0 0 0 10px rgb(255 255 255 / 0.24), 0 36px 70px -16px rgb(4 7 30 / 0.65); }
    .lines { position: absolute; inset: 0 40px 52px; display: grid; align-content: center; font: 50px/78px FilmSerif; white-space: nowrap; color: ${ink("ink-3")}; }
    .lines p + p:not(:last-child) { color: ${ink("ink")}; font-weight: 550; }
    mark { margin: 0 0.06em; padding: 0.02em 0.12em; border-radius: 6px; color: ${ink("film")}; background: ${ink("film-soft")}; box-shadow: 0 0 0 3px ${ink("film")}; font-weight: 650; }
    .source { position: absolute; inset: auto 0 0; height: 52px; padding: 0 40px; border-top: 2px solid ${ink("line")}; background: ${ink("bg")}; font-size: 24px; line-height: 50px; color: ${ink("ink-2")}; }
  </style>
  <div class="name"><svg viewBox="0 0 94 94" fill="#fff">${mark}</svg>marketlens</div>
  <h1>See the filing<br>behind every number.</h1>
  <div class="lens">
    <div class="lines"><p>${before}</p><p>${row.replace(/[\d,]+/, "<mark>$&</mark>")}</p><p>${after}</p></div>
    <div class="source">Word for word from ${escaped(filing.company_name)}, ${filing.form_type} for fiscal ${filing.fiscal_year}</div>
  </div>`;
}

const colour = await tokens();
const tickers = [...new Set(SHEETS)];
const reports = Object.fromEntries(
  await Promise.all(tickers.map(async (ticker) => [ticker, await reportOf(ticker)])),
);
const browser = await chromium.launch();
const only = process.argv[2];
for (const [name, shot] of Object.entries(SHOTS)) {
  for (const [theme, lit] of Object.entries({ light: byDay, dark: byNight })) {
    if (only && only !== theme) continue;
    const { camera, picture } = await take(shot, theme, reports, browser);
    const file = await imageOf(await lit(picture, camera, shot, colour), camera)
      .avif({ quality: shot.quality[theme], effort: 7 })
      .toBuffer();
    await writeFile(new URL(`showcase/film/${name}-${theme}.avif`, WEB), file);
    console.log(`${name}-${theme}.avif`, `${Math.round(file.length / 1024)} KB`);
  }
}
if (!only || only === "share") {
  const { camera, picture } = await take(SHARE, "light", reports, browser);
  const film = await imageOf(await byDay(picture, camera, SHARE, colour), camera).png().toBuffer();
  const page = await browser.newPage({ viewport: { width: 1200, height: 630 } });
  const mark = (await readFile(new URL("app/icon.svg", WEB), "utf8")).match(/<path .*\/>/g).join("");
  await page.setContent(shareHtml({ film, mark, colour, report: reports.NVDA }));
  await page.evaluate(() => document.fonts.ready);
  // JPEG: not every chat shows a newer format.
  const file = await sharp(await page.screenshot()).jpeg({ quality: 84, mozjpeg: true }).toBuffer();
  await writeFile(new URL("showcase/app/opengraph-image.jpg", WEB), file);
  console.log("opengraph-image.jpg", `${Math.round(file.length / 1024)} KB`);
}
await browser.close();
