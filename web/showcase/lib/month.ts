/** A month as a calendar in the US has it: weeks from Sunday to Saturday. */
export type Month = {
  /** "December 2026" */
  name: string;
  days: { day: number; column: number; row: number }[];
  weeks: number;
};

/** The month of a day such as "2026-12-23". */
export function monthOf(date: string): Month {
  const [year = 0, month = 1] = date.split("-").map(Number);
  // The first day, and the last one: the day before the first of the next month.
  const first = new Date(Date.UTC(year, month - 1, 1));
  const count = new Date(Date.UTC(year, month, 0)).getUTCDate();
  const before = first.getUTCDay();
  const days = Array.from({ length: count }, (_, at) => ({
    day: at + 1,
    column: (before + at) % 7,
    row: Math.floor((before + at) / 7),
  }));
  return {
    name: first.toLocaleDateString("en-US", { month: "long", year: "numeric", timeZone: "UTC" }),
    days,
    weeks: Math.ceil((before + count) / 7),
  };
}
