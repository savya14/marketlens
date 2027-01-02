import { SIDE, wantsStillness } from "@/lib/motion";

/*
 * The sidebar changes its width, and the page beside it gets another one. Both have their new layout at once, and then
 * everything moves from where it was seen to where it is, with `transform` and `opacity` only: the graphics chip does
 * that alone, so no frame waits for the page to be laid out or painted again, however large the page is.
 */

type Axis = { at: number; size: number };
type Box = { x: Axis; y: Axis };
type Point = { x: number; y: number };
type Look = {
  element: HTMLElement | SVGSVGElement;
  /** Words keep their shape. A surface has a ground, or a line at its edge, and stretches. A room is only space. */
  kind: "words" | "surface" | "room";
  box: Box;
  /** A row that has words of its own beside other things: they cannot be moved by themselves, so it keeps its shape. */
  isRow?: boolean;
  /** Where its words are: in a wider box they can stand somewhere else, and take another number of lines. */
  words?: Box;
  /** Which point of the words keeps its place in the line: 0 is their start, 1 their end. */
  holds: number;
  opacity: string;
  /** Such as "-90deg": what is turned would be moved in its own direction. */
  turn: string;
  parts: Look[];
};
/** A surface on its way from one box to another. What keeps its shape on it undoes the stretching for itself. */
type Surface = { from: Box; to: Box };

const boxOf = ({ left, top, width, height }: DOMRect): Box => ({
  x: { at: left, size: width },
  y: { at: top, size: height },
});
const middle = ({ at, size }: Axis) => at + size / 2;
const between = (from: number, to: number, way: number) => from + (to - from) * way;
const near = (a: number, b: number) => Math.abs(a - b) < 0.5;
const sameSize = (a: Box, b: Box) => near(a.x.size, b.x.size) && near(a.y.size, b.y.size);

let moves: Animation[] = [];
/** Everything is measured first and moved afterwards: in turns, the browser would work out its styles each time. */
let plans: [Element, Keyframe[], KeyframeAnimationOptions][] = [];

function wordsOf(element: Node): Box {
  if (element instanceof HTMLInputElement) return boxOf(element.getBoundingClientRect());
  const range = document.createRange();
  range.selectNodeContents(element);
  return boxOf(range.getBoundingClientRect());
}

/** Its children, and those of a child that has no box of its own. */
const partsOf = (element: Element): Element[] =>
  [...element.children].flatMap((each) => (getComputedStyle(each).display === "contents" ? partsOf(each) : [each]));

/** What is this far below the window can come into it when a row of cards closes up. */
const SOON = 240;

/** An element with all that is in it, as far as it is in the window or can come into it. */
function lookAt(element: Element, moving: Set<Element | null>): Look | undefined {
  if (!(element instanceof HTMLElement || element instanceof SVGSVGElement)) return;
  const rect = element.getBoundingClientRect();
  if (rect.width + rect.height === 0 || rect.bottom < 0 || rect.top > window.innerHeight + SOON) return;
  const style = getComputedStyle(element);
  const { display, opacity, position, rotate, scale, visibility } = style;
  if (display === "inline" || position === "fixed" || visibility === "hidden") return;
  if (scale !== "none" || (style.transform !== "none" && !moving.has(element))) return;
  // A script gives a canvas the size of its box, but later: it stretches with what it stands on.
  if (element.tagName === "CANVAS") return;

  const isPicture = /^(svg|img)$/i.test(element.tagName);
  const isFilled = !/^(transparent|rgba\(.*, 0\))$/.test(style.backgroundColor);
  const hasSurface =
    isPicture ||
    element.tagName === "TABLE" ||
    isFilled ||
    style.boxShadow !== "none" ||
    [style.borderTopWidth, style.borderRightWidth, style.borderBottomWidth, style.borderLeftWidth].some(
      (width) => parseFloat(width) > 0,
    );
  const look: Look = {
    element,
    kind: hasSurface ? "surface" : "room",
    box: boxOf(rect),
    opacity,
    holds: 0,
    turn: rotate,
    parts: [],
  };
  if (isPicture) return look;
  // The box of a field lies behind it.
  if (element.tagName === "INPUT" && !isFilled) return { ...look, kind: "words", words: look.box };
  const own = [...element.childNodes].find((each) => each instanceof Text && each.data.trim() !== "");
  if (own && /flex|grid/.test(display) && !hasSurface) Object.assign(look, { isRow: true, words: wordsOf(own) });
  const inside = [...element.children].map((each) => [each, getComputedStyle(each)] as const);
  const hasWords =
    !/flex|grid/.test(display) && (own !== undefined || inside.some(([, { display }]) => display === "inline"));
  const isCell = /^T[DH]$/.test(element.tagName);
  const isLine =
    hasWords && inside.every(([, { display, position }]) => /^(inline|none)/.test(display) || position === "absolute");
  if (isCell ? hasWords : isLine && !hasSurface) {
    const holds = { center: 0.5, right: 1, end: 1 }[style.textAlign] ?? 0;
    return { ...look, kind: "words", words: wordsOf(element), holds };
  }
  look.parts = partsOf(element)
    .map((each) => lookAt(each, moving))
    .filter((each) => each !== undefined);
  return look;
}

