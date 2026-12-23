const isSentence = (line: string) => /^[A-Z].{20,240}\.$/.test(line);

/** A longer passage of the risk factors: the second group of them, from its title on. */
export function riskGroup(lines: string[], length: number): string[] {
  const groups = lines.flatMap((line, at) =>
    /^Risks Related to /i.test(line) && isSentence(lines[at + 1] ?? "") ? at : [],
  );
  const start = groups[1] ?? groups[0] ?? 0;
  return lines.slice(start, start + length);
}
