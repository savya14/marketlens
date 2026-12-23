/**
 * Numbers and dates as the pages show them. Financial values come as decimal strings and stay
 * strings: `Intl.NumberFormat` formats a numeric string exactly, and "E-6" moves its decimal point.
 * A float would round large values before they are shown.
 */

const LOCALE = "en-US";
// `negative`: what rounds to zero is "0", not "-0".
const WHOLE = new Intl.NumberFormat(LOCALE, { maximumFractionDigits: 0, signDisplay: "negative" });
const PER_SHARE = new Intl.NumberFormat(LOCALE, {
  minimumFractionDigits: 2,
  maximumFractionDigits: 4,
  signDisplay: "negative",
});
const EXACT = new Intl.NumberFormat(LOCALE, { maximumFractionDigits: 20 });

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

/** A value in the unit that `unitLabel` names: dollars and shares in millions. */
export function formatValue(value: string, unit: string): string {
  if (isPerShare(unit)) return PER_SHARE.format(value as Numeric);
  return WHOLE.format(`${value}E-6` as Numeric);
}

/** Every digit of a value, with its unit in words. */
export function formatExact(value: string, unit: string): string {
  return `${EXACT.format(value as Numeric)} ${unit.replace("/shares", " per share")}`;
}

export function unitLabel(unit: string): string {
  if (isPerShare(unit)) return "$ per share";
  return unit === "shares" ? "millions of shares" : "$ millions";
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
