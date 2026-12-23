import type { Schemas } from "@/lib/api/client";
import { formatMonthDay } from "@/lib/format";

/** The metrics that every company has (docs/STATUS.md, coverage per metric). */
export const KEY_METRICS = [
  "revenue",
  "net_income",
  "operating_cash_flow",
  "total_assets",
  "shareholders_equity",
  "cash",
];

/** The head of a company's page: its name, and what the SEC and our universe say about it. */
export function CompanyHeading({ company }: { company: Schemas["CompanyProfile"] }) {
  const facts: [string, string | null][] = [
    ["Sector", company.sector],
    ["SEC industry", company.industry && `${company.industry} (SIC ${company.sic ?? "—"})`],
    ["Exchange", company.exchange],
    ["Fiscal year end", company.fiscal_year_end && formatMonthDay(company.fiscal_year_end)],
  ];
  return (
    <>
      <h1 className="text-2xl font-semibold">
        {company.name ?? company.ticker}{" "}
        <span className="font-normal text-muted-foreground">{company.ticker}</span>
      </h1>
      <dl className="mt-4 mb-10 grid gap-x-8 gap-y-3 text-sm sm:grid-cols-2">
        {facts.map(([name, fact]) => (
          <div key={name}>
            <dt className="text-muted-foreground">{name}</dt>
            <dd>{fact ?? "—"}</dd>
          </div>
        ))}
      </dl>
    </>
  );
}
