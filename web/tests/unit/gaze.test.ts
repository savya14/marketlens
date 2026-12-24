import { describe, expect, it } from "vitest";

import { gazeAt } from "@/showcase/lib/gaze";

describe("gazeAt", () => {
  const eyes = { x: 500, y: 300 };

  it("looks straight ahead at what lies on the eyes", () => {
    expect(gazeAt(eyes, eyes)).toEqual({ x: 0, y: 0 });
  });

  it("looks to the side on which something is", () => {
    const left = gazeAt(eyes, { x: 100, y: 300 });
    const below = gazeAt(eyes, { x: 500, y: 700 });
    expect(left.x).toBeLessThan(-0.7);
    expect(left.y).toBeCloseTo(0);
    expect(below.y).toBeGreaterThan(0.7);
    expect(below.x).toBeCloseTo(0);
  });

  it("turns further for what is further away, and never out of the eye", () => {
    const turns = [20, 140, 500, 100_000].map((far) => gazeAt(eyes, { x: 500 + far, y: 300 }).x);
    expect(turns).toEqual([...turns].sort((a, b) => a - b));
    expect(turns[1]).toBe(0.5);
    const corner = gazeAt(eyes, { x: 100_000, y: 100_000 });
    expect(Math.hypot(corner.x, corner.y)).toBeLessThan(1);
  });
});
