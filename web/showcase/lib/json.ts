export type Token = { kind: "key" | "text" | "number" | "word" | "mark"; text: string };

/** The pieces of a line of JSON: a key, a text, a number, a word such as "null", and what stands between them. */
const PIECES =
  /(?<key>"(?:[^"\\]|\\.)*")(?=\s*:)|(?<text>"(?:[^"\\]|\\.)*")|(?<number>-?\d[\d.eE+-]*)|(?<word>true|false|null)|(?<mark>[\s{}[\]:,]+)/g;

/** A value as lines of JSON, each cut into its pieces, so that a page can colour them. */
export function jsonLines(value: unknown): Token[][] {
  return JSON.stringify(value, null, 2)
    .split("\n")
    .map((line) =>
      [...line.matchAll(PIECES)].map(({ groups = {}, 0: text }) => {
        const [kind = "mark"] = Object.keys(groups).filter((name) => groups[name] !== undefined);
        return { kind: kind as Token["kind"], text };
      }),
    );
}
