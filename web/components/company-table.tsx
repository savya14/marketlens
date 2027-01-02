import Link from "next/link";
import type { MouseEvent, ReactNode } from "react";

import { CompanyTile } from "@/components/company-logo";
import { Day } from "@/components/day";
import { CompaniesIcon, ChevronIcon, FiguresIcon } from "@/components/icons";
import { ValueLink } from "@/components/receipt";
import { SectorIcon } from "@/components/sector-icon";
import { Skeleton } from "@/components/skeleton";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import type { Schemas } from "@/lib/api/client";
import { lengthOf, scaleOf, depthOf, middleOf } from "@/lib/chart";
import { companyName } from "@/lib/company-names";
import type { CompanyRow } from "@/lib/company-rows";
import { formatBillions, formatRounded } from "@/lib/format";
import { ALL_METRICS, shortLabel } from "@/lib/metrics";
import { periodLabel } from "@/lib/periods";
import { inSectors, type Sort, sectorPage, sectorUrl } from "@/lib/search";
import { cn } from "@/lib/utils";

type Value = Schemas["MetricValue"];

type Props = {
  rows: CompanyRow[];
  /** The other name that a search found a company by, by ticker. */
  also?: ReadonlyMap<string, string>;
  /** The accession numbers of the reports that have a page here, for the receipts. */
  reports?: ReadonlySet<string>;
};

/** A narrow page has the names and one value. */
const WIDE = "@max-[43rem]/main:hidden";
const NARROW = "@[43rem]/main:hidden";
/** The sector and the small line come where there is room for them. */
const WIDER = "@max-[60rem]/main:hidden";
const WIDEST = "@max-[70rem]/main:hidden";

/**
 * A click anywhere on a row opens its company. The values are links of their own, a text that was marked is no click,
 * and a key held down opens the page elsewhere, as on any link.
 */
export function openRow(event: MouseEvent<HTMLElement>) {
  const target = event.target as HTMLElement;
  if (target.closest("a, button") || !getSelection()?.isCollapsed) return;
  const { metaKey, ctrlKey, shiftKey } = event;
  target
    .closest("tr")
    ?.querySelector("th a")
    ?.dispatchEvent(new globalThis.MouseEvent("click", { bubbles: true, cancelable: true, metaKey, ctrlKey, shiftKey }));
}

const ROW = "cursor-pointer transition-colors hover:bg-band active:bg-film-soft";

/** Every company with its newest yearly values, in the order given. The names of the columns sort it. */
export function CompanyTable({
  rows,
  metrics,
  narrow,
  sort,
  onSort,
  also,
  reports,
  loading = false,
}: Props & {
  metrics: string[];
  /** The metric that a narrow page shows. */
  narrow: string;
  sort: Sort;
  onSort: (by: string) => void;
  /** The values are on their way. */
  loading?: boolean;
}) {
  const column = { sort, onSort };
  const only = (metric: string) => (metric === narrow ? undefined : WIDE);
  return (
    <Table className="table-fixed" frameClassName="overflow-visible">
      <TableHeader className="sticky top-(--below-bar) z-20 bg-bg low:static">
        <TableRow className="*:border-t">
          <SortHead by="name" {...column} className="@[43rem]/main:w-46 @[60rem]/main:w-54">
            Company
          </SortHead>
          <SortHead by="sector" {...column} className={cn(WIDER, "w-38")}>
            Sector
          </SortHead>
          <TableHead className={cn(WIDE, "w-16 px-2")}>Year</TableHead>
          {metrics.map((metric) => (
            <SortHead key={metric} by={metric} {...column} numeric className={cn(only(metric), "w-32 @[43rem]/main:w-auto")}>
              {shortLabel(metric)}
            </SortHead>
          ))}
          <TableHead className={cn(WIDEST, "w-36 pr-4 text-right whitespace-nowrap")}>Revenue, 5 years</TableHead>
        </TableRow>
      </TableHeader>
      <TableBody onClick={openRow} className="last:[&>tr:last-child>*]:border-b-0">
        {rows.map((row) => {
          const year = row.values.revenue?.fiscal_year;
          return (
            <TableRow key={row.ticker} className={ROW}>
              <NameCell row={row} also={also?.get(row.ticker)} />
              <TableCell className={cn(WIDER, "py-1.5 align-middle text-caption leading-tight whitespace-normal text-ink-2")}>{row.sector ?? "—"}</TableCell>
              <TableCell className={cn(WIDE, "px-2 align-middle text-ink-2")}>
                {year === undefined ? (loading ? <Skeleton className="h-3.5" /> : "—") : `FY${year}`}
              </TableCell>
              {metrics.map((metric) => (
                <TableCell key={metric} numeric className={cn(only(metric), "py-1.5 pr-4 pl-1 align-middle")}>
                  {loading ? (
                    <Skeleton className="ml-auto h-3.5 w-12" />
                  ) : (
                    <Newest row={row} metric={metric} year={year} reports={reports} />
                  )}
                </TableCell>
              ))}
              <TableCell className={cn(WIDEST, "pr-4 pl-2 align-middle")}>
                <SmallLine years={row.years} />
              </TableCell>
            </TableRow>
          );
        })}
      </TableBody>
    </Table>
  );
}

