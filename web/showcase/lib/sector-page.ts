import type { Schemas } from "@/lib/api/client";
import type { Piece } from "@/lib/company";
import { companyName } from "@/lib/company-names";
import { type CompanyRow, largestBy } from "@/lib/company-rows";
import { formatRounded } from "@/lib/format";
import { periodLabel } from "@/lib/periods";

type Value = Schemas["MetricValue"];

/** A company or a year of the drawing, with the value that makes its height. */
export type Stand = { key: string; short: string; name: string; value: Value; ticker?: string };

/** Whether the newest value of a metric is from an earlier year than the other figures of the company. */
const isOlder = ({ values }: CompanyRow, metric: string) => {
  const years = Object.values(values).map((value) => value?.fiscal_year ?? 0);
  return (values[metric]?.fiscal_year ?? Infinity) < Math.max(...years);
};

const upToDate = (rows: CompanyRow[], metric: string) => rows.filter((row) => !isOlder(row, metric));

/** Who is not in the order of a metric because its value is from an earlier year, and from which. */
export const olderOf = (rows: CompanyRow[], metric: string): { name: string; year: string }[] =>
  rows.flatMap((row) => {
    const value = row.values[metric];
    return value && isOlder(row, metric)
      ? [{ name: companyName(row.ticker, row.name), year: periodLabel(value.fiscal_year, value.fiscal_period) }]
      : [];
  });

/** The companies of a sector by a metric, the largest first. A value from an earlier year is not compared. */
export const standsOf = (rows: CompanyRow[], metric: string): Stand[] =>
  largestBy(upToDate(rows, metric), metric, rows.length).map(({ row: { ticker, name }, value }) => ({
    key: ticker,
    short: ticker,
    name: companyName(ticker, name),
    value,
    ticker,
  }));

/** One company alone is compared with itself: its years, the newest first. */
export const yearsOf = (values: Value[]): Stand[] =>
  [...values]
    .sort((a, b) => b.fiscal_year - a.fiscal_year)
    .map((value) => {
      const year = periodLabel(value.fiscal_year, value.fiscal_period);
      return { key: year, short: year, name: year, value };
    });

/** A round distance for the lines around the towers, so that the highest has about ten: 1, 2 or 5 and zeros. */
export function floorOf(largest: number): number {
  if (!(largest > 0)) return 1;
  const rough = largest / 12;
  const power = 10 ** Math.floor(Math.log10(rough));
  return ([1, 2, 5, 10].find((step) => step * power >= rough) ?? 10) * power;
}

/** Who has the largest revenue and who the largest net income, each with its value. Null for fewer than two companies. */
export function leadersSentence(rows: CompanyRow[]): Piece[] | null {
  const [revenue] = largestBy(upToDate(rows, "revenue"), "revenue", 1);
  const [income] = largestBy(upToDate(rows, "net_income"), "net_income", 1);
  if (rows.length < 2 || !revenue || !income) return null;
  const nameOf = ({ row }: { row: CompanyRow }) => companyName(row.ticker, row.name);
  const same = revenue.row.ticker === income.row.ticker;
  return [
    { text: `${nameOf(revenue)} has the largest revenue here, ` },
    { text: formatRounded(revenue.value.value, revenue.value.unit), value: revenue.value },
    { text: same ? ", and also the largest net income, " : `, and ${nameOf(income)} the largest net income, ` },
    { text: formatRounded(income.value.value, income.value.unit), value: income.value },
    { text: "." },
  ];
}

/**
 * How many cards of a grid are half as wide as the page, so that the others fill rows of three and no card is left alone:
 * 4 is 2 and 2, 7 is 2, 2 and 3.
 */
export const halvesOf = (cards: number) => ((3 - (cards % 3)) % 3) * 2;

/** The parts of an annual report that most people look for, under names that say what is in them. */
export const PARTS: { item: string; name: string }[] = [
  { item: "1", name: "The business" },
  { item: "1A", name: "Risks" },
  { item: "7", name: "Management's view" },
];
