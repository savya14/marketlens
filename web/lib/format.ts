/**
 * Numbers and dates as the pages show them. Financial values come as decimal strings and stay
 * strings: `Intl.NumberFormat` formats a numeric string exactly, and "E-6" moves its decimal point.
 * A float would round large values before they are shown.
 */

const LOCALE = "en-US";
// `negative`: what rounds to zero is "0", not "-0".
const WHOLE = new Intl.NumberFormat(LOCALE, { maximumFractionDigits: 0, signDisplay: "negative" });
/** Cents, and for a dividend of $0.0375 as many digits as it needs, but not more than four. */
const PER_SHARE = [2, 3, 4].map(
  (digits) =>
    new Intl.NumberFormat(LOCALE, {
      minimumFractionDigits: digits,
      maximumFractionDigits: digits,
      signDisplay: "negative",
    }),
);
const EXACT = new Intl.NumberFormat(LOCALE, { maximumFractionDigits: 20 });
/** "215.9 billion", and "200B" for the axis of a chart. */
const IN_WORDS = new Intl.NumberFormat(LOCALE, {
  notation: "compact",
  compactDisplay: "long",
  minimumFractionDigits: 1, // "$19.0 billion" beside "$61.2 billion"
  maximumFractionDigits: 1,
  signDisplay: "negative",
});
const BILLIONS = new Intl.NumberFormat(LOCALE, {
  minimumFractionDigits: 1,
  maximumFractionDigits: 1,
  signDisplay: "negative",
});
const SHORT = new Intl.NumberFormat(LOCALE, {
  notation: "compact",
  maximumFractionDigits: 2,
  signDisplay: "negative",
});

const DAY = new Intl.DateTimeFormat(LOCALE, { dateStyle: "medium", timeZone: "UTC" });
const MONTH_DAY = new Intl.DateTimeFormat(LOCALE, {
  month: "long",
  day: "numeric",
  timeZone: "UTC",
});

type Numeric = Intl.StringNumericLiteral;

function isPerShare(unit: string): boolean {
  return unit.endsWith("/shares");
}

/** A minus as long as a digit is wide, and not a hyphen. Only for reading: a copied value has the plain sign. */
export const MINUS = "\u2212";
const signed = (text: string) => text.replace(/^-/, MINUS);

/** How many digits after the point these values need, so that all of a row or a column have the same. */
export function digitsOf(values: { value: string; unit: string }[]): number {
  const needed = values
    .filter(({ unit }) => isPerShare(unit))
    .map(({ value }) => value.replace(/0+$/, "").split(".")[1]?.length ?? 0);
  return Math.min(Math.max(2, ...needed), 4);
}

function perShare(value: string, digits: number): string {
  return (PER_SHARE[digits - 2] ?? PER_SHARE[0])?.format(value as Numeric) ?? value;
}

/** A value in the unit that `unitLabel` names: dollars and shares in millions. */
export function formatValue(value: string, unit: string, digits = digitsOf([{ value, unit }])): string {
  return signed(isPerShare(unit) ? perShare(value, digits) : WHOLE.format(`${value}E-6` as Numeric));
}

/** Every digit of a value, with its unit in words. */
export function formatExact(value: string, unit: string): string {
  return signed(`${EXACT.format(value as Numeric)} ${unit.replace("/shares", " per share")}`);
}

/** The dollar sign goes between the minus and the digits: "−$3.3 billion". */
function dollars(amount: string): string {
  return amount.replace(/^-?/, (minus) => minus.replace("-", MINUS) + "$");
}

/** A value to be read and not to be calculated with: "$215.9 billion", "$4.90", "24.5 billion shares". */
export function formatRounded(value: string, unit: string): string {
  if (unit === "shares") return `${signed(IN_WORDS.format(value as Numeric))} shares`;
  return dollars(isPerShare(unit) ? perShare(value, digitsOf([{ value, unit }])) : IN_WORDS.format(value as Numeric));
}

/** For a column whose head says "$ billion": "215.9". */
export function formatBillions(value: string): string {
  return signed(BILLIONS.format(`${value}E-9` as Numeric));
}

/** A round number at a line of a chart. It is the chart's own and no value from a filing. */
export function formatTick(tick: number, unit: string): string {
  const short = SHORT.format(tick);
  return tick === 0 || unit === "shares" ? signed(short) : dollars(short);
}

/** What to add to a metric's name in a table whose values are in millions of dollars. */
export function unitNote(unit: string): string {
  if (isPerShare(unit)) return "(dollars)";
  return unit === "shares" ? "(millions)" : "";
}

/** The unit of a whole table, said once in its corner. */
export function unitLabel(unit: string): string {
  if (isPerShare(unit)) return "In dollars per share";
  return unit === "shares" ? "In millions of shares" : "In millions of dollars";
}

export function formatCount(count: number): string {
  return WHOLE.format(count);
}

/** "2026-12-18" as "Dec 18, 2026". The date has no time, so it is read and shown in UTC. */
export function formatDate(date: string): string {
  return DAY.format(new Date(`${date}T00:00:00Z`));
}

/** A moment as "Dec 23, 2026, 2:05 PM" on the clock of whoever reads it, unless a zone is given. */
export function formatMoment(moment: string, timeZone?: string): string {
  return new Date(moment).toLocaleString(LOCALE, {
    dateStyle: "medium",
    timeStyle: "short",
    timeZone,
  });
}

/** "0926" as "September 26". 2000 is a leap year, so "0229" is a date too. */
export function formatMonthDay(mmdd: string): string {
  return MONTH_DAY.format(new Date(`2000-${mmdd.slice(0, 2)}-${mmdd.slice(2)}T00:00:00Z`));
}
