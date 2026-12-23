import type { Schemas } from "@/lib/api/client";

/**
 * Where the shapes of a chart are. Only here does a value become a number, which may round it: that is
 * good enough for a place on a screen, and every text uses the original string.
 */

type Value = Schemas["MetricValue"];

/** The numbers at the bottom and at the top of a plot. */
export type Scale = { low: number; high: number };

/**
 * From the lowest value to the highest, and always with zero. A bar has to begin there to be as long as
 * its value, and a line that began elsewhere would make every change look large.
 */
export function scaleOf(values: Value[]): Scale {
  const numbers = values.map(({ value }) => Number(value));
  const low = Math.min(0, ...numbers);
  const high = Math.max(0, ...numbers);
  return low === high ? { low: 0, high: 1 } : { low, high };
}

/** The steps a reader can count in, for a range between 1 and 10. */
const STEPS = [0.2, 0.25, 0.5, 1, 2, 2.5, 5];
const FEWEST = 3;
const MOST = 5;

/**
 * The scale up to the next round numbers, and the lines to draw there: with three to five steps, and of
 * those the ones that leave the least of the plot empty.
 */
export function roundScale(values: Value[]): Scale & { ticks: number[] } {
  const { low, high } = scaleOf(values);
  const power = 10 ** Math.floor(Math.log10(high - low));
  const scales = STEPS.map((each) => {
    const step = each * power;
    return { step, from: Math.floor(low / step), to: Math.ceil(high / step) };
  });
  const best = scales
    .filter(({ from, to }) => to - from >= FEWEST && to - from <= MOST)
    .sort((a, b) => (a.to - a.from) * a.step - (b.to - b.from) * b.step || b.step - a.step)[0];
  const { step, from, to } = best ?? { step: high - low, from: low < 0 ? -1 : 0, to: 1 };
  const ticks = Array.from({ length: to - from + 1 }, (_, at) => (from + at) * step);
  return { low: from * step, high: to * step, ticks };
}

/** Two digits are finer than a pixel, and keep the page small. */
const percent = (share: number) => Math.round(share * 10_000) / 100;

/** How far down in the plot a number is, in percent of its height. */
export function depthOf(number: number, { low, high }: Scale): number {
  return percent((high - number) / (high - low));
}

/** A bar from zero to its value: above the line of zero, or below it for a negative value. */
export function barOf(value: Value, scale: Scale): { top: number; height: number } {
  const zero = depthOf(0, scale);
  const end = depthOf(Number(value.value), scale);
  return { top: Math.min(zero, end), height: percent(Math.abs(zero - end) / 100) };
}

/** Where a period is along the plot, in percent: the middle of its share of the width. */
export function middleOf(at: number, places: number): number {
  return percent((at + 0.5) / places);
}

/**
 * Labels that must not cover each other: each as close to its own place as the others allow, in the same
 * order, and all on the plot. In percent of its height, like everything here.
 */
export function spread(depths: number[], gap: number): number[] {
  const order = depths.map((depth, at) => ({ depth, at })).sort((a, b) => a.depth - b.depth);
  const placed: number[] = [];
  let last = -Infinity;
  for (const { depth, at } of order) {
    last = Math.max(depth, last + gap);
    placed[at] = last;
  }
  // What went over the lower edge goes back up, and pushes those above it only as far as needed.
  let limit = 100;
  for (const { at } of order.reverse()) {
    limit = Math.min(placed[at] ?? 0, limit);
    placed[at] = limit;
    limit -= gap;
  }
  return placed;
}

/**
 * The part of a period's column that belongs to each of its points: up to the middle between it and the
 * next one. So the pointer always finds the nearest point, however close two of them are.
 */
export function shares(depths: (number | undefined)[]): { top: number; height: number }[] {
  const known = depths.filter((depth) => depth !== undefined).sort((a, b) => a - b);
  return depths.map((depth) => {
    if (depth === undefined) return { top: 0, height: 0 };
    const at = known.indexOf(depth);
    const above = known[at - 1];
    const below = known[known.lastIndexOf(depth) + 1];
    const top = above === undefined ? 0 : (above + depth) / 2;
    const bottom = below === undefined ? 100 : (depth + below) / 2;
    return { top, height: bottom - top };
  });
}

/** The pairs of neighbours that a line may connect: a period without a value is a gap in it. */
export function stretches(values: (Value | undefined)[]): [number, number][] {
  return values.flatMap((value, at) =>
    at > 0 && value !== undefined && values[at - 1] !== undefined ? [[at - 1, at]] : [],
  );
}

/** Whether these are amounts of a period, drawn as bars, and not balances on a day. */
export function isFlow(values: Value[]): boolean {
  return values.some(({ period_start }) => period_start !== null);
}
