import type { Schemas } from "@/lib/api/client";
import { formatDate, formatExact } from "@/lib/format";
import { periodLabel } from "@/lib/periods";

/**
 * The receipt of a value: where the number comes from, in words. Everything in it is in the
 * `MetricValue` already. The words are exact about one thing above all: the link opens the filing, not
 * the line in it, and a derived or adjusted figure is not printed there as we show it.
 */

type Value = Schemas["MetricValue"];

export type ReceiptSubject = {
  /** The metric's name: "Revenue". */
  label: string;
  value: Value;
  /** Whose it is, on a page with several companies. */
  company?: string;
  /** Our own page of the source filing, if there is one. */
  here?: string;
};

/** The letters beside a number in a table: derived, restated, counted on another day. */
export type Mark = "d" | "r" | "c";

/** One thing to know about how the number was obtained: a word, and the rest of its sentence. */
export type Note = {
  kind: "reported" | "derived" | "restated" | "split" | "counted";
  mark?: Mark;
  word: string;
  rest: string;
};

export type Receipt = {
  title: string;
  company?: string;
  /** Every digit, and the unit. */
  exact: string;
  period: { name: "Period" | "As of"; text: string };
  concept: string;
  notes: Note[];
  accession: string;
  url: string;
  here?: string;
};

/** In quarters, not months: a quarter of Costco has 12 weeks, or 16. */
const LONGER_PERIODS: Partial<Record<Value["fiscal_period"], string>> = {
  Q2: "the first two quarters minus the first",
  Q3: "the first three quarters minus the first two",
  Q4: "the fiscal year minus its first three quarters",
};

function notesOf(value: Value): Note[] {
  const notes: Note[] = [];
  const derived = value.derivation !== "reported";
  if (derived) {
    const how = LONGER_PERIODS[value.fiscal_period] ?? "the difference of two longer periods";
    notes.push({
      kind: "derived",
      mark: "d",
      word: "Derived",
      rest: `: ${how}. The filing has the longer period, not this figure.`,
    });
  } else {
    notes.push({ kind: "reported", word: "Reported", rest: " by the company in this filing." });
  }
  if (value.restated) {
    notes.push({
      kind: "restated",
      mark: "r",
      word: "Restated",
      rest: derived
        ? ": a later filing changed one of the two figures it is computed from."
        : ": a later filing changed the value first reported. This is the later value, from that filing.",
    });
  }
  if (value.split_factor !== "1") {
    const step = value.unit === "shares" ? "multiplied" : "divided";
    notes.push({
      kind: "split",
      word: "Split-adjusted",
      rest: `: the filing's own figure is ${step} by ${value.split_factor}, for stock splits since then.`,
    });
  }
  if (value.count_date !== null && value.count_date !== value.period_end) {
    notes.push({
      kind: "counted",
      mark: "c",
      word: "Counted on another day",
      rest: `: these are the shares of ${formatDate(value.count_date)}, not of the last day of the period.`,
    });
  }
  return notes;
}

/** What a reader has to know about a value besides the number. */
export function marksOf(value: Value): Mark[] {
  return notesOf(value).flatMap(({ mark }) => mark ?? []);
}

export function receiptOf({ label, value, company, here }: ReceiptSubject): Receipt {
  const end = formatDate(value.period_end);
  return {
    title: `${label}, ${periodLabel(value.fiscal_year, value.fiscal_period)}`,
    company,
    exact: formatExact(value.value, value.unit),
    period:
      value.period_start === null
        ? { name: "As of", text: end }
        : { name: "Period", text: `${formatDate(value.period_start)} to ${end}` },
    concept: value.source_concept,
    notes: notesOf(value),
    accession: value.source_accession,
    url: value.source_url,
    here,
  };
}

/** What most values have; the element of a value carries only what differs from it. */
const USUAL = {
  period_start: null,
  derivation: "reported",
  restated: false,
  split_factor: "1",
  served_from: null,
  count_date: null,
} satisfies Partial<Value>;

/**
 * The subject as the attribute `data-receipt` of the value's link. A quarterly table has well over 100
 * of them, so it is as short as it can be; the address is the link's own.
 */
export function packReceipt({ label, value, company, here }: ReceiptSubject): string {
  const unusual = Object.entries(value).filter(
    ([name, field]) =>
      name !== "source_url" && !(name in USUAL && USUAL[name as keyof typeof USUAL] === field),
  );
  // Always in this order: two places with the same value have the same text, and are found by it.
  return JSON.stringify({ label, company, here, value: Object.fromEntries(unusual) });
}

export function unpackReceipt(packed: string, url: string): ReceiptSubject {
  const { value, ...about } = JSON.parse(packed);
  return { ...about, value: { ...USUAL, ...value, source_url: url } };
}

export type Box = { left: number; top: number; width: number; height: number };
type Size = { width: number; height: number };

const GAP = 8;
const EDGE = 8;

const clamp = (at: number, low: number, high: number) => Math.max(low, Math.min(at, high));

/** How wide the panel can be beside a value: the room at the side that has more of it. */
export function roomBeside(value: Box, screen: Size): number {
  const after = screen.width - value.left - value.width;
  return Math.floor(Math.max(value.left, after) - GAP / 2 - EDGE);
}

/**
 * Where the panel goes: above the value, so the rows still to be read stay free; below it when there
 * is no room above. In a low window, such as one that is zoomed, it stands beside the value, and it covers
 * the value only where nothing else is left. It never leaves the screen.
 * `origin` is the middle of the value, seen from the panel: it grows out of there.
 */
export function placeReceipt(value: Box, panel: Size, screen: Size) {
  const lowest = Math.max(EDGE, screen.height - EDGE - panel.height);
  const farthest = Math.max(EDGE, screen.width - EDGE - panel.width);
  const middle = { x: value.left + value.width / 2, y: value.top + value.height / 2 };
  const above = value.top - GAP - panel.height;
  const below = value.top + value.height + GAP;
  const after = value.left + value.width + GAP / 2;
  const before = value.left - GAP / 2 - panel.width;

  let [x, y] = [middle.x - panel.width / 2, above];
  if (above < EDGE) {
    const beside = after <= farthest ? after : before;
    if (below <= lowest) y = below;
    else if (beside >= EDGE) [x, y] = [beside, middle.y - panel.height / 2];
    else if (value.top <= screen.height / 2) y = below;
  }
  const [left, top] = [clamp(x, EDGE, farthest), clamp(y, EDGE, lowest)];
  return { left, top, origin: { x: middle.x - left, y: middle.y - top } };
}
