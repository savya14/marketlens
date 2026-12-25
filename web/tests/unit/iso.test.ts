import { describe, expect, it } from "vitest";

import { area, facesOf, line, onPlane, outline, placed, project, sheetsOf, shift, silhouette } from "@/showcase/lib/iso";

describe("the isometric projection", () => {
  it("sends x down to the right, y down to the left and z up, at 30 degrees", () => {
    const [right, down] = project([100, 0]);
    expect(right).toBeCloseTo(86.6, 1);
    expect(down / right).toBeCloseTo(Math.tan(Math.PI / 6));
    expect(project([0, 100])).toEqual([-right, down]);
    expect(project([0, 0, 10])).toEqual([0, -10]);
  });

  it("keeps the lengths of the three directions equal", () => {
    const long = (point: [number, number]) => Math.hypot(...point);
    expect(long(project([7, 0]))).toBeCloseTo(7);
    expect(long(project([0, 7]))).toBeCloseTo(7);
    expect(long(project([0, 0, 7]))).toBeCloseTo(7);
  });
});

describe("the paths", () => {
  it("are lines and closed areas with one decimal", () => {
    expect(line([0, 0], [10, 0])).toBe("M0 0L8.7 5");
    expect(area([0, 0], [10, 0], [10, 10])).toBe("M0 0L8.7 5L0 10Z");
  });

  it("repeat an outline at other places with the same words", () => {
    const cell = outline([10, 0], [0, 10], [-10, 0]);
    expect(cell).toBe("l8.7 5l-8.7 5l-8.7 -5z");
    expect(placed(cell, [0, 0], [0, 0, 20])).toBe(`M0 0${cell}M0 -20${cell}`);
    expect(placed(cell)).toBe("");
  });

  it("give a block the three faces that can be seen, which share the corner in front", () => {
    const { top, left, right } = facesOf({ w: 10, d: 10, h: 4 });
    expect(top).toBe("M0 -4L8.7 1L0 6L-8.7 1Z");
    expect(left).toBe("M-8.7 1L0 6L0 10L-8.7 5Z");
    expect(right).toBe("M0 6L8.7 1L8.7 5L0 10Z");
  });

  it("give a stack one edge less than it has sheets", () => {
    const block = { w: 10, d: 10, h: 4 };
    expect(sheetsOf(block, 4).split("M")).toHaveLength(4);
    expect(sheetsOf(block, 2)).toBe("M-8.7 3L0 8L8.7 3");
    expect(sheetsOf(block, 1)).toBe("");
  });
});

describe("what moves", () => {
  it("goes along an edge of the room, as a drawer does, and straight up or down", () => {
    expect(shift([10, 0])).toBe("8.7px 5px");
    expect(shift([0, -10])).toBe("8.7px -5px");
    expect(shift([0, 0, -10])).toBe("0px 10px");
  });

  it("is hidden outside of its block: the outline goes around the three faces", () => {
    expect(silhouette({ w: 10, d: 10, h: 4 })).toBe("M0 -4L8.7 1L8.7 5L0 10L-8.7 5L-8.7 1Z");
  });
});

describe("onPlane", () => {
  it("lays something flat on the floor or on a side", () => {
    expect(onPlane("downhill", [0, 0])).toBe("matrix(0.866 0.5 -0.866 0.5 0 0)");
    expect(onPlane("right", [10, 10, 3])).toBe("matrix(0.866 -0.5 0 1 0 7)");
  });
});