const STEPS = 16;
let ways: number[] | undefined;
/** How far it has come after each of the steps, which take the same time. */
function waysOf(): number[] {
  const probe = new Animation(new KeyframeEffect(null, null, { ...SIDE, fill: "both" }));
  return Array.from({ length: STEPS + 1 }, (_, at) => {
    probe.currentTime = (at / STEPS) * SIDE.duration;
    return probe.effect?.getComputedTiming().progress ?? at / STEPS;
  });
}

/** `along` says for one axis how far it is pushed and stretched when it has come this far. */
function plan(
  { element, turn }: Look,
  along: (axis: "x" | "y", way: number) => { shift: number; scale: number },
): void {
  const frames = (ways ??= waysOf()).map((way) => {
    const [x, y] = [along("x", way), along("y", way)];
    const transform = `translate(${x.shift}px, ${y.shift}px) scale(${x.scale}, ${y.scale})`;
    return { transform: turn === "none" ? transform : `rotate(calc(-1 * ${turn})) ${transform} rotate(${turn})` };
  });
  plans.push([element, frames, { duration: SIDE.duration }]);
}

/** How `on` is pushed and stretched on this axis when it has come this far. */
const carried = ({ from, to }: Surface, axis: "x" | "y", way: number) => ({
  center: between(middle(from[axis]), middle(to[axis]), way),
  own: middle(to[axis]),
  scale: between(from[axis].size, to[axis].size, way) / to[axis].size,
});

const stretch = (look: Look, surface: Surface, on: Surface | undefined) =>
  plan(look, (axis, way) => {
    const { center, own, scale } = carried(surface, axis, way);
    if (!on) return { shift: center - own, scale };
    const below = carried(on, axis, way);
    return { shift: (center - below.center) / below.scale + below.own - own, scale: scale / below.scale };
  });

/** Whether `on` takes what is on it to the right place by itself. */
const isCarried = ({ from, to }: Surface, on: Surface) =>
  (["x", "y"] as const).every((axis) => {
    const { center, own, scale } = carried(on, axis, 0);
    const start = center + (to[axis].at - own) * scale;
    return Math.abs(start - from[axis].at) < 1 && Math.abs(to[axis].size * scale - from[axis].size) < 2;
  });

const slide = (element: Element, x: number, y: number) =>
  plans.push([element, [{ transform: `translate(${x}px, ${y}px)` }, { transform: "none" }], SIDE]);

/** `start` and `end` are the place of one point of it, and `box` is the element itself. */
const keepShape = (look: Look, start: Point, end: Point, box: Box, on: Surface) =>
  plan(look, (axis, way) => {
    const below = carried(on, axis, way);
    const own = middle(box[axis]);
    const seen = between(start[axis], end[axis], way);
    return {
      shift: (seen - below.center) / below.scale + below.own - own - (end[axis] - own) / below.scale,
      scale: 1 / below.scale,
    };
  });

/**
 * From one part of the time to another. Everything ends in the same moment: whenever something ends before the rest,
 * the browser goes through the whole page again.
 */
const fade = (element: Element, from: string, to: string, start: number, end: number) =>
  plans.push([
    element,
    [{ opacity: from }, { opacity: from, offset: start }, { opacity: to, offset: end }, { opacity: to }],
    { duration: SIDE.duration },
  ]);

