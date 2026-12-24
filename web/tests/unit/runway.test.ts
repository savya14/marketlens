import { readFileSync } from "node:fs";

import { describe, expect, it } from "vitest";

import { SPEED } from "@/showcase/lib/measured";
import { meant, pagesAt } from "@/showcase/lib/runway";

const { stops, target, milliseconds } = SPEED;

describe("a pointer on the track", () => {
  it("means a measured time when it is near one, and else a whole millisecond", () => {
    expect(meant(24.6, stops, target)).toBe(22);
    expect(meant(38, stops, target)).toBe(41);
    expect(meant(100.4, stops, target)).toBe(100);
  });

  it("never leaves the track", () => {
    expect(meant(-30, stops, target)).toBe(0);
    expect(meant(260, stops, target)).toBe(target);
  });
});

describe("how many pages were there", () => {
  it("is exact at a measured time, and only a lower bound after it", () => {
    expect(pagesAt(22, stops, target)).toBe("95 of 100 pages");
    expect(pagesAt(30, stops, target)).toBe("at least 95 of 100");
    expect(pagesAt(199, stops, target)).toBe("at least 99 of 100");
  });

  it("is less than half before the first one, and the target is named", () => {
    expect(pagesAt(0, stops, target)).toBe("under 50 of 100");
    expect(pagesAt(target, stops, target)).toBe("the target");
  });

  it("is what the load test wrote down", () => {
    const row = /\| Pages, 50 a second \| (\d+), \*\*(\d+)\*\*, (\d+) ms/.exec(readFileSync("../docs/specs/launch.md", "utf8"));
    expect(row?.slice(1).map(Number)).toEqual(stops.map(([time]) => time));
    expect(milliseconds).toBe(22);
  });
});
