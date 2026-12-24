/** Where the reader of the first screen looks (components/reader.tsx): from -1 to 1 to the right and down. */
export type Gaze = { x: number; y: number };

/** At this distance in pixels the eyes have turned half of their way. */
const HALF = 140;

/**
 * The look from one point to another. What is near turns the eyes a little and what is far turns them all the way,
 * so they glide over something close instead of jumping from one side to the other.
 */
export function gazeAt(from: { x: number; y: number }, to: { x: number; y: number }): Gaze {
  const [x, y] = [to.x - from.x, to.y - from.y];
  const far = Math.hypot(x, y);
  return { x: x / (far + HALF), y: y / (far + HALF) };
}