function planPage(look: Look, on?: Surface): void {
  const { element, kind, box: from, isRow, words, holds, opacity, parts } = look;
  const to = boxOf(element.getBoundingClientRect());
  if (to.x.size === 0 || to.y.size === 0) return;
  if (kind === "words" || sameSize(from, to)) {
    const [before, after] = words ? [words, wordsOf(element)] : [from, to];
    const point = ({ x, y }: Box) => ({ x: x.at + holds * x.size, y: y.at });
    const [start, end] = [point(before), point(after)];
    if (on) keepShape(look, start, end, to, on);
    else if (!near(start.x, end.x) || !near(start.y, end.y)) slide(element, start.x - end.x, start.y - end.y);
    // Its lines break somewhere else.
    if (words && Math.abs(before.y.size - after.y.size) > 2) fade(element, "0", opacity, 0, 0.6);
    return;
  }
  let surface = on;
  if (isRow && words) {
    const own = [...element.childNodes].find((each) => each instanceof Text && each.data.trim() !== "");
    const now = own ? wordsOf(own) : words;
    const place = (axis: "x" | "y") => ({ at: words[axis].at - now[axis].at + to[axis].at, size: to[axis].size });
    surface = { from: { x: place("x"), y: place("y") }, to };
    stretch(look, surface, on);
  } else if (kind === "surface" && !(on && isCarried({ from, to }, on))) {
    surface = { from, to };
    stretch(look, surface, on);
  }
  for (const part of parts) planPage(part, surface);
}

/** What goes up or down in the sidebar when its rows close up, and the two buttons that change their place. */
const PARTS = ".side-top > *, .side-search > *, .side-title, nav li";

/** `change` gives `side` another width. On its way already, it turns back from what is seen. */
export function glideBeside(side: HTMLElement, change: () => void): void {
  const page = side.nextElementSibling;
  if (wantsStillness() || !page) return change();

  const before = lookAt(page, new Set(moves.map(({ effect }) => (effect as KeyframeEffect).target)));
  const edge = side.getBoundingClientRect().right;
  const parts = [...side.querySelectorAll(PARTS)].map((part) => [part, boxOf(part.getBoundingClientRect())] as const);
  const words = [...side.querySelectorAll(".side-word")].map((word) => [word, getComputedStyle(word).opacity] as const);

  for (const each of moves) each.cancel();
  plans = [];
  delete side.dataset.moves;
  change();
  const end = side.getBoundingClientRect().right;
  if (before) planPage(before);

  // The sidebar is whole while it moves, and pushed out of the window as far as its edge has to go. What is in it is
  // pushed back, so it stays where it is and the edge wipes over it. The ground of the chosen row ends in the same way.
  side.dataset.moves = "";
  const whole = side.offsetWidth;
  const push = (element: Element, sign: 1 | -1) =>
    plans.push([
      element,
      [edge, end].map((right) => ({ transform: `translateX(${sign * (right - whole)}px)` })),
      { ...SIDE, fill: "forwards" },
    ]);
  const chosen = side.querySelector("nav [aria-current]");
  for (const pushed of [side, chosen]) {
    if (!pushed) continue;
    push(pushed, 1);
    for (const inside of pushed.children) if (inside.hasChildNodes()) push(inside, -1);
  }
  for (const [part, box] of parts) {
    const now = boxOf(part.getBoundingClientRect());
    const [x, y] = [box.x.at - now.x.at, middle(box.y) - middle(now.y)];
    if (now.x.size > 0 && !(near(x, 0) && near(y, 0))) slide(part, x, y);
  }
  for (const [word, opacity] of words)
    if (end < edge) fade(word, opacity, "0", 0, 0.6);
    else fade(word, opacity, "1", 0.1, 0.75);

  // What has no box cannot move on the graphics chip, and one such thing would keep the page busy in every frame.
  const moved = plans.filter(
    ([element]) => element.getClientRects().length > 0 && getComputedStyle(element).display !== "inline",
  );
  const mine = moved.map(([element, frames, timing]) => element.animate(frames, timing));
  moves = mine;
  plans = [];
  void Promise.all(mine.map(({ finished }) => finished)).then(
    () => {
      delete side.dataset.moves;
      for (const each of mine) each.cancel();
      if (moves === mine) moves = [];
    },
    () => {}, // it turned back on its way
  );
}
