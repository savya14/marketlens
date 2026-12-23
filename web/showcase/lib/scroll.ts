/**
 * What follows the scroll. The formulas take how far the page has gone, in pixels, and give a number that
 * CSS draws with. They follow directly: no smoothing, no delay. lib/follow.ts calls them.
 */

export const clamp = (low: number, value: number, high: number) =>
  Math.min(Math.max(value, low), high);

/** How far the page has gone through the room of a part that stands still: one pixel for one pixel. */
export const goneThrough = (y: number, top: number, room: number) =>
  clamp(0, y - top, Math.max(0, room));

/**
 * The front of the drawing in the pipeline, in the track's own pixels. It starts a quarter of the window in
 * and is at the right edge of the window when the track has reached its end.
 */
export function revealAt(gone: number, room: number, view: number): number {
  const part = room > 0 ? gone / room : 1;
  return gone + view * (0.25 + 0.75 * part);
}

/**
 * How far the two sentences have come: 0 when the top of their section is still 35% of a window below the
 * top edge, 1 when a quarter of a window is left before it moves on.
 */
export function sentencesAt(y: number, top: number, room: number, view: number): number {
  const start = top - 0.35 * view;
  const end = top + room - 0.25 * view;
  return end > start ? clamp(0, (y - start) / (end - start), 1) : 1;
}

/** How bright a sentence is: the first one lights up in the first half, the second in the second. */
export const sentenceOpacity = (progress: number, sentence: number) =>
  clamp(0.15, (progress * 2 - sentence) * 2, 1);
