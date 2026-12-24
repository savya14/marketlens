import { describe, expect, it } from "vitest";

import { LIFTED, shadeOf } from "@/lib/dither";
import { barsTake, drawBars, drawRing, filled, follow, type Moment, partAt, polar, RING_TAKES, risen } from "@/lib/dots";

const rest: Moment = { time: 10_000, lit: [0, 0], busy: 0 };

/** What a drawing sets on a field of this size, by its place. */
function squares(draw: ReturnType<typeof drawBars>, width: number, height: number, moment: Moment) {
  const set = new Map<string, { colour: number; strength: number }>();
  draw((x, y, colour, strength) => set.set(`${x} ${y}`, { colour, strength }), { width, height }, moment);
  return set;
}
const highest = (set: Map<string, unknown>, height: number, from: number, to: number) =>
  Math.max(0, ...[...set.keys()].map((key) => key.split(" ").map(Number) as [number, number]).filter(([x]) => x >= from && x < to).map(([, y]) => height - y));

describe("the motion of the charts of small squares", () => {
  it("lets one bar rise after the other", () => {
    expect([risen(0, 0), risen(400, 0), risen(100, 1), risen(500, 1)]).toEqual([0, 1, 0, 1]);
    expect(risen(50, 0)).toBeGreaterThan(0.3); // quick at the start
    expect(barsTake(6)).toBe(900);
  });

  it("fills the ring slowly at both ends", () => {
    expect([filled(0), filled(RING_TAKES / 2), filled(RING_TAKES), filled(9999)]).toEqual([0, 0.5, 1, 1]);
    expect(filled(90)).toBeLessThan(0.01);
    expect(filled(810)).toBeGreaterThan(0.99);
  });

  it("follows the pointer the same way for every frame rate, and arrives", () => {
    expect(follow(follow(0, 1, 16), 1, 16)).toBeCloseTo(follow(0, 1, 32), 10);
    let now = 0;
    for (let frame = 0; frame < 60; frame++) now = follow(now, 1, 16);
    expect(now).toBe(1);
  });
});

describe("the squares of the bars", () => {
  const draw = drawBars([1, 0.5]);

  it("stand on the lower edge, as high as their shares, and grow there", () => {
    const end = squares(draw, 100, 40, rest);
    expect([highest(end, 40, 0, 50), highest(end, 40, 50, 100)]).toEqual([40, 20]);
    const start = squares(draw, 100, 40, { ...rest, time: 0 });
    expect([highest(start, 40, 0, 50), highest(start, 40, 50, 100)]).toEqual([1, 1]);
  });

  it("light the bar that is pointed at, and dim the other", () => {
    const strength = (moment: Moment, x: number) => squares(draw, 100, 40, moment).get(`${x} 30`)!.strength;
    const on: Moment = { ...rest, lit: [1, 0], busy: 1 };
    expect(strength(on, 25)).toBeGreaterThan(strength(rest, 25));
    expect(strength(on, 75)).toBeLessThan(strength(rest, 75));
  });
});

describe("the squares of the ring", () => {
  const draw = drawRing([3, 1], 20, 10);

  it("go clockwise from the top: the last part lies left of the middle, above", () => {
    const set = squares(draw, 46, 46, rest);
    const small = [...set].filter(([, { colour }]) => colour === 1).map(([key]) => key.split(" ").map(Number));
    expect(small.every(([x, y]) => x! < 23 && y! < 23)).toBe(true);
    expect(small.length / set.size).toBeCloseTo(0.25, 1);
  });

  it("come out where they are pointed at", () => {
    const right = (moment: Moment) => Math.max(...[...squares(draw, 46, 46, moment).keys()].map((key) => Number(key.split(" ")[0])));
    expect(right({ ...rest, lit: [1, 0], busy: 1 }) - right(rest)).toBe(LIFTED);
  });

  it("are found again by the pointer", () => {
    expect([polar(0, -5).turn, polar(5, 0).turn, polar(0, 5).turn, polar(-5, 0).turn]).toEqual([0, 0.25, 0.5, 0.75]);
    expect([0, 0.74, 0.76, 1].map((turn) => partAt(turn, [0.75, 1]))).toEqual([0, 0, 1, 1]);
  });
});

it("is stronger towards the full end, and never more than whole", () => {
  expect(shadeOf(0, 0, 1)).toBe(1);
  expect(shadeOf(0, 0, 1, 1)).toBe(1);
  expect(shadeOf(3, 0, 0)).toBeCloseTo(0.12, 5);
});
