import Link from "next/link";
import type { ReactNode } from "react";

import { COMPANY_CELL, CompanyLink } from "@/components/company-link";
import { ValueLink } from "@/components/receipt";
import { ChevronIcon, CompaniesIcon, FiguresIcon } from "@/components/icons";
import { SectorIcon } from "@/components/sector-icon";
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table";
import type { Schemas } from "@/lib/api/client";
import { lengthOf } from "@/lib/chart";
import { formatRounded } from "@/lib/format";
import { periodLabel } from "@/lib/periods";
import { inSectors, type Sort, sectorUrl } from "@/lib/search";
import { cn } from "@/lib/utils";

type Company = Schemas["CompanyItem"];
/** The newest annual revenue of each company, by ticker. Missing altogether when it could not be had. */
export type Revenues = Record<string, Schemas["MetricValue"]>;

type Props = {
  companies: Company[];
  revenues?: Revenues;
  /** The accession numbers of the reports that this page knows, for the receipts. */
  reports?: ReadonlySet<string>;
};

const COLUMNS: Record<Sort["by"], { label: string; icon: ReactNode }> = {
  name: { label: "Company", icon: <CompaniesIcon /> },
  sector: { label: "Sector", icon: <SectorIcon sector={null} /> },
  revenue: { label: "Revenue, newest year", icon: <FiguresIcon /> },
};

/** On a narrow page a sector stands above its companies, and not beside them. */
const BESIDE = "@max-xl/main:hidden";

/**
 * The companies as a list, in the order given. With `onSort`, the names of the columns sort it. A list of one sector
 * does not repeat which one (`oneSector`).
 */
export function CompanyTable({
  companies,
  revenues,
  reports,
  sort,
  onSort,
  oneSector = false,
}: Props & { sort?: Sort; onSort?: (by: Sort["by"]) => void; oneSector?: boolean }) {
  const shown: Sort["by"][] = [
    "name",
    ...(oneSector ? [] : ["sector" as const]),
    ...(revenues ? ["revenue" as const] : []),
  ];
  return (
    <Table className="table-fixed" frameClassName="overflow-visible">
      <TableHeader>
        <TableRow>
          {shown.map((by) => {
            const chosen = sort?.by === by;
            return (
              <TableHead
                key={by}
                aria-sort={chosen ? (sort.down ? "descending" : "ascending") : undefined}
                className={cn(WIDTHS[by], by === "sector" && BESIDE, onSort && "p-0 @xl/main:p-0")}
              >
                {onSort ? (
                  <button
                    type="button"
                    onClick={() => onSort(by)}
                    className={cn(
                      "group flex h-11 w-full items-center gap-2 px-4 hover:text-ink focus-visible:-outline-offset-2",
                      by === "revenue" && "justify-end @max-xl/main:pl-0",
                    )}
                  >
                    <ColumnName by={by} />
                    <ChevronIcon
                      className={cn(
                        "size-3.5 text-film transition-opacity",
                        by === "revenue" && "-order-1", // so that the name ends where the numbers do
                        !chosen && "text-ink-3 opacity-0 group-hover:opacity-100",
                        chosen && !sort.down && "rotate-180",
                      )}
                    />
                  </button>
                ) : (
                  <ColumnHead by={by} />
                )}
              </TableHead>
            );
          })}
        </TableRow>
      </TableHeader>
      <TableBody>
        {companies.map((company) => (
          <TableRow key={company.ticker} className="transition-colors last:*:border-b-0 hover:bg-band">
            <CompanyCell company={company} />
            {!oneSector && (
              <TableCell className={cn(BESIDE, "px-4 align-middle text-ink-2")}>
                {company.sector ?? "—"}
              </TableCell>
            )}
            {revenues && <RevenueCell revenues={revenues} company={company} reports={reports} />}
          </TableRow>
        ))}
      </TableBody>
    </Table>
  );
}

