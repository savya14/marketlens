/**
 * The motion of the charts made of small squares: how high a bar is and how far a ring is filled at a moment, and what
 * the pointer does to them. The squares themselves are in lib/dither.ts.
 */
import { LIFTED, shadeOf } from "@/lib/dither";
import { wantsStillness, whenArrived } from "@/lib/motion";

/** One side of a square, in pixels of the page. */
export const SQUARE = 2;

const BAR_RISES = 400;
/** The next bar starts so much later. */
const BAR_WAITS = 100;
const RING_FILLS = 900;
/** What the pointer lights is there after about four times this. */
const FOLLOWS = 80;
/** What is left of a bar's strength while another one is pointed at. */
const DIMMED = 0.61;

const within = (part: number) => Math.min(1, Math.max(0, part));

/** How much of its height a bar has: quick at the start, and slow where it arrives. */
export const risen = (time: number, at: number) => 1 - (1 - within((time - at * BAR_WAITS) / BAR_RISES)) ** 3;

/** How much of the ring is filled: slow at both ends. */
export function filled(time: number): number {
  const part = within(time / RING_FILLS);
  return part < 0.5 ? 4 * part ** 3 : 1 - (2 - 2 * part) ** 3 / 2;
}

export const barsTake = (count: number) => (count - 1) * BAR_WAITS + BAR_RISES;
export const RING_TAKES = RING_FILLS;

/** One step of `now` towards `goal`, the same way for every frame rate. */
export function follow(now: number, goal: number, passed: number): number {
  const next = now + (goal - now) * (1 - Math.exp(-passed / FOLLOWS));
  return Math.abs(goal - next) < 0.004 ? goal : next;
}

/** Sets one square: with the first or the second colour, and how strong. */
export type Put = (x: number, y: number, colour: 0 | 1, strength: number) => void;
export type Moment = {
  time: number;
  /** How far each part is lit by the pointer, from 0 to 1. */
  lit: readonly number[];
  /** How far the pointer is on any part at all. */
  busy: number;
};
export type Draw = (put: Put, size: { width: number; height: number }, moment: Moment) => void;

/** Bars that stand on the lower edge. `shares` are parts of the height. */
export function drawBars(shares: readonly number[]): Draw {
  return (put, { width, height }, { time, lit, busy }) => {
    const slot = width / shares.length;
    const thick = Math.round(slot * 0.6);
    shares.forEach((share, at) => {
      const rows = Math.max(1, Math.round(share * height * risen(time, at)));
      const light = lit[at] ?? 0;
      const rest = 1 - (1 - DIMMED) * Math.max(0, busy - light);
      const left = Math.round(slot * (at + 0.5) - thick / 2);
      for (let row = 0; row < rows; row++) {
        const y = height - rows + row;
        const depth = rows > 1 ? row / (rows - 1) : 0;
        for (let x = left; x < left + thick; x++) {
          // The upper edge is a line, so that the height can be read.
          const strength = row < 2 ? [0.75, 0.435][row]! : shadeOf(x, y, depth, light);
          put(x, y, 0, strength * rest);
        }
      }
    });
  };
}

/** A ring that fills clockwise from the top. A part that is pointed at comes out by `LIFTED` squares. */
export function drawRing(shares: readonly number[], radius: number, hole: number): Draw {
  const total = shares.reduce((sum, share) => sum + share, 0) || 1;
  let sum = 0;
  const ends = shares.map((share) => (sum += share / total));
  return (put, { width, height }, { time, lit }) => {
    const until = filled(time);
    for (let y = 0; y < height; y++)
      for (let x = 0; x < width; x++) {
        const { out, turn } = polar(x + 0.5 - width / 2, y + 0.5 - height / 2);
        if (out < hole || out > radius + LIFTED || turn >= until) continue;
        const at = partAt(turn, ends);
        const light = lit[at] ?? 0;
        const edge = radius + LIFTED * light;
        if (out <= edge) put(x, y, at === 0 ? 0 : 1, shadeOf(x, y, (out - hole) / (edge - hole), light));
      }
  };
}

