import type { Schemas } from "@/lib/api/client";

type Company = Pick<Schemas["CompanyItem"], "ticker" | "name">;

/**
 * The companies whose ticker starts with the text or whose name contains it, in any case: the same
 * rule as `GET /v1/companies?query=`. All companies are on the page, so no request is needed.
 */
export function matchCompanies<C extends Company>(companies: C[], text: string): C[] {
  const wanted = text.trim().toLowerCase();
  if (wanted === "") return companies;
  return companies.filter(
    ({ ticker, name }) =>
      ticker.toLowerCase().startsWith(wanted) || (name ?? "").toLowerCase().includes(wanted),
  );
}

/**
 * The same companies with the most likely one first, where Enter takes the first: the ticker itself,
 * then a ticker that starts so, then a name with a word that does. "v" is Visa and not AbbVie.
 */
export function bestFirst<C extends Company>(companies: C[], text: string): C[] {
  const wanted = text.trim().toLowerCase();
  if (wanted === "") return companies;
  const rank = ({ ticker, name }: C) => {
    if (ticker.toLowerCase() === wanted) return 0;
    if (ticker.toLowerCase().startsWith(wanted)) return 1;
    return ` ${(name ?? "").toLowerCase()}`.includes(` ${wanted}`) ? 2 : 3;
  };
  return matchCompanies(companies, text).sort((a, b) => rank(a) - rank(b));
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

/** "Information Technology" in an address. */
export const sectorSlug = (sector: string) => sector.toLowerCase().replaceAll(" ", "-");
export const sectorUrl = (sector: string) => `/?sector=${sectorSlug(sector)}`;

/** The sector that an address asks for, if any of the companies is in it. */
export function askedSector(
  companies: { sector: string | null }[],
  asked: string | string[] | null | undefined,
): string | undefined {
  return companies.find(({ sector }) => sector !== null && sectorSlug(sector) === asked)?.sector ?? undefined;
}

export type Sort = { by: "name" | "sector" | "revenue"; down: boolean };

/**
 * The list in the order the visitor wants. What is missing comes last, whatever the direction. A value becomes a
 * number only to find its place, never to be shown.
 */
export function sortCompanies<C extends Company & { sector: string | null }>(
  companies: C[],
  { by, down }: Sort,
  revenues: Record<string, { value: string }> = {},
): C[] {
  const keyOf = (company: C) => {
    if (by !== "revenue") return company[by] ?? undefined;
    const value = revenues[company.ticker]?.value;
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
