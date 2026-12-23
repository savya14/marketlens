import type { Match } from "@/lib/find";

/** The names that globals.css gives a colour to: all matches, and the one the reader is at. */
const ALL = "found";
const HERE = "found-here";
/** Room for the bar and the row of tools above the text, and some air below it. */
const TOP = 150;
const BOTTOM = 80;

/** A stretch of a paragraph. A bullet is an element of its own, so the text can be in two nodes. */
function rangeOf(text: HTMLElement, { paragraph, start, end }: Match): Range | null {
  const element = text.children[paragraph];
  if (!element) return null;
  const range = new Range();
  const nodes = document.createTreeWalker(element, NodeFilter.SHOW_TEXT);
  let before = 0;
  for (let node = nodes.nextNode(); node; node = nodes.nextNode()) {
    const { length } = node as Text;
    if (start >= before && start < before + length) range.setStart(node, start - before);
    if (end > before && end <= before + length) {
      range.setEnd(node, end - before);
      return range;
    }
    before += length;
  }
  return null;
}

/**
 * Marks the matches without touching the text's elements (CSS Custom Highlight API). A browser without
 * it still counts and scrolls, and selects the match the reader is at.
 */
export function markMatches(text: HTMLElement, matches: Match[], at: number): void {
  if (!("highlights" in CSS)) return;
  const ranges = matches.flatMap((match) => rangeOf(text, match) ?? []);
  const here = ranges[at];
  CSS.highlights.set(ALL, new Highlight(...ranges));
  CSS.highlights.set(HERE, new Highlight(...(here ? [here] : [])));
}

export function clearMarks(): void {
  if (!("highlights" in CSS)) return;
  CSS.highlights.delete(ALL);
  CSS.highlights.delete(HERE);
}

/** Brings a match into view, and moves nothing when it is there already. */
export function showMatch(text: HTMLElement, match: Match | undefined): void {
  const range = match && rangeOf(text, match);
  if (!range) return;
  // The keyboard of a phone covers a part of the window.
  const height = window.visualViewport?.height ?? window.innerHeight;
  const { top, bottom } = range.getBoundingClientRect();
  if (top < TOP || bottom > height - BOTTOM) {
    window.scrollBy({ top: top - Math.max(TOP, height * 0.35), behavior: "instant" });
  }
  if (!("highlights" in CSS)) {
    getSelection()?.removeAllRanges();
    getSelection()?.addRange(range);
  }
}

/** The first paragraph that is not above the window, which is where a search begins. */
export function paragraphInView(text: HTMLElement): number {
  const paragraphs = [...text.children];
  return Math.max(
    0,
    paragraphs.findIndex((paragraph) => paragraph.getBoundingClientRect().bottom > TOP),
  );
}
