import Link from "next/link";
import type { ReactNode } from "react";

import { Day } from "@/components/day";
import { ChevronIcon, OutIcon } from "@/components/icons";
import { ROOMY, TextLink } from "@/components/text-link";
import { buttonStyle } from "@/components/ui/button";
import { Panel, PanelHead } from "@/components/ui/panel";
import {
  FIXED,
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table";
import type { Schemas } from "@/lib/api/client";
import { filingName, filingPeriod, formName, type SectionHref, sectionHref } from "@/lib/filings";
import { formatDate } from "@/lib/format";
import { itemName, itemNumber, missingItems } from "@/lib/items";
import { cn } from "@/lib/utils";

/** A report with what can be read of it here: its sections, each one link away. */
export function ReportCard({
  report,
  hrefOf = sectionHref,
}: {
  report: Schemas["FilingDetail"];
  hrefOf?: SectionHref;
}) {
  const id = `report-${report.accession_no}`;
  return (
    <Panel aria-labelledby={id} className="self-start overflow-clip">
      <PanelHead
        id={id}
        level="h3"
        title={formName(report.form_type)}
        className="min-h-0 pt-3.5 pb-0.5"
      />
      <p className="px-4 pb-3.5 text-caption text-ink-2">
        {filingPeriod(report)}
        {report.period_of_report && (
          <>
            , for the period to <Day>{report.period_of_report}</Day>
          </>
        )}
        . Filed <Day>{report.filing_date}</Day>.
      </p>
      <ul className="divide-y divide-line border-y border-line text-sm">
        {report.sections.map((section) => (
          <li key={section.item_code}>
            <Link
              href={hrefOf(report, section)}
              prefetch={false}
              className="flex min-h-11 items-center gap-3 px-4 py-2 transition-colors hover:bg-band active:bg-well focus-visible:-outline-offset-2"
            >
              <span className="w-15 shrink-0 text-caption text-ink-3">{itemNumber(section.item_code)}</span>
              <span className="min-w-0 flex-1 font-medium">{itemName(section.item_code)}</span>
              <ChevronIcon className="-rotate-90 text-ink-3" />
            </Link>
          </li>
        ))}
        {report.sections.length === 0 && (
          <li className="px-4 py-3 text-ink-2">No section of this report can be read here yet.</li>
        )}
        {missingItems(report).map(({ code, why }) => (
          <li key={code} className="px-4 py-2.5 text-caption text-ink-3">
            {itemName(code)}: {why}
          </li>
        ))}
      </ul>
      <p className="hidden px-4 py-2.5 text-caption wrap-anywhere print:block">{report.sec_url}</p>
      <div className="p-4 print:hidden">
        <a href={report.sec_url} target="_blank" rel="noreferrer" className={buttonStyle({}, "w-full")}>
          <span>Open the original on sec.gov</span>
          <OutIcon />
        </a>
      </div>
    </Panel>
  );
}

/** The newest reports of a company side by side. */
export function NewestReports({
  reports,
  hrefOf,
  children,
}: {
  reports: Schemas["FilingDetail"][];
  hrefOf?: SectionHref;
  children?: ReactNode;
}) {
  if (reports.length === 0) return null;
  return (
    <section aria-labelledby="newest-reports">
      <div className="mb-3 flex min-h-9 flex-wrap items-center justify-between gap-3">
        <h2 id="newest-reports" className="font-display text-heading">
          Newest reports
        </h2>
        {children}
      </div>
      <div className="grid grid-cols-1 items-start gap-4 @3xl/main:grid-cols-2">
        {reports.map((report) => (
          <ReportCard key={report.accession_no} report={report} hrefOf={hrefOf} />
        ))}
      </div>
    </section>
  );
}

/** The annual report first: it is the one most people look for. */
const PERIODS = [
  ["FY", "Annual report"],
  ["Q3", "Q3"],
  ["Q2", "Q2"],
  ["Q1", "Q1"],
] as const;

/** The years need far less room than the names of metrics. */
const YEAR = cn(FIXED, "w-28 min-w-28 @2xl/main:w-28 @2xl/main:min-w-28");

/** All reports of a company at a glance: a row for each fiscal year, newest first. */
export function ReportsTable({ filings }: { filings: Schemas["FilingItem"][] }) {
  const years = [...new Set(filings.map(({ fiscal_year }) => fiscal_year))]
    .filter((year) => year !== null)
    .sort((a, b) => b - a);
  if (years.length === 0) {
    return <p className="border-t border-line px-4 py-3 text-sm text-ink-2">No reports yet.</p>;
  }
  return (
    <Table>
      <TableHeader>
        <TableRow className="*:border-t">
          <TableHead className={YEAR}>Fiscal year</TableHead>
          {PERIODS.map(([period, name]) => (
            <TableHead key={period}>{name}</TableHead>
          ))}
        </TableRow>
      </TableHeader>
      <TableBody className="[&>tr:last-child>*]:border-b-0">
        {years.map((year) => (
          <TableRow key={year}>
            <TableHead scope="row" className={cn(YEAR, "text-sm text-ink")}>
              FY{year}
            </TableHead>
            {PERIODS.map(([period]) => (
              <TableCell key={period}>
                <Reports
                  filings={filings.filter(
                    (filing) => filing.fiscal_year === year && filing.fiscal_period === period,
                  )}
                />
              </TableCell>
            ))}
          </TableRow>
        ))}
      </TableBody>
    </Table>
  );
}

function Reports({ filings }: { filings: Schemas["FilingItem"][] }) {
  if (filings.length === 0) return <span className="text-ink-3">—</span>;
  return filings.map((filing) => (
    <span key={filing.accession_no} className="block">
      <TextLink
        href={`/filings/${filing.accession_no}`}
        aria-label={filingName(filing)}
        className={cn("font-medium", ROOMY)}
      >
        {filing.form_type}
      </TextLink>{" "}
      <span className="block text-caption text-ink-3 tabular-nums">{formatDate(filing.filing_date)}</span>
    </span>
  ));
}
