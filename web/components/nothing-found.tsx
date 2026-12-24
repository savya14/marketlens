import type { ReactNode } from "react";

import { companyName } from "@/lib/company-names";
import { findCompanies, notCovered, ofSector } from "@/lib/search";

type Company = { ticker: string; name: string | null; sector: string | null };

/**
 * What a search says when it finds nothing: that the company is chosen already (then it is in `companies`, and only the
 * list does not offer it), that we do not have a company that exists, or that there is no such name.
 */
export function nothingFound(text: string, companies: Pick<Company, "ticker" | "name">[]): string {
  const chosen = findCompanies(companies, text)[0]?.company;
  if (chosen) return `${companyName(chosen.ticker, chosen.name)} is here already.`;
  const missing = notCovered(text);
  return missing
    ? `We don't have ${missing.name} yet. MarketLens covers ${companies.length} US companies.`
    : `Nothing found for “${text.trim()}”.`;
}

/**
 * The same with a way on: all companies, and up to three of the sector of the one that we do not have. `offer` makes the
 * link or the button for one of them.
 */
export function NothingFound<C extends Company>({
  text,
  companies,
  without = [],
  all,
  offer,
}: {
  text: string;
  companies: C[];
  /** The tickers that cannot be chosen. */
  without?: string[];
  /** The way to all companies. */
  all?: ReactNode;
  offer: (company: C, name: string) => ReactNode;
}) {
  const missing = notCovered(text);
  const free = companies.filter(({ ticker }) => !without.includes(ticker));
  const near = missing ? ofSector(free, missing.sector) : [];
  return (
    <div className="text-sm text-ink-2">
      <p className="text-base font-medium wrap-anywhere text-ink">{nothingFound(text, companies)}</p>
      {near.length > 0 && (
        <div className="mt-2.5 flex flex-wrap items-center gap-2">
          <span>In the same sector:</span>
          {near.map((company) => (
            <span key={company.ticker} className="contents">
              {offer(company, companyName(company.ticker, company.name))}
            </span>
          ))}
        </div>
      )}
      {all && <div className="mt-3">{all}</div>}
    </div>
  );
}
