import Link from "next/link";
import type { ReactNode } from "react";

import { CompanyTile } from "@/components/company-logo";
import { CompaniesIcon, FilingsIcon } from "@/components/icons";
import { ROOMY, SecLink } from "@/components/text-link";
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table";
import { FormTag } from "@/components/ui/tag";
import type { Schemas } from "@/lib/api/client";
import { companyName } from "@/lib/company-names";
import { filingName, filingPeriod, groupByDay, hasPage } from "@/lib/filings";
import { formatDate } from "@/lib/format";
import { cn } from "@/lib/utils";

/** On a narrow page the day stands above its filings, and the period under the name of the company. */
const WIDE = "@max-2xl/main:hidden";
const WIDER = "@max-4xl/main:hidden";

/** Filings of several companies as the API orders them, newest first, those of a day together. */
export function FilingsTable({ filings }: { filings: Schemas["FilingItem"][] }) {
  if (filings.length === 0) {
    return <p className="px-4 py-3 text-sm text-ink-2">No filings yet. They come with the next update.</p>;
  }
  // The API lists the forms we store, or the 8-Ks, which we do not. Those belong to no fiscal period.
  const stored = filings.some(hasPage);
  return (
    // A name that is too long gives way, so there is nothing to scroll.
    <Table className="table-fixed" frameClassName="overflow-visible">
      <TableHeader>
        <TableRow className="*:h-11">
          <TableHead className={cn(WIDE, "w-36")}>Filed</TableHead>
          <TableHead>
            <Named icon={<CompaniesIcon />}>Company</Named>
          </TableHead>
          <TableHead className={cn("w-21 pl-3 @2xl/main:w-28", !stored && WIDE)}>
            <Named icon={<FilingsIcon />}>Form</Named>
          </TableHead>
          {stored && <TableHead className={cn(WIDE, "w-32")}>Fiscal period</TableHead>}
          <TableHead className={cn(stored ? WIDER : WIDE, "w-36")}>
            {stored ? "Period ended" : "Event"}
          </TableHead>
          <TableHead className={cn("w-28 text-right", stored && WIDE)}>Original</TableHead>
        </TableRow>
      </TableHeader>
      {groupByDay(filings).map(({ day, filings: filed }) => (
        <TableBody key={day} className="last:[&>tr:last-child>*]:border-b-0">
          <TableRow className="@2xl/main:hidden">
            <TableHead scope="rowgroup" colSpan={2} className="bg-band py-1.5 text-ink-2">
              {formatDate(day)}
            </TableHead>
          </TableRow>
          {filed.map((filing, at) => {
            const name = filingName(filing);
            return (
              <TableRow key={filing.accession_no}>
                {at === 0 && (
                  <TableHead
                    scope="rowgroup"
                    rowSpan={filed.length}
                    className={cn(WIDE, "border-r pt-4.5 align-top text-sm text-ink tabular-nums")}
                  >
                    {/* It stays beside its filings while they go by. */}
                    <span className="sticky top-[calc(var(--below-bar)+1rem)]">{formatDate(day)}</span>
                  </TableHead>
                )}
                <TableCell className="relative py-2.5 pr-1 pl-4 align-middle whitespace-normal transition-colors hover:bg-band @xl/main:pr-4">
                  <Link
                    href={`/companies/${filing.ticker}`}
                    prefetch={false}
                    className="flex items-center gap-3 after:absolute after:inset-0 focus-visible:outline-none focus-visible:after:outline-2 focus-visible:after:-outline-offset-2 focus-visible:after:outline-film"
                  >
                    <CompanyTile ticker={filing.ticker} name={filing.company_name} className="size-8.5" />
                    <span className="min-w-0">
                      <span data-name={filing.ticker} className="block truncate font-medium">
                        {companyName(filing.ticker, filing.company_name)}
                      </span>
                      <span className="block text-caption text-ink-3">
                        {filing.ticker}
                        <span className={stored ? "@2xl/main:hidden" : "hidden"}> · {filingPeriod(filing)}</span>
                      </span>
                    </span>
                  </Link>
                </TableCell>
                <TableCell className={cn("relative px-3 align-middle", !stored && WIDE)}>
                  {hasPage(filing) ? (
                    <Link
                      href={`/filings/${filing.accession_no}`}
                      prefetch={false}
                      aria-label={name}
                      className="group inline-flex after:absolute after:inset-0"
                    >
                      <FormTag
                        form={filing.form_type}
                        className="underline decoration-current/35 underline-offset-3 group-hover:decoration-current"
                      />
                    </Link>
                  ) : (
                    <FormTag form={filing.form_type} />
                  )}
                </TableCell>
                {stored && (
                  <TableCell className={cn(WIDE, "align-middle tabular-nums")}>{filingPeriod(filing)}</TableCell>
                )}
                <TableCell className={cn(stored ? WIDER : WIDE, "align-middle text-ink-2 tabular-nums")}>
                  {filing.period_of_report ? formatDate(filing.period_of_report) : "—"}
                </TableCell>
                <TableCell className={cn("text-right align-middle", stored && WIDE)}>
                  <SecLink href={filing.sec_url} aria-label={`${name}, on sec.gov`} className={ROOMY}>
                    sec.gov
                  </SecLink>
                </TableCell>
              </TableRow>
            );
          })}
        </TableBody>
      ))}
    </Table>
  );
}

/** The name of a column with its picture. */
export function Named({
  icon,
  className,
  children,
}: {
  icon: ReactNode;
  className?: string;
  children: ReactNode;
}) {
  return (
    <span className={cn("flex items-center gap-2", className)}>
      <span className="text-ink-3 @max-xl/main:hidden">{icon}</span>
      {children}
    </span>
  );
}