/** From the middle: how far out, and which part of a whole turn, clockwise from the top. */
export const polar = (dx: number, dy: number) => ({
  out: Math.hypot(dx, dy),
  turn: (Math.atan2(dx, -dy) / (2 * Math.PI) + 1) % 1,
});

export function partAt(turn: number, ends: readonly number[]): number {
  const at = ends.findIndex((end) => turn < end);
  return at < 0 ? ends.length - 1 : at;
}

const rgbOf = (colour: string) => (colour.match(/[\d.]+/g) ?? []).slice(0, 3).map(Number);

/**
 * Draws on a canvas: once a frame while something moves, and once more in another theme or at another size. It begins
 * when the canvas comes into view, and not while the page still arrives. `point` says which part the pointer is on. The two colours are the CSS `color` and
 * `fill` of the canvas.
 */
export function paintDots(canvas: HTMLCanvasElement, draw: Draw, parts: number, takes: number) {
  const context = canvas.getContext("2d");
  const lit: number[] = Array.from({ length: parts }, () => 0);
  let busy = 0;
  let chosen: number | undefined;
  let time = wantsStillness() ? takes : 0;
  let runs = wantsStillness();
  let last: number | undefined;
  let frame = 0;
  let stopped = false;

  function paint() {
    const { width, height } = canvas;
    if (!context || width === 0 || height === 0) return;
    const style = getComputedStyle(canvas);
    const colours = [rgbOf(style.color), rgbOf(style.fill)];
    const image = context.createImageData(width, height);
    draw(
      (x, y, colour, strength) => {
        if (x < 0 || x >= width) return;
        const [red = 0, green = 0, blue = 0] = colours[colour]!;
        image.data.set([red, green, blue, Math.round(strength * 255)], (y * width + x) * 4);
      },
      canvas,
      { time, lit, busy },
    );
    context.putImageData(image, 0, 0);
  }

  function step(now: number) {
    const passed = wantsStillness() ? 1e6 : Math.min(now - (last ?? now), 64);
    last = now;
    if (runs) time = Math.min(takes, time + passed);
    lit.forEach((each, at) => (lit[at] = follow(each, at === chosen ? 1 : 0, passed)));
    busy = follow(busy, chosen === undefined ? 0 : 1, passed);
    paint();
    const rests = lit.every((each, at) => each === (at === chosen ? 1 : 0)) && busy === (chosen === undefined ? 0 : 1);
    frame = (runs && time < takes) || !rests ? requestAnimationFrame(step) : 0;
  }
  const wake = () => {
    if (frame !== 0) return;
    last = undefined;
    frame = requestAnimationFrame(step);
  };

  const fit = () => {
    const box = canvas.parentElement!;
    const [width, height] = [Math.round(box.clientWidth / SQUARE), Math.round(box.clientHeight / SQUARE)];
    if (canvas.width === width && canvas.height === height) return;
    Object.assign(canvas, { width, height });
    Object.assign(canvas.style, { width: `${width * SQUARE}px`, height: `${height * SQUARE}px` });
    paint();
  };
  fit();
  const sizes = new ResizeObserver(fit);
  sizes.observe(canvas.parentElement!);
  const seen = new IntersectionObserver(
    ([entry]) => {
      if (!entry?.isIntersecting) return;
      seen.disconnect();
      whenArrived(() => {
        if (stopped) return;
        runs = true;
        wake();
      });
    },
    { threshold: 0.3 },
  );
  seen.observe(canvas);
  const theme = new MutationObserver(paint);
  theme.observe(document.documentElement, { attributeFilter: ["data-theme"] });
  const system = window.matchMedia("(prefers-color-scheme: dark)");
  system.addEventListener("change", paint);

  return {
    point(at: number | undefined) {
      if (at === chosen) return;
      chosen = at;
      wake();
    },
    stop() {
      stopped = true;
      cancelAnimationFrame(frame);
      for (const each of [sizes, seen, theme]) each.disconnect();
      system.removeEventListener("change", paint);
    },
  };
}
