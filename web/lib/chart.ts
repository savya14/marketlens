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

/** How long a bar is beside the longest of them, in percent. Less than nothing has no length. */
export function lengthOf(value: string, all: string[]): number {
  const longest = Math.max(0, ...all.map(Number));
  return longest === 0 ? 0 : (Math.max(0, Number(value)) / longest) * 100;
}

/** The steps a reader can count in, for a range between 1 and 10. */
const STEPS = [0.2, 0.25, 0.5, 1, 2, 2.5, 5];
const FEWEST = 3;
const MOST = 5;

/** The scale of a plot with an axis: its lines are at round numbers. */
type RoundScale = Scale & { ticks: number[] };

/**
 * The scale up to the next round numbers, and the lines to draw there: with three to five steps, and of
 * those the ones that leave the least of the plot empty.
 */
export function roundScale(values: Value[]): RoundScale {
  const range = scaleOf(values);
  const size = range.high - range.low;
  const power = 10 ** Math.floor(Math.log10(size));
  const best = STEPS.map((each) => inSteps(range, each * power))
    .filter(({ ticks }) => ticks.length > FEWEST && ticks.length <= MOST + 1)
    .sort((a, b) => a.high - a.low - (b.high - b.low) || a.ticks.length - b.ticks.length)[0];
  return best ?? inSteps(range, size);
}

function inSteps({ low, high }: Scale, step: number): RoundScale {
  const below = side(-low, step);
  const above = side(high, step);
  const ticks = Array.from(
    { length: below.steps + above.steps + 1 },
    (_, at) => (at - below.steps) * step,
  );
  return { low: -below.end, high: above.end, ticks };
}

/**
 * How far the plot goes on one side of zero. If all of it is shorter than half a step, it ends a little
 * after that and has no line: one small loss would otherwise leave a quarter of the plot empty.
 */
function side(length: number, step: number): { steps: number; end: number } {
  if (length > 0 && length < step / 2) return { steps: 0, end: length + step / 10 };
  const steps = Math.ceil(length / step);
  return { steps, end: steps * step };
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
 * Labels that must not cover each other: in the same order, all on the plot, and together as close to their own places
 * as the others allow. So a crowd opens to both sides of its middle. In percent of its height, like everything here.
 */
export function spread(depths: number[], gap: number): number[] {
  const order = depths.map((depth, at) => ({ depth, at })).sort((a, b) => a.depth - b.depth);
  // Without their gaps the labels may stand at one place, but not pass each other: those that would share their middle.
  const crowds: { sum: number; count: number }[] = [];
  order.forEach(({ depth }, rank) => {
    let crowd = { sum: depth - rank * gap, count: 1 };
    for (let above = crowds.at(-1); above && above.sum / above.count > crowd.sum / crowd.count; above = crowds.at(-1)) {
      crowds.pop();
      crowd = { sum: crowd.sum + above.sum, count: crowd.count + above.count };
    }
    crowds.push(crowd);
  });
  const lowest = 100 - (depths.length - 1) * gap;
  const placed: number[] = [];
  let rank = 0;
  for (const { sum, count } of crowds) {
    const place = Math.max(0, Math.min(sum / count, lowest));
    for (let each = 0; each < count; each++, rank++) placed[order[rank]!.at] = place + rank * gap;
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
