import type { ReactNode } from "react";

import { SecLink, TextLink } from "@/components/text-link";
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table";
import type { Schemas } from "@/lib/api/client";
import { filingName, filingPeriod, groupByDay, hasPage } from "@/lib/filings";
import { formatDate } from "@/lib/format";
import { cn } from "@/lib/utils";

type Filing = Schemas["FilingItem"];

/** A small link that can be hit in the whole height of its row. */
const ROOMY = "relative after:absolute after:-inset-x-2 after:-inset-y-2.5";
const PHONE_HIDDEN = "max-sm:hidden";

/**
 * Filings of several companies as the API orders them, newest first, those of a day together. `narrow` is
 * for a list beside something else: only who filed what.
 */
export function FilingsTable({ filings, narrow = false }: { filings: Filing[]; narrow?: boolean }) {
  if (filings.length === 0) {
    return <p className="text-sm text-ink-2">No filings yet. They come with the next update.</p>;
  }
  // The API lists the forms we store, or the 8-Ks, which we do not. Those belong to no fiscal period.
  const stored = filings.some(hasPage);
  return (
    // A name that is too long gives way, so there is nothing to scroll.
    <Table frameClassName="overflow-visible">
      <TableHeader>
        <TableRow className={cn(narrow && "*:border-0 *:p-0")}>
          <Heading unseen={narrow} className={cn("pl-0", !narrow && PHONE_HIDDEN)}>
            Filed
          </Heading>
          <Heading unseen={narrow} className="max-sm:pl-0">
            Company
          </Heading>
          <Heading unseen={narrow}>Form</Heading>
          {stored && <Heading unseen={narrow}>Fiscal period</Heading>}
          {!narrow && (
            <>
              <Heading className={PHONE_HIDDEN}>{stored ? "Period ended" : "Event"}</Heading>
              <Heading className={cn("pr-0 text-right", stored && PHONE_HIDDEN)}>Original</Heading>
            </>
          )}
        </TableRow>
      </TableHeader>
      {groupByDay(filings).map(({ day, filings: filed }) => (
        <TableBody key={day}>
          {!narrow && (
            <TableRow className="sm:hidden">
              <TableHead scope="rowgroup" colSpan={3} className="px-0 pt-5 pb-1.5 font-semibold">
                {formatDate(day)}
              </TableHead>
            </TableRow>
          )}
          {filed.map((filing, at) => (
            <TableRow key={filing.accession_no}>
              {at === 0 && (
                <TableHead
                  scope="rowgroup"
                  rowSpan={filed.length}
                  className={cn("pl-0 align-top tabular-nums", !narrow && PHONE_HIDDEN)}
                >
                  {formatDate(day)}
                </TableHead>
              )}
              <TableCell className={cn("max-sm:pl-0", !narrow && "w-full max-w-0 truncate sm:w-2/5")}>
                <TextLink
                  href={`/companies/${filing.ticker}`}
                  className={cn("font-medium", ROOMY, !narrow && "sm:inline-block sm:w-14")}
                >
                  {filing.ticker}
                </TextLink>
                {!narrow && <span className="ml-3 text-ink-2">{filing.company_name}</span>}
              </TableCell>
              <TableCell>
                {hasPage(filing) ? (
                  <TextLink
                    href={`/filings/${filing.accession_no}`}
                    aria-label={filingName(filing)}
                    className={ROOMY}
                  >
                    {filing.form_type}
                  </TextLink>
                ) : (
                  filing.form_type
                )}
              </TableCell>
              {stored && (
                <TableCell className={cn("tabular-nums", narrow ? "pr-0" : "max-sm:pr-0")}>
                  {filingPeriod(filing)}
                </TableCell>
              )}
              {!narrow && (
                <>
                  <TableCell className={cn("tabular-nums", PHONE_HIDDEN)}>
                    {filing.period_of_report ? formatDate(filing.period_of_report) : "—"}
                  </TableCell>
                  <TableCell className={cn("pr-0 text-right", stored && PHONE_HIDDEN)}>
                    <SecLink
                      href={filing.sec_url}
                      aria-label={`${filingName(filing)}, on sec.gov`}
                      className={ROOMY}
                    >
                      sec.gov
                    </SecLink>
                  </TableCell>
                </>
              )}
            </TableRow>
          ))}
        </TableBody>
      ))}
    </Table>
  );
}

/** `unseen`: beside something else the columns explain themselves, but not to somebody who hears them. */
function Heading({
  unseen = false,
  className,
  children,
}: {
  unseen?: boolean;
  className?: string;
  children: ReactNode;
}) {
  return (
    <TableHead className={className}>
      {unseen ? <span className="sr-only">{children}</span> : children}
    </TableHead>
  );
}
