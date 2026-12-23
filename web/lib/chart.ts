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

/** The steps a reader can count in. */
const STEPS = [1, 2, 2.5, 5, 10];

/** The scale up to the next round numbers, and the lines to draw: about `lines` of them. */
export function roundScale(values: Value[], lines = 4): Scale & { ticks: number[] } {
  const { low, high } = scaleOf(values);
  const rough = (high - low) / lines;
  const power = 10 ** Math.floor(Math.log10(rough));
  const step = power * (STEPS.find((each) => each * power >= rough * 0.999) ?? 10);
  const from = Math.floor(low / step);
  const to = Math.ceil(high / step);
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
