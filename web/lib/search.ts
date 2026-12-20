import type { Schemas } from "@/lib/api/client";

type Company = Schemas["CompanyItem"];

/**
 * The companies whose ticker starts with the text or whose name contains it, in any case: the same
 * rule as `GET /v1/companies?query=`. All companies are on the page, so no request is needed.
 */
export function matchCompanies(companies: Company[], text: string): Company[] {
  const wanted = text.trim().toLowerCase();
  if (wanted === "") return companies;
  return companies.filter(
    ({ ticker, name }) =>
      ticker.toLowerCase().startsWith(wanted) || (name ?? "").toLowerCase().includes(wanted),
  );
}
