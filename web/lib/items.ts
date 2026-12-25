import type { Schemas } from "@/lib/api/client";

/**
 * The Items the parser reads, in the order of the forms. 10-Q codes carry their Part. A Map, because
 * an object lists keys that look like numbers ("1", "7") before all others.
 */
const NAMES = new Map([
  ["1", "Business"],
  ["1A", "Risk factors"],
  ["7", "Management's discussion and analysis"],
  ["7A", "Market risk"],
  ["8", "Financial statements"],
  ["I.2", "Management's discussion and analysis"],
  ["II.1A", "Risk factors"],
]);
const ORDER = [...NAMES.keys()];

/** "Item 1A" of a 10-K; "Part II, Item 1A" of a 10-Q. */
export function itemNumber(code: string): string {
  const [part, item] = code.split(".");
  return item === undefined ? `Item ${code}` : `Part ${part}, Item ${item}`;
}

export function itemName(code: string): string {
  return NAMES.get(code) ?? "";
}

/** The codes in the order of the form; the API's object has no order of its own. */
export function inFormOrder(codes: string[]): string[] {
  return codes.toSorted((a, b) => ORDER.indexOf(a) - ORDER.indexOf(b));
}

/** Where we know more than that an Item was not found (docs/status-archive.md). */
const KNOWN: Record<string, string> = {
  "JPM 10-Q I.2": "JPMorgan's quarterly reports have no title for it, so we do not have this section.",
};

/** What to know about a section that we have, but not all of it (docs/STATUS.md, "Known gaps in the data"). */
export function cutShort(
  { ticker, form_type, fiscal_year }: Pick<Schemas["FilingDetail"], "ticker" | "form_type" | "fiscal_year">,
  code: string,
): string | undefined {
  return ticker === "DE" && form_type === "10-K" && code === "7" && fiscal_year !== null && fiscal_year >= 2022
    ? "Our text of this section ends early. The original has all of it."
    : undefined;
}

/** The Items of a report that have no text here, each with the reason. */
export function missingItems({
  ticker,
  form_type,
  item_statuses,
  sections,
}: Pick<Schemas["FilingDetail"], "ticker" | "form_type" | "item_statuses" | "sections">): { code: string; why: string }[] {
  const statuses = item_statuses ?? {};
  const here = new Set(sections.map(({ item_code }) => item_code));
  return inFormOrder(Object.keys(statuses).filter((code) => NAMES.has(code) && !here.has(code))).flatMap((code) => {
    const state = statuses[code];
    return state ? [{ code, why: KNOWN[`${ticker} ${form_type} ${code}`] ?? whyNoText(code, state) }] : [];
  });
}

/** Why a filing has no text for an Item, for the reader. */
export function whyNoText(code: string, state: Schemas["ItemState"]): string {
  const item = itemNumber(code);
  switch (state.status) {
    case "pointer":
      return `${item} only points to another part of this document.`;
    case "by_reference":
      return `${item} refers to another document, such as the annual report to shareholders.`;
    case "combined":
      return `${item} is part of ${itemNumber(state.combined_into ?? "")} in this filing.`;
    default:
      return `${item} was not found in this filing.`;
  }
}