/** The name of a column as the button that sorts by it. */
function SortHead({
  by,
  sort,
  onSort,
  numeric = false,
  className,
  children,
}: {
  by: string;
  sort: Sort;
  onSort: (by: string) => void;
  numeric?: boolean;
  className?: string;
  children: ReactNode;
}) {
  const chosen = sort.by === by;
  return (
    <TableHead
      aria-sort={chosen ? (sort.down ? "descending" : "ascending") : undefined}
      className={cn("p-0", className)}
    >
      <button
        type="button"
        onClick={() => onSort(by)}
        className={cn(
          "group flex min-h-11 w-full items-center gap-1 px-4 py-1.5 text-left leading-tight whitespace-normal transition-colors hover:text-ink focus-visible:-outline-offset-2 active:text-film",
          numeric && "justify-end pl-0 text-right",
          chosen && "text-ink",
        )}
      >
        <ChevronIcon
          className={cn(
            "size-3 shrink-0 text-film transition-[opacity,rotate]",
            !numeric && "order-1",
            !chosen && "text-ink-3 opacity-0 group-hover:opacity-100 group-focus-visible:opacity-100",
            chosen && !sort.down && "rotate-180",
          )}
        />
        {children}
      </button>
    </TableHead>
  );
}

/** Who it is. Another name that led here stands beside it; what a reader must know of its data, below. */
function NameCell({ row: { ticker, name, stale }, also }: { row: CompanyRow; also?: string }) {
  return (
    <TableHead scope="row" className="py-1.5 pr-1 pl-4 text-sm font-normal whitespace-normal">
      <span className="flex items-center gap-3">
        <CompanyTile ticker={ticker} name={name} className="size-8" />
        <span className="min-w-0">
          <Link
            href={`/companies/${ticker}`}
            prefetch={false}
            className="rounded-[3px] font-medium text-ink transition-colors hover:text-film"
          >
            <span data-name={ticker}>{companyName(ticker, name)}</span>
          </Link>
          {also && <span className="text-ink-2"> · {also}</span>}
          {/* AMD, RTX and TJX are called like their ticker. */}
          {companyName(ticker, name) !== ticker && <span className="ml-2 text-micro text-ink-3">{ticker}</span>}
          {stale && <Stale since={stale} />}
        </span>
      </span>
    </TableHead>
  );
}

/** The SEC could not be asked about this company, so its data is as old as its newest report. */
export function Stale({ since, className }: { since: string; className?: string }) {
  return (
    <span className={cn("block text-caption text-note", className)}>
      Not refreshed today. Newest data: <Day>{since}</Day>.
    </span>
  );
}

/** A value in billions. When it is of another year than the rest of its row, it says so. */
function Newest({
  row: { ticker, name, values },
  metric,
  year,
  reports,
}: {
  row: CompanyRow;
  metric: string;
  year?: number;
  reports?: ReadonlySet<string>;
}) {
  const value = values[metric];
  if (value === undefined) return <span className="text-ink-3">—</span>;
  return (
    <>
      <CompanyValue ticker={ticker} name={name} metric={metric} value={value} reports={reports}>
        {formatBillions(value.value)}
      </CompanyValue>
      <span className={cn("block text-micro text-ink-3", value.fiscal_year === year && NARROW)}>
        FY{value.fiscal_year}
      </span>
    </>
  );
}

function CompanyValue({
  ticker,
  name,
  metric,
  value,
  reports,
  children,
}: Pick<CompanyRow, "ticker" | "name"> & {
  metric: string;
  value: Value;
  reports?: ReadonlySet<string>;
  children: ReactNode;
}) {
  const { source_accession } = value;
  return (
    <ValueLink
      label={ALL_METRICS.find((about) => about.metric === metric)?.label ?? metric}
      value={value}
      company={companyName(ticker, name)}
      here={reports?.has(source_accession) ? `/filings/${source_accession}` : undefined}
    >
      {children}
    </ValueLink>
  );
}

/** Revenue over the years, from zero up, so that the line of one that hardly changes is flat. */
export function SmallLine({ years, className }: { years: CompanyRow["years"]; className?: string }) {
  const [first, last] = [years[0], years.at(-1)];
  if (first === undefined || last === undefined || years.length < 2) return null;
  const scale = scaleOf(years as unknown as Value[]);
  const span = last.year - first.year + 1;
  const points = years.map(({ year, value }) => ({
    year,
    x: middleOf(year - first.year, span),
    y: 8 + depthOf(Number(value), scale) * 0.84,
  }));
  const end = points.at(-1);
  return (
    <svg
      role="img"
      aria-label={`Revenue from FY${first.year} to FY${last.year}: ${years.map(({ value }) => formatBillions(value)).join(", ")}`}
      className={cn("ml-auto block h-7 w-24 overflow-visible", className)}
    >
      {points.slice(1).map((point, at) => {
        const from = points[at];
        // A year that is missing stays a gap.
        return from && point.year === from.year + 1 ? (
          <line
            key={point.year}
            x1={`${from.x}%`}
            y1={`${from.y}%`}
            x2={`${point.x}%`}
            y2={`${point.y}%`}
            strokeWidth={1.5}
            strokeLinecap="round"
            className="stroke-mute"
          />
        ) : null;
      })}
      {end && <circle cx={`${end.x}%`} cy={`${end.y}%`} r={2.5} className="fill-film" />}
    </svg>
  );
}

