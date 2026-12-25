import type { Schemas } from "@/lib/api/client";
import { NOT_COVERED, type NotCovered } from "@/lib/companies-not-covered";
import { COMPANY_NAMES, companyName } from "@/lib/company-names";

type Company = Pick<Schemas["CompanyItem"], "ticker" | "name">;

/** Letters and digits in words: "Sam's Club" as "sams club", "AT&T" as "at and t", "Estée" as "estee". */
function wordsOf(text: string): string[] {
  return text
    .normalize("NFKD")
    .replace(/[\u0300-\u036f'’‘`]/g, "")
    .toLowerCase()
    .replaceAll("&", " and ")
    .split(/[^\p{L}\p{N}]+/u)
    .filter(Boolean);
}

/** The word "and" does not matter, so a text is compared with it and without it. */
function variantsOf(words: string[]): string[][] {
  const without = words.filter((word) => word !== "and");
  return without.length === words.length || without.length === 0 ? [words] : [words, without];
}

const together = (words: string[]) => words.join("");

/** Whether one letter more, less, wrong or in the wrong place turns one word into the other. */
export function oneErrorApart(one: string, other: string): boolean {
  if (one === other || Math.abs(one.length - other.length) > 1) return false;
  let at = 0;
  while (one[at] !== undefined && one[at] === other[at]) at++;
  const [rest, others] = [one.slice(at), other.slice(at)];
  return (
    rest.slice(1) === others.slice(1) ||
    rest.slice(1) === others ||
    rest === others.slice(1) ||
    (rest[0] === others[1] && rest[1] === others[0] && rest.slice(2) === others.slice(2))
  );
}

/** From here on a word is long enough that one wrong letter does not make it another one. Typed, one letter can be missing. */
const LONG_WORD = 5;

const misspelt = (typed: string, word: string) =>
  typed.length >= LONG_WORD - 1 && word.length >= LONG_WORD && oneErrorApart(typed, word);

const NAME = 2;
const WORD = 3;
const TYPING_ERROR = 4;
const NOT = 5;

/** How well a name answers what was typed; a smaller number is better. */
function rankOf(name: string, typed: string[][]): number {
  let best = NOT;
  for (const words of variantsOf(wordsOf(name))) {
    for (const wanted of typed) {
      const text = together(wanted);
      if (together(words).startsWith(text)) return NAME;
      if (words.some((_, from) => together(words.slice(from)).startsWith(text))) best = WORD;
      const close = (word: string) => words.some((each) => each.startsWith(word) || misspelt(word, each));
      if (best > TYPING_ERROR) {
        if (misspelt(text, together(words)) || wanted.every(close)) best = TYPING_ERROR;
      }
    }
  }
  return best;
}

export type Found<C> = {
  company: C;
  /** Another name that led here, to be shown beside the company's own: "Google". */
  also?: string;
};

/**
 * The companies that a text means, the most likely one first, where Enter takes the first: the ticker itself, a
 * ticker that starts so, a name that does, a word in a name, and last a name with one typing error. "v" is Visa and
 * not AbbVie. Every search of the site is this one; all companies are on the page, so nothing is sent anywhere.
 */
export function findCompanies<C extends Company>(companies: C[], text: string): Found<C>[] {
  const typed = variantsOf(wordsOf(text));
  const letters = together(typed[0] ?? []);
  // Nothing typed is every company; only signs, as in "-", is none.
  if (letters === "") return text.trim() === "" ? companies.map((company) => ({ company })) : [];
  const ranked = companies.map((company) => {
    const { ticker, name } = company;
    const symbol = together(wordsOf(ticker));
    const other = (COMPANY_NAMES[ticker]?.also ?? [])
      .map((also) => ({ also, rank: rankOf(also, typed) }))
      .sort((a, b) => a.rank - b.rank)[0] ?? { also: "", rank: NOT };
    const own = Math.min(
      symbol === letters ? 0 : symbol.startsWith(letters) ? 1 : NOT,
      rankOf(companyName(ticker, name), typed),
    );
    const listed = rankOf(name ?? "", typed);
    const rank = Math.min(own, other.rank, listed);
    return { company, rank, also: rank < own && other.rank === rank ? other.also : undefined };
  });
  // A company that we do not have, written correctly, is no typing error of one that we have.
  const limit = notCovered(text, true) ? TYPING_ERROR : NOT;
  return ranked
    .filter(({ rank }) => rank < limit)
    .sort((a, b) => a.rank - b.rank)
    .map(({ company, also }) => ({ company, also }));
}

/** A well-known company that we do not have. `exactly`: only by its whole name or its ticker. */
export function notCovered(text: string, exactly = false): NotCovered | undefined {
  const typed = variantsOf(wordsOf(text));
  const letters = together(typed[0] ?? []);
  if (letters === "") return undefined;
  const exact = NOT_COVERED.find(
    ({ name, ticker, also = [] }) =>
      together(wordsOf(ticker)) === letters ||
      [name, ...also].some((each) =>
        variantsOf(wordsOf(each)).some((words) => typed.some((wanted) => together(words) === together(wanted))),
      ),
  );
  if (exact !== undefined || exactly || letters.length < 3) return exact;
  return NOT_COVERED.map((company) => ({
    company,
    rank: Math.min(...[company.name, ...(company.also ?? [])].map((each) => rankOf(each, typed))),
  }))
    .filter(({ rank }) => rank < NOT)
    .sort((a, b) => a.rank - b.rank)[0]?.company;
}

/**
 * The companies that an address such as /companies/google can mean, up to three. None for a company that we do not have:
 * that has its own answer.
 */
export function companiesMeant<C extends Company>(companies: C[], asked: string): C[] {
  if (asked.trim() === "") return [];
  const letters = together(wordsOf(asked));
  const itself = companies.filter(({ ticker }) => together(wordsOf(ticker)) === letters);
  if (itself.length > 0 || notCovered(asked, true)) return itself;
  return findCompanies(companies, asked)
    .slice(0, 3)
    .map(({ company }) => company);
}

/** Up to three companies of a sector: what we have instead of one that we do not. */
export function ofSector<C extends { sector: string | null }>(companies: C[], sector: string): C[] {
  return companies.filter((company) => company.sector === sector).slice(0, 3);
}

/** The companies under their sectors, in the order of the names; those without one come last. */
export function inSectors<C extends { sector: string | null }>(
  companies: C[],
): { sector: string | null; companies: C[] }[] {
  const sectors = new Map<string | null, C[]>();
  for (const company of companies) {
    sectors.set(company.sector, [...(sectors.get(company.sector) ?? []), company]);
  }
  return [...sectors]
    .map(([sector, members]) => ({ sector, companies: members }))
    .sort((a, b) => (a.sector ?? "\uffff").localeCompare(b.sector ?? "\uffff"));
}

/** What a list of results shows: all companies under their sectors, or what was found in one group without a name. */
export function resultsOf<C extends Company & { sector: string | null }>(
  companies: C[],
  text: string,
): { name: string | null; rows: Found<C>[] }[] {
  if (text.trim() !== "") {
    const rows = findCompanies(companies, text);
    return rows.length > 0 ? [{ name: null, rows }] : [];
  }
  return inSectors(companies).map(({ sector, companies: members }) => ({
    name: sector ?? "No sector known",
    rows: sortCompanies(members, { by: "name", down: false }).map((company) => ({ company })),
  }));
}

/** "Information Technology" in an address. */
export const sectorSlug = (sector: string) => sector.toLowerCase().replaceAll(" ", "-");
/** A list of companies, with only those of one sector. */
export const sectorUrl = (sector: string, list = "/") => `${list}?sector=${sectorSlug(sector)}`;

/** The page of a sector, on the site that has one for each. */
export const sectorPage = (sector: string) => `/sectors/${sectorSlug(sector)}`;

/** The sector that an address asks for, if any of the companies is in it. */
export function askedSector(
  companies: { sector: string | null }[],
  asked: string | string[] | null | undefined,
): string | undefined {
  return companies.find(({ sector }) => sector !== null && sectorSlug(sector) === asked)?.sector ?? undefined;
}

/** By the name, the sector, or the newest value of a metric. */
export type Sort = { by: string; down: boolean };

/**
 * A list in the order the visitor wants. What is missing comes last, whatever the direction. A value becomes a
 * number only to find its place, never to be shown.
 */
export function sortCompanies<C extends Company & { sector: string | null }>(
  companies: C[],
  { by, down }: Sort,
  valueOf: (ticker: string, metric: string) => string | undefined = () => undefined,
): C[] {
  const keyOf = (company: C): string | number | undefined => {
    if (by === "name") return companyName(company.ticker, company.name);
    if (by === "sector") return company.sector ?? undefined;
    const value = valueOf(company.ticker, by);
    return value === undefined ? undefined : Number(value);
  };
  return [...companies].sort((a, b) => {
    const [one, other] = [keyOf(a), keyOf(b)];
    if (one === undefined || other === undefined) {
      return Number(one === undefined) - Number(other === undefined) || a.ticker.localeCompare(b.ticker);
    }
    const order =
      typeof one === "number" && typeof other === "number"
        ? one - other
        : String(one).localeCompare(String(other), "en", { sensitivity: "base" });
    return (down ? -order : order) || a.ticker.localeCompare(b.ticker);
  });
}

/** The row that an arrow key leads to; from the last one on to the first. -1 is no row. */
export function nextRow(active: number, key: string, rows: number): number {
  if (rows === 0) return -1;
  if (key === "ArrowDown") return (active + 1) % rows;
  if (key === "ArrowUp") return active <= 0 ? rows - 1 : active - 1;
  return active;
}
