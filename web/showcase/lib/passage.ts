/** A line of a filing and what stands around it, word for word. */
export type Passage = {
  before: string[];
  /** The line; `figure` is the number in it that the page also shows. */
  line: { start: string; figure?: string; end: string };
  after: string[];
};

/** How many lines around it the lens can show at most. */
const AROUND = 4;

function passageAt(lines: string[], at: number, line: Passage["line"]): Passage {
  return {
    before: lines.slice(Math.max(0, at - AROUND), at),
    line,
    after: lines.slice(at + 1, at + 1 + AROUND),
  };
}

/** "215,938" in a table in millions is the stored value "215938000000". */
const isValue = (figure: string, value: string) =>
  `${figure.replaceAll(",", "")}000000` === value.replace(/\.0+$/, "");

/**
 * The row of a table that begins with `label` and whose first figure is `value`. A row with another figure
 * is not shown: the lens says that this is where a number comes from, and that must be true.
 */
export function rowWith(lines: string[], label: string, value: string): Passage | null {
  for (const [at, line] of lines.entries()) {
    if (!line.startsWith(`${label} `)) continue;
    const [, start = "", figure = "", end = ""] = /^([^\d]+)([\d,]+)(.*)$/.exec(line) ?? [];
    if (start.replace(/[\s$]+$/, "") === label && isValue(figure, value)) {
      return passageAt(lines, at, { start, figure, end });
    }
  }
  return null;
}

/**
 * A longer passage of the risk factors: the second group of them, from its title on. The lens has the first.
 */
export function riskGroup(lines: string[], length: number): string[] {
  const groups = lines.flatMap((line, at) =>
    /^Risks Related to /i.test(line) && isSentence(lines[at + 1] ?? "") ? at : [],
  );
  const start = groups[1] ?? groups[0] ?? 0;
  return lines.slice(start, start + length);
}

const isSentence = (line: string) => /^[A-Z].{20,240}\.$/.test(line);

/**
 * The first risk that a filing explains: a sentence of its own below a title such as "Risks Related to Our
 * Industry and Markets". The same words stand before it in the summary, there as a point of a list.
 */
export function firstRisk(lines: string[]): Passage | null {
  const at = lines.findIndex(
    (line, index) =>
      /^Risks Related to /i.test(lines[index - 1] ?? "") && isSentence(line) && line.length <= 160,
  );
  return at < 0 ? null : passageAt(lines, at, { start: lines[at] ?? "", end: "" });
}
