import type { ReactNode } from "react";

import { companyName } from "@/lib/company-names";
import { notCovered, ofSector } from "@/lib/search";

type Company = { ticker: string; name: string | null; sector: string | null };

/** What a search says when it finds nothing: that we do not have a company that exists, or that there is no such name. */
export function nothingFound(text: string, companies: number): string {
  const missing = notCovered(text);
  return missing
    ? `We don't have ${missing.name} yet. MarketLens covers ${companies} US companies.`
    : `Nothing found for “${text.trim()}”.`;
}

/**
 * The same with a way on: all companies, and up to three of the sector of the one that we do not have. `offer` makes the
 * link or the button for one of them.
 */
export function NothingFound<C extends Company>({
  text,
  companies,
  all,
  offer,
}: {
  text: string;
  companies: C[];
  /** The way to all companies. */
  all?: ReactNode;
  offer: (company: C, name: string) => ReactNode;
}) {
  const missing = notCovered(text);
  const near = missing ? ofSector(companies, missing.sector) : [];
  return (
    <div className="text-sm text-ink-2">
      <p className="text-base font-medium text-ink">{nothingFound(text, companies.length)}</p>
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
