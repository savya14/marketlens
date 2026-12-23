import { describe, expect, it } from "vitest";

import { GAPS, isNear } from "@/showcase/lib/gaps";

describe("the known mistakes", () => {
  it("each mark what is wrong and name the filing", () => {
    expect(GAPS).toHaveLength(4);
    for (const { evidence, source } of GAPS) {
      expect(evidence.lines.some(({ wrong }) => wrong)).toBe(true);
      expect(source.href).toMatch(/^https:\/\/www\.sec\.gov\/Archives\/edgar\/data\/\d+\/\d{18}\//);
    }
  });

  it("show the lines around the first one on a phone", () => {
    const line = { mark: "", text: "a line" };
    const lines = [line, line, { ...line, wrong: "this" }, line, line, line, line, line];

    expect(lines.map((_, at) => isNear(lines, at))).toEqual([
      false,
      true,
      true,
      true,
      true,
      true,
      true,
      false,
    ]);
  });
});
