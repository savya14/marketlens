/** A table of numbers as text that a spreadsheet can take: first the values, then where each is from. */
export type TsvRow = {
  label: string;
  unit: string;
  /** Null where the company has no value. */
  cells: ({ value: string; url: string } | null)[];
};

export function toTsv(periods: string[], rows: TsvRow[]): string {
  const block = (corner: string, read: (cell: { value: string; url: string }) => string) => [
    [corner, "Unit", ...periods],
    ...rows.map(({ label, unit, cells }) => [
      label,
      unit,
      ...cells.map((cell) => (cell === null ? "" : read(cell))),
    ]),
  ];
  const lines = [
    ...block("Metric", ({ value }) => value),
    [],
    ...block("Source on sec.gov", ({ url }) => url),
  ];
  return lines.map((cells) => cells.join("\t")).join("\n");
}