/** The same companies under their sectors. A sector spans its rows, so each row is still one company. */
export function CompaniesBySector({ companies, revenues, reports }: Props) {
  return (
    <Table className="table-fixed" frameClassName="overflow-visible">
      <TableHeader>
        <TableRow>
          <TableHead className={cn(BESIDE, "w-40 px-4 @min-[68rem]/main:w-46")}>
            <ColumnHead by="sector" />
          </TableHead>
          <TableHead className="px-4">
            <ColumnHead by="name" />
          </TableHead>
          {revenues && (
            <TableHead className={WIDTHS.revenue}>
              <ColumnHead by="revenue" />
            </TableHead>
          )}
        </TableRow>
      </TableHeader>
      {inSectors(companies).map(({ sector, companies: members }) => (
        <TableBody key={sector} className="last:[&>tr:last-child>*]:border-b-0">
          <TableRow className="@xl/main:hidden">
            <TableHead scope="rowgroup" colSpan={2} className="bg-band px-4 py-1.5 text-caption">
              <SectorName sector={sector} />
            </TableHead>
          </TableRow>
          {members.map((company, at) => (
            <TableRow key={company.ticker}>
              {at === 0 && (
                <TableHead
                  scope="rowgroup"
                  rowSpan={members.length}
                  className={cn(BESIDE, "border-r px-4 pt-3.5 align-top whitespace-normal")}
                >
                  {/* It stays beside its companies while they go by. */}
                  <span className="sticky top-[calc(var(--below-bar)+0.875rem)] block">
                    <SectorName sector={sector} />
                  </span>
                </TableHead>
              )}
              <CompanyCell company={company} />
              {revenues && <RevenueCell revenues={revenues} company={company} reports={reports} />}
            </TableRow>
          ))}
        </TableBody>
      ))}
    </Table>
  );
}

const WIDTHS: Record<Sort["by"], string> = {
  name: "",
  sector: "w-52",
  revenue: "w-27 pl-1 @xl/main:w-46 @xl/main:pl-4 @min-[68rem]/main:w-64",
};

function ColumnName({ by }: { by: Sort["by"] }) {
  const { label, icon } = COLUMNS[by];
  const [short, more] = label.split(",");
  return (
    <>
      <span className="@max-xl/main:hidden [&_svg]:text-ink-3">{icon}</span>
      <span>
        {short}
        {more && <span className="@max-xl/main:sr-only">,{more}</span>}
      </span>
    </>
  );
}

function ColumnHead({ by }: { by: Sort["by"] }) {
  return (
    <span className={cn("flex items-center gap-2", by === "revenue" && "justify-end")}>
      <ColumnName by={by} />
    </span>
  );
}

/** The sector as the way to a list of only its companies. */
function SectorName({ sector }: { sector: string | null }) {
  if (sector === null) return <span>No sector known</span>;
  return (
    <Link
      href={sectorUrl(sector)}
      prefetch={false}
      className="font-medium text-ink underline decoration-transparent underline-offset-3 transition-colors hover:text-film hover:decoration-film"
    >
      {sector}
    </Link>
  );
}

/** Who it is, and as what the SEC lists it, which its own page also says to somebody with a phone. */
function CompanyCell({ company: { ticker, name, industry } }: { company: Company }) {
  return (
    <TableHead scope="row" className={COMPANY_CELL}>
      <CompanyLink ticker={ticker} name={name} secondLine="@max-xl/main:hidden">
        {industry ?? "—"}
      </CompanyLink>
    </TableHead>
  );
}

/** The number, and where there is room a bar for its size beside the largest of all companies, whatever is shown. */
function RevenueCell({
  revenues,
  company: { ticker, name },
  reports,
}: {
  revenues: Revenues;
  company: Company;
  reports?: ReadonlySet<string>;
}) {
  const value = revenues[ticker];
  if (value === undefined) {
    return <TableCell className="text-right align-middle text-ink-3">—</TableCell>;
  }
  const { source_accession } = value;
  const length = lengthOf(
    value.value,
    Object.values(revenues).map((each) => each.value),
  );
  return (
    <TableCell className="pl-1 align-middle">
      <span className="flex items-center gap-4">
        <span aria-hidden className="flex-1 @max-[68rem]/main:hidden">
          <span className="sheets block h-3" style={{ width: `${length}%` }} />
        </span>
        <span className="ml-auto text-right tabular-nums">
          <ValueLink
            label="Revenue"
            value={value}
            company={name ?? ticker}
            here={reports?.has(source_accession) ? `/filings/${source_accession}` : undefined}
          >
            {formatRounded(value.value, value.unit)}
          </ValueLink>
          <span className="block text-caption text-ink-3">
            {periodLabel(value.fiscal_year, value.fiscal_period)}
          </span>
        </span>
      </span>
    </TableCell>
  );
}
