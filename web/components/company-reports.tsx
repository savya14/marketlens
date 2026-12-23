import { OutIcon } from "@/components/icons";
import { ROOMY, TextLink } from "@/components/text-link";
import { buttonStyle } from "@/components/ui/button";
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
import { filingName, filingPeriod, type SectionHref, sectionHref } from "@/lib/filings";
import { formatDate } from "@/lib/format";
import { itemName, itemNumber } from "@/lib/items";
import { cn } from "@/lib/utils";

/** A report with what can be read of it here: its sections, each one link away. */
export function ReportCard({
  report,
  hrefOf = sectionHref,
}: {
  report: Schemas["FilingDetail"];
  hrefOf?: SectionHref;
}) {
  return (
    <article className="self-start rounded-panel bg-band p-5 sm:p-6">
      <h3 className="text-heading font-semibold">
        {report.form_type} for {filingPeriod(report)}
      </h3>
      <p className="mt-1 text-caption text-ink-2">
        Filed {formatDate(report.filing_date)}
        {report.period_of_report && `, for the period to ${formatDate(report.period_of_report)}`}
      </p>
      <ul className="mt-4 divide-y divide-line border-y border-line text-sm">
        {report.sections.map((section) => (
          <li key={section.item_code} className="relative py-2.5">
            <TextLink href={hrefOf(report, section)} className="after:absolute after:inset-0">
              {itemName(section.item_code)}
            </TextLink>
            <span className="block text-caption text-ink-3">{itemNumber(section.item_code)}</span>
          </li>
        ))}
        {report.sections.length === 0 && (
          <li className="py-2.5 text-ink-2">No section of this report can be read here yet.</li>
        )}
      </ul>
      <a
        href={report.sec_url}
        target="_blank"
        rel="noreferrer"
        className={buttonStyle({}, "mt-5")}
      >
        Open the original on sec.gov
        <OutIcon />
      </a>
    </article>
  );
}

/** The annual report first: it is the one most people look for. */
const PERIODS = [
  ["FY", "Annual report"],
  ["Q3", "Q3"],
  ["Q2", "Q2"],
  ["Q1", "Q1"],
] as const;

/** All reports of a company at a glance: a row for each fiscal year, newest first. */
export function ReportsTable({ filings }: { filings: Schemas["FilingItem"][] }) {
  const years = [...new Set(filings.map(({ fiscal_year }) => fiscal_year))]
    .filter((year) => year !== null)
    .sort((a, b) => b - a);
  if (years.length === 0) return <p className="text-sm text-ink-2">No reports yet.</p>;
  return (
    <Table>
      <TableHeader>
        <TableRow>
          <TableHead className={cn(FIXED, "min-w-0")}>Fiscal year</TableHead>
          {PERIODS.map(([period, name]) => (
            <TableHead key={period}>{name}</TableHead>
          ))}
        </TableRow>
      </TableHeader>
      <TableBody>
        {years.map((year) => (
          <TableRow key={year}>
            <TableHead scope="row" className={cn(FIXED, "min-w-0")}>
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
        className={ROOMY}
      >
        {filing.form_type}
      </TextLink>{" "}
      <span className="text-caption text-ink-3">{formatDate(filing.filing_date)}</span>
    </span>
  ));
}
