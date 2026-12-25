/**
 * Drawings in isometric projection, as paths for an SVG. A point has x, which goes down to the right, y, which
 * goes down to the left, and z, which goes up: every edge stands upright or at 30 degrees.
 */

const ACROSS = Math.sqrt(3) / 2;

export type Point = readonly [x: number, y: number, z?: number];

/** Where a point is on the screen. */
export const project = ([x, y, z = 0]: Point): [number, number] => [
  (x - y) * ACROSS,
  (x + y) / 2 - z,
];

/** One decimal is enough at this size, and keeps the page small. */
export const written = (point: Point) =>
  project(point)
    .map((value) => Math.round(value * 10) / 10)
    .join(" ");

export const line = (...points: Point[]) => `M${points.map(written).join("L")}`;

export const area = (...points: Point[]) => `${line(...points)}Z`;

/**
 * The same outline at many places: `outline` has its steps from corner to corner, and `placed` puts it
 * somewhere. The steps are the same text every time, which a compressed page needs only once.
 */
export const outline = (...steps: Point[]) => `l${steps.map(written).join("l")}z`;

export const placed = (outlined: string, ...places: Point[]) =>
  places.map((place) => `M${written(place)}${outlined}`).join("");

export type Block = { x?: number; y?: number; z?: number; w: number; d: number; h: number };

/** The three faces of a block that can be seen: its top, and the ones that look down to the left and to the right. */
export function facesOf({ x = 0, y = 0, z = 0, w, d, h }: Block) {
  const [right, front, top] = [x + w, y + d, z + h];
  return {
    top: area([x, y, top], [right, y, top], [right, front, top], [x, front, top]),
    left: area([x, front, top], [right, front, top], [right, front, z], [x, front, z]),
    right: area([right, front, top], [right, y, top], [right, y, z], [right, front, z]),
  };
}

/** The outline of a block: the six corners around everything of it that can be seen. */
export function silhouette({ x = 0, y = 0, z = 0, w, d, h }: Block): string {
  const [right, front, top] = [x + w, y + d, z + h];
  return area([x, y, top], [right, y, top], [right, y, z], [right, front, z], [x, front, z], [x, front, top]);
}

/** A way in the room as a CSS `translate` on the screen. */
export const shift = (way: Point): string =>
  project(way)
    .map((value) => `${Math.round(value * 10) / 10}px`)
    .join(" ");

/** The edges between the sheets of a stack, on the two sides that can be seen. */
export function sheetsOf({ x = 0, y = 0, z = 0, w, d, h }: Block, count: number): string {
  return Array.from({ length: Math.max(0, count - 1) }, (_, at) => {
    const level = z + (h * (at + 1)) / count;
    return line([x, y + d, level], [x + w, y + d, level], [x + w, y, level]);
  }).join("");
}

/**
 * The planes something flat can lie on, as the steps to its right and to its bottom. On the floor it is read
 * downhill or uphill.
 */
const PLANES = {
  downhill: [ACROSS, 0.5, -ACROSS, 0.5],
  uphill: [ACROSS, -0.5, ACROSS, 0.5],
  left: [ACROSS, 0.5, 0, 1],
  right: [ACROSS, -0.5, 0, 1],
};

/** A `transform` that lays text or a flat drawing on a plane, with its corner at a point. */
export function onPlane(plane: keyof typeof PLANES, at: Point): string {
  const numbers = [...PLANES[plane], ...project(at)];
  return `matrix(${numbers.map((value) => Math.round(value * 1000) / 1000).join(" ")})`;
}
