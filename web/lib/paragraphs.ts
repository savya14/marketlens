import type { Schemas } from "@/lib/api/client";

export type TextWindow = Pick<Schemas["SectionWindow"], "text" | "paragraph_starts">;

const SURROGATE = /[\uD800-\uDFFF]/;

/** One window cut at its line starts. The first piece belongs to the line before if there is no 0. */
function pieces({ text, paragraph_starts }: TextWindow): string[] {
  const starts = paragraph_starts ?? [];
  // The API counts characters and JavaScript counts UTF-16 units: an emoji is one and two.
  const characters = SURROGATE.test(text) ? Array.from(text) : null;
  const slice = (from: number, to?: number) =>
    characters ? characters.slice(from, to).join("") : text.slice(from, to);
  const cuts = starts[0] === 0 ? starts : [0, ...starts];
  return cuts.map((start, index) => slice(start, cuts[index + 1]));
}

/**
 * The paragraphs of consecutive windows of a section. A window can end in the middle of a line; the
 * next one then starts without a 0, and its first piece completes that line.
 */
export function paragraphsOf(windows: TextWindow[]): string[] {
  const paragraphs: string[] = [];
  for (const window of windows) {
    if (window.text === "") continue;
    const [first = "", ...rest] = pieces(window);
    if (window.paragraph_starts?.[0] === 0 || paragraphs.length === 0) paragraphs.push(first);
    else paragraphs[paragraphs.length - 1] += first;
    paragraphs.push(...rest);
  }
  return paragraphs;
}
