import { ChevronIcon } from "@/components/icons";
import { TextLink } from "@/components/text-link";
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table";
import type { Schemas } from "@/lib/api/client";
import { inSectors, type Sort } from "@/lib/search";
import { cn } from "@/lib/utils";

type Company = Schemas["CompanyItem"];

const COLUMNS = { ticker: "Ticker", name: "Company", sector: "Sector" } as const;
/** It gives way on a small screen. */
const NAME = "max-md:w-full max-md:max-w-0 max-md:truncate";
/** Only where there is room for it: it says more exactly what the sector says already. */
const INDUSTRY = "w-full max-w-0 truncate pr-0 max-md:hidden";

/** The companies as a list, in the order given. With `onSort`, the names of the columns sort it. */
export function CompanyTable({
  companies,
  sort,
  onSort,
}: {
  companies: Company[];
  sort?: Sort;
  onSort?: (by: Sort["by"]) => void;
}) {
  if (companies.length === 0) return <NoMatch />;
  return (
    <Table>
      <TableHeader>
        <TableRow>
          {(Object.keys(COLUMNS) as Sort["by"][]).map((by) => {
            const chosen = sort?.by === by;
            return (
              <TableHead
                key={by}
                aria-sort={chosen ? (sort.down ? "descending" : "ascending") : undefined}
                className={cn(onSort && "p-0")}
              >
                {onSort ? (
                  <button
                    type="button"
                    onClick={() => onSort(by)}
                    className="group flex w-full items-center gap-1 px-3 py-2 pointer-coarse:h-11"
                  >
                    {COLUMNS[by]}
                    <ChevronIcon
                      className={cn(
                        "size-3.5 text-film transition-opacity",
                        !chosen && "text-ink-3 opacity-0 group-hover:opacity-100",
                        chosen && !sort.down && "rotate-180",
                      )}
                    />
                  </button>
                ) : (
                  COLUMNS[by]
                )}
              </TableHead>
            );
          })}
          <TableHead className={INDUSTRY}>SEC industry</TableHead>
        </TableRow>
      </TableHeader>
      <TableBody>
        {companies.map((company) => (
          <TableRow key={company.ticker}>
            <TickerCell ticker={company.ticker} />
            <TableCell className={NAME}>{company.name ?? "—"}</TableCell>
            <TableCell className="max-sm:max-w-28 max-sm:truncate max-sm:pr-0">
              {company.sector ?? "—"}
            </TableCell>
            <IndustryCell company={company} />
          </TableRow>
        ))}
      </TableBody>
    </Table>
  );
}

/** The same companies under their sectors. A sector spans its rows, so each row is still one company. */
export function CompaniesBySector({ companies }: { companies: Company[] }) {
  if (companies.length === 0) return <NoMatch />;
  return (
    // The long names give way, so nothing has to scroll here, and a sector can stick to the page.
    <Table frameClassName="overflow-visible">
      <TableHeader>
        <TableRow>
          <TableHead className="min-w-24 pl-0 max-sm:pr-1 sm:min-w-40">Sector</TableHead>
          <TableHead>Ticker</TableHead>
          <TableHead>Company</TableHead>
          <TableHead className={INDUSTRY}>SEC industry</TableHead>
        </TableRow>
      </TableHeader>
      {inSectors(companies).map(({ sector, companies: members }) => (
          <TableBody key={sector}>
            {members.map((company, at) => (
              <TableRow key={company.ticker}>
                {at === 0 && (
                  <TableHead
                    scope="rowgroup"
                    rowSpan={members.length}
                    className="pl-0 align-top whitespace-normal max-sm:pr-1 max-sm:text-caption/5"
                  >
                    {/* It stays beside its companies while they scroll by. */}
                    <span className="sticky top-[calc(var(--below-bar)+0.5rem)] block">
                      {sector ?? "No sector known"}
                    </span>
                  </TableHead>
                )}
                <TickerCell ticker={company.ticker} />
                <TableCell className={NAME}>{company.name ?? "—"}</TableCell>
                <IndustryCell company={company} />
              </TableRow>
            ))}
          </TableBody>
        ))}
    </Table>
  );
}

function IndustryCell({ company }: { company: Company }) {
  return (
    <TableCell className={cn(INDUSTRY, "text-ink-2")}>
      <span title={company.industry ?? undefined}>{company.industry ?? "—"}</span>
    </TableCell>
  );
}

function TickerCell({ ticker }: { ticker: string }) {
  return (
    <TableCell className="font-medium">
      <TextLink
        href={`/companies/${ticker}`}
        className="relative after:absolute after:-inset-x-3 after:-inset-y-2.5"
      >
        {ticker}
      </TextLink>
    </TableCell>
  );
}

function NoMatch() {
  return <p className="border-t border-line pt-4 text-sm text-ink-2">No company matches.</p>;
}
