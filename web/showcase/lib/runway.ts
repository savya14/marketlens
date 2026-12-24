/** How many of a hundred pages had answered after so many milliseconds. */
export type Stop = readonly [time: number, pages: number];

/** So near to a measured time, in milliseconds, the pointer means that one. */
const NEAR = 3;

/**
 * What the pointer means at a time: a whole millisecond between the start and the target. Near a measured time it is
 * that one.
 */
export function meant(time: number, stops: readonly Stop[], target: number): number {
  const near = stops.find(([at]) => Math.abs(at - time) <= NEAR)?.[0];
  return near ?? Math.round(Math.min(Math.max(time, 0), target));
}

/** How many pages were there at a time. Between two measured times only the last one is known for sure. */
export function pagesAt(time: number, stops: readonly Stop[], target: number): string {
  if (time >= target) return "the target";
  const last = stops.findLast(([at]) => at <= time);
  if (!last) return `under ${stops[0]?.[1] ?? 100} of 100`;
  return last[0] === time ? `${last[1]} of 100 pages` : `at least ${last[1]} of 100`;
}
