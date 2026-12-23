/** What a line of a filing looks like. It decides the type it is set in; its words never change. */
export type Line = "text" | "title" | "bullet" | "aside";

const BULLET = /^[•●▪◦‣]/;
/** What a page of the printed form has at its foot or head: its number, and a link to the contents. */
const ASIDE = /^(\d{1,3}|table of contents)$/i;
/** Table rows have digits, and a line that goes on ends with a sign for it. */
const TITLE = /^[A-Z“"][^\d$%|]*[^\d$%|.;:,•—–-]$/;
const LONGEST_TITLE = 90;
/** A title is followed by a sentence, at the latest after a second and a third title. */
const TITLES_IN_A_ROW = 3;

const isProse = (line: string) => BULLET.test(line) || (line.length > 60 && /[.:;”"]$/.test(line));

/**
 * The stored text has no marks for headings, so they are recognised by their look: a short line without
 * digits and without a full stop, with a sentence after it. The labels of a table have no sentence after
 * them. This is a guess, so it only changes the weight of the type and says nothing to a screen reader.
 */
export function linesOf(paragraphs: string[]): Line[] {
  const lines = paragraphs.map((paragraph) => paragraph.trim());
  const isTitle = (line: string) =>
    line.length <= LONGEST_TITLE && TITLE.test(line) && !ASIDE.test(line);
  return lines.map((line, at) => {
    if (BULLET.test(line)) return "bullet";
    if (ASIDE.test(line)) return "aside";
    if (!isTitle(line)) return "text";
    const after = lines.slice(at + 1, at + 1 + TITLES_IN_A_ROW).find((next) => !isTitle(next));
    return after !== undefined && isProse(after) ? "title" : "text";
  });
}
