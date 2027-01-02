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

/** The letters beside a number in a table: derived, restated, counted on another day, restated only in part. */
export type Mark = "d" | "r" | "c" | "m";

/** One thing to know about how the number was obtained: a word, and the rest of its sentence. */
export type Note = {
  kind: "reported" | "derived" | "restated" | "scaled" | "split" | "counted" | "mixed" | "doubtful";
  mark?: Mark;
  word: string;
  rest: string;
};

export type Receipt = {
  title: string;
  /** The metric's name, for what it means (lib/metrics.ts). */
  label: string;
  company?: string;
  /** Every digit, and the unit. */
  exact: string;
  /** The number alone, as a spreadsheet wants it. */
  plain: string;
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

/** Values that are wrong in our data, by filing, concept and period (docs/STATUS.md, "Known gaps in the data"). */
const DOUBTFUL: Record<string, string> = {
  "0001403161-21-000060 us-gaap:CommonStockDividendsPerShareDeclared FY2021":
    ": this is the dividend of one quarter. The filing's data gives it for the whole year.",
};

function notesOf(value: Value): Note[] {
  const notes: Note[] = [];
  const derived = value.derivation !== "reported";
  const summed = value.derivation === "sum_of_quarters";
  if (summed) {
    notes.push({
      kind: "derived",
      mark: "d",
      word: "Derived",
      rest: ": the sum of its four quarters. The filing has the quarters, not this figure.",
    });
  } else if (derived) {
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
        ? `: a later filing changed one of the ${summed ? "four" : "two"} figures it is computed from.`
        : ": a later filing changed the value first reported. This is the later value, from that filing.",
    });
  }
  if (value.unit_scale !== "1") {
    const unit = value.unit_scale === "1000" ? "thousands" : "millions";
    notes.push({
      kind: "scaled",
      word: "Scale corrected",
      rest: `: the filing's data gives this number in ${unit} but calls it single shares. Here it is in shares.`,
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
  if (value.mixed_basis) {
    notes.push({
      kind: "mixed",
      mark: "m",
      word: "Does not add up",
      rest: ": the company later restated only a part of this fiscal year, so its four quarters do not add up to the year. Each figure is the latest one it filed.",
    });
  }
  const doubt = DOUBTFUL[`${value.source_accession} ${value.source_concept} ${value.fiscal_period}${value.fiscal_year}`];
  if (doubt) notes.push({ kind: "doubtful", word: "Too low", rest: doubt });
  return notes;
}

/** What a reader has to know about a value besides the number. */
export function marksOf(value: Value): Mark[] {
  return notesOf(value).flatMap(({ mark }) => mark ?? []);
}

/** The filings that values were taken from, newest period first, and for which periods. */
export function sourcesOf(values: Value[]): { accession: string; url: string; periods: string[] }[] {
  const filings = new Map<string, { url: string; periods: Set<string> }>();
  for (const value of [...values].sort((a, b) => b.period_end.localeCompare(a.period_end))) {
    const filing = filings.get(value.source_accession) ?? { url: value.source_url, periods: new Set() };
    filing.periods.add(periodLabel(value.fiscal_year, value.fiscal_period));
    filings.set(value.source_accession, filing);
  }
  return [...filings].map(([accession, { url, periods }]) => ({ accession, url, periods: [...periods] }));
}

export function receiptOf({ label, value, company, here }: ReceiptSubject): Receipt {
  const end = formatDate(value.period_end);
  return {
    title: `${label}, ${periodLabel(value.fiscal_year, value.fiscal_period)}`,
    label,
    company,
    exact: formatExact(value.value, value.unit),
    plain: value.value,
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
  unit_scale: "1",
  mixed_basis: false,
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

const right = ({ left, width }: Box) => left + width;
const bottom = ({ top, height }: Box) => top + height;

/** How much of two boxes lies over each other, in square pixels. */
function overlap(one: Box, other: Box): number {
  const width = Math.min(right(one), right(other)) - Math.max(one.left, other.left);
  const height = Math.min(bottom(one), bottom(other)) - Math.max(one.top, other.top);
  return Math.max(0, width) * Math.max(0, height);
}

/** How wide the panel can be beside a value: the room at the side that has more of it. */
export function roomBeside(value: Box, screen: Size): number {
  const after = screen.width - value.left - value.width;
  return Math.floor(Math.max(value.left, after) - GAP / 2 - EDGE);
}

/**
 * Where the panel goes: right of the value, left of it, below it, above it: the first of these that is on the screen
 * and covers nothing of `keep`, which is the name of the value, the company's name and the sentences. A sentence is
 * left as a whole, so the panel can also stand beside or below all of it. Where no place is free, it takes the one
 * that covers least: first the labels of other values (`spare`), then what is in `keep`, and the value itself only as
 * the last way out.
 * `origin` is the middle of the value, seen from the panel: it grows out of there.
 */
export function placeReceipt(value: Box, panel: Size, screen: Size, keep: Box[] = [], spare: Box[] = []) {
  const lowest = Math.max(EDGE, screen.height - EDGE - panel.height);
  const farthest = Math.max(EDGE, screen.width - EDGE - panel.width);
  const middle = { x: value.left + value.width / 2, y: value.top + value.height / 2 };
  const around = keep.filter((box) => overlap(box, value) > 0);
  const beside = clamp(middle.y - panel.height / 2, EDGE, lowest);
  const across = clamp(middle.x - panel.width / 2, EDGE, farthest);
  const sides = (box: Box) => [
    { left: right(box) + GAP, top: beside },
    { left: box.left - GAP - panel.width, top: beside },
  ];
  const ends = (box: Box) => [
    { left: across, top: bottom(box) + GAP },
    { left: across, top: box.top - GAP - panel.height },
  ];
  const places = [value, ...around].flatMap(sides).concat([value, ...around].flatMap(ends));
  const covered = places.map((place) => {
    const at = { left: clamp(place.left, EDGE, farthest), top: clamp(place.top, EDGE, lowest) };
    const box = { ...at, ...panel };
    const moved = Math.abs(at.left - place.left) + Math.abs(at.top - place.top);
    const over = (boxes: Box[]) => boxes.reduce((sum, each) => sum + overlap(box, each), 0);
    return { at, cost: overlap(box, value) * 1e9 + over(keep) * 1e6 + over(spare), moved };
  });
  const free = covered.find(({ cost, moved }) => cost === 0 && moved === 0) ?? covered.find(({ cost }) => cost === 0);
  const { at } = free ?? covered.reduce((best, each) => (each.cost < best.cost ? each : best));
  return { ...at, origin: { x: middle.x - at.left, y: middle.y - at.top } };
}
