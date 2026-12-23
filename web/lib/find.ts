/** Where a match is: which paragraph, and from which to which UTF-16 unit of it. */
export type Match = { paragraph: number; start: number; end: number };

/** One letter is in a filing thousands of times. */
export const SHORTEST_QUERY = 2;
/** More than anybody steps through, and as many as a browser marks without a pause. */
export const MOST_MATCHES = 1_000;

/**
 * The text as a keyboard would write it: straight quotes, plain spaces and hyphens, small letters. Each
 * sign stays one sign, so a place in the result is the same place in the text.
 */
function plain(text: string): string {
  const signs = text
    .replace(/[‘’‛′]/g, "'")
    .replace(/[“”‟″]/g, '"')
    .replace(/[\u00a0\u2002-\u200a\u202f]/g, " ")
    .replace(/[\u2010-\u2015\u2212]/g, "-")
    .replace(/İ/g, "i"); // the one letter that is two units when it is small
  return signs.toLowerCase();
}

/** Every place where the words stand, from the first paragraph to the last. */
export function findAll(paragraphs: string[], query: string): Match[] {
  const wanted = plain(query.trim());
  const matches: Match[] = [];
  if (wanted.length < SHORTEST_QUERY) return matches;
  for (const [paragraph, text] of paragraphs.entries()) {
    const searched = plain(text);
    for (let start = searched.indexOf(wanted); start !== -1; ) {
      const end = start + wanted.length;
      matches.push({ paragraph, start, end });
      if (matches.length === MOST_MATCHES) return matches;
      start = searched.indexOf(wanted, end);
    }
  }
  return matches;
}

/** The first match in a paragraph or after it; the first of all when there is none. */
export function matchFrom(matches: Match[], paragraph: number): number {
  return Math.max(
    0,
    matches.findIndex((match) => match.paragraph >= paragraph),
  );
}
