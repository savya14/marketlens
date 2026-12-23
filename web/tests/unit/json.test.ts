import { describe, expect, it } from "vitest";

import { jsonLines } from "@/showcase/lib/json";

describe("jsonLines", () => {
  it("cuts each line into its pieces and loses nothing", () => {
    const value = {
      value: "215938000000",
      fiscal_year: 2026,
      derived: null,
      restated: false,
      note: 'with "quotes": and {marks}',
      list: [-1.5e3],
    };
    const lines = jsonLines(value);

    expect(lines.map((line) => line.map(({ text }) => text).join("")).join("\n")).toBe(
      JSON.stringify(value, null, 2),
    );
    expect(lines[1]).toEqual([
      { kind: "mark", text: "  " },
      { kind: "key", text: '"value"' },
      { kind: "mark", text: ": " },
      { kind: "text", text: '"215938000000"' },
      { kind: "mark", text: "," },
    ]);
    const kinds = lines.map((line) => line.find(({ kind }) => !["key", "mark"].includes(kind))?.kind);
    expect(kinds).toEqual([
      undefined,
      "text",
      "number",
      "word",
      "word",
      "text",
      undefined,
      "number",
      undefined,
      undefined,
    ]);
  });
});
