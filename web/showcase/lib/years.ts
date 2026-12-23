const DAY = 86_400_000;
const startOf = (year: number) => Date.UTC(year, 0, 1);

/** The calendar years that a period touches, where it begins and ends on them in percent, and its main one. */
export function yearsOf(start: string, end: string) {
  const [from, to] = [Date.parse(start), Date.parse(end) + DAY]; // the last day counts to its end
  const [first, last] = [new Date(from).getUTCFullYear(), new Date(to - DAY).getUTCFullYear()];
  const years = Array.from({ length: last - first + 1 }, (_, at) => first + at);
  /** Every year is as wide as the others, also a leap year. */
  const place = (moment: number) => {
    const year = Math.min(new Date(moment).getUTCFullYear(), last);
    const share = (moment - startOf(year)) / (startOf(year + 1) - startOf(year));
    return Math.round(((year - first + share) / years.length) * 1_000) / 10;
  };
  /** The year that has most of it. */
  const most = new Date((from + to) / 2).getUTCFullYear();
  return { years, from: place(from), to: place(to), most };
}