/** The same companies under their sectors, each with its newest yearly revenue. A row is still one company. */
export function CompaniesBySector({
  rows,
  also,
  reports,
  all,
  list,
  sectorPages = false,
}: Props & {
  /** Every company, for the size of the bars. */
  all: CompanyRow[];
  /** The address of this list: the name of a sector leads to only its companies, or to its own page. */
  list: string;
  sectorPages?: boolean;
}) {
  const largest = all.flatMap(({ values }) => values.revenue?.value ?? []);
  const hrefOf = (sector: string | null) => (sectorPages ? sectorPage(sector ?? "") : sectorUrl(sector ?? "", list));
  return (
    <Table className="table-fixed" frameClassName="overflow-visible">
      <TableHeader className="sticky top-(--below-bar) z-20 bg-bg low:static">
        <TableRow className="*:border-t">
          <TableHead className={cn(WIDE, "w-56")}>
            <span className="flex items-center gap-2">
              <SectorIcon sector={null} className="text-ink-3" />
              Sector
            </span>
          </TableHead>
          <TableHead>
            <span className="flex items-center gap-2">
              <CompaniesIcon className="text-ink-3" />
              Company
            </span>
          </TableHead>
          <TableHead className="w-36 pr-4 pl-1 text-right @3xl/main:w-90">
            <span className="inline-flex items-center gap-2">
              <FiguresIcon className="text-ink-3 @max-3xl/main:hidden" />
              Revenue, newest year
            </span>
          </TableHead>
        </TableRow>
      </TableHeader>
      {inSectors(rows).map(({ sector, companies }) => (
        <TableBody key={sector} onClick={openRow} className="last:[&>tr:last-child>*]:border-b-0">
          <TableRow className={cn(NARROW, "bg-band")}>
            <TableHead scope="rowgroup" colSpan={2} className="py-1.5">
              <SectorName sector={sector} href={hrefOf(sector)} />
            </TableHead>
          </TableRow>
          {companies.map((row, at) => (
            <TableRow key={row.ticker} className="group cursor-pointer">
              {at === 0 && (
                <TableHead
                  scope="rowgroup"
                  rowSpan={companies.length}
                  className={cn(WIDE, "cursor-auto border-r bg-bg pt-3.5 align-top whitespace-normal")}
                >
                  {/* It stays beside its companies while they go by. */}
                  <span className="sticky top-[calc(var(--below-bar)+3.5rem)] block">
                    <SectorName sector={sector} href={hrefOf(sector)} />
                  </span>
                </TableHead>
              )}
              <NameCell row={row} also={also?.get(row.ticker)} />
              <RevenueCell row={row} all={largest} reports={reports} />
            </TableRow>
          ))}
        </TableBody>
      ))}
    </Table>
  );
}

/** The sector as the way to its companies. */
function SectorName({ sector, href }: { sector: string | null; href: string }) {
  if (sector === null) return <span>No sector known</span>;
  return (
    <Link
      href={href}
      prefetch={false}
      className="inline-flex min-h-6 items-center gap-2 font-medium text-ink transition-colors hover:text-film"
    >
      <SectorIcon sector={sector} className="text-ink-2" />
      {sector}
    </Link>
  );
}

/** The number and its year, and where there is room a bar for its size beside the largest of all companies. */
function RevenueCell({
  row: { ticker, name, values },
  all,
  reports,
}: {
  row: CompanyRow;
  all: string[];
  reports?: ReadonlySet<string>;
}) {
  const value = values.revenue;
  if (value === undefined) {
    return <TableCell className="text-right align-middle text-ink-3">—</TableCell>;
  }
  return (
    <TableCell className="py-1.5 pl-1 align-middle">
      <span className="flex items-center gap-4">
        <span aria-hidden className={cn(WIDE, "flex-1")}>
          <span className="sheets block h-3" style={{ width: `${lengthOf(value.value, all)}%` }} />
        </span>
        <span className="ml-auto text-right">
          <CompanyValue ticker={ticker} name={name} metric="revenue" value={value} reports={reports}>
            {formatRounded(value.value, value.unit)}
          </CompanyValue>
          <span className="block text-caption text-ink-3">
            {periodLabel(value.fiscal_year, value.fiscal_period)}
          </span>
        </span>
      </span>
    </TableCell>
  );
}
